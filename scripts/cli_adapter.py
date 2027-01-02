#!/usr/bin/env python3
"""cli_adapter — der MECHANISMUS (SYS-NEUTRAL, W-NEU-ADAPTER-SLIM-1). Reine Stdlib.

EIN fremdes CLI-Modell headless laufen lassen, Ergebnis SICHER zurueckgeben. Der
Adapter weiss NICHTS von "Gegencheck", "zwei parallel" oder Modellwahl — das ist
die Politik des Aufrufers (gegencheck.py). Er kann genau eins:

  ein fremdes Modell (opencode | claude) headless starten, Auftrag sicher rein-,
  Ergebnis rausgeben — Env-Scrub (kein Geheimnis-Riegel mehr, E1b-B),
  BEOBACHTETER Lauf-Zustand + Prozessbaum-Kill, Prompt via stdin (feed + close/EOF).

W-NEU-ADAPTER-ZUSTAND-1 (Etappe 2 — Beobachtbarkeit statt Blind-Timeout):
Der Adapter liest die Ausgabe des Kindes MIT, WAEHREND sie entsteht (zwei
Reader-Threads statt `proc.communicate`), und reicht jeden Chunk an den Puls-Kern
`adapter_puls.Puls` durch. Der Puls fuehrt drei ZUSTANDS-Riegel (Signal ·
Wiederholung · Stille) — kein Riegel liest die Gesamt-Laufzeit. Greift einer,
wird derselbe Prozessbaum-Kill ausgeloest wie beim Timeout, und der Lauf nimmt
danach den GLEICHEN Rueckweg wie ein normaler Lauf:
Envelope auf stdout. Der Grund reist als `meta.abbruch_grund` mit.
Vorher stieg der Timeout-Pfad mit `return EX_TIMEOUT` aus, BEVOR der Grund
gebaut wurde — genau dort wurde er verschluckt.

  * KEIN neuer Exit-Code (Hans-Entscheid D5, 2026-07-25): ein Zustands-Abbruch
    ist ein Lauf-Fehler -> EX_RUN_ERROR (1). Der Grund steht im Beipack (`meta`),
    nicht im Exit-Code. Die fuenf bestehenden Signale bleiben unveraendert.
  * KEINE Zeitgrenze ab Werk (Hans-Entscheid D1, 2026-07-25): DEFAULT_TIMEOUT = 0.
    Siehe Konstante unten.
  * ⚠ BELEG-LUECKE `claude` (laut vermerkt, P0 "keine stillen Limits"): fuer
    `opencode` ist gemessen, dass `--print-logs --log-level debug` den Fehlergrund
    vollstaendig auf stderr legt und stdout rein laesst (MESSUNG_logkanal.md, 33
    Log-Zeilen stderr / 4 Bytes stdout, auch mit `--pure` nachgemessen). Fuer
    `claude` ist KEIN aequivalenter Kanal belegt -> dort wird KEIN Diagnose-Flag
    gesetzt. Konsequenz: bei `claude`-Laeufen traegt der Signal-Riegel weniger,
    Wiederholungs- und Stille-Riegel tragen allein. Bewusst getragener Verlust.

Die DEUTUNG (GO/NO-GO, Datei-Paket, ...) macht der Aufrufer. Hier gibt es KEIN
GO/NO-GO — nur rohes, sicher-geprueftes Output + Meta.

Muster uebernommen (frisch + schlank nachgezogen):
  * CLI-Registry/argv/Modell/Effort  <- backend_adapter.py:180-230 (BACKENDS/_opencode_argv)
  * Env-Scrub beim Spawn             <- backend_adapter.py:947 (clean_child_env)
  * Prompt ueber stdin (feed+EOF)    <- opencode verstuemmelt mehrzeilige Positional-Prompts
  * Prozessbaum-Kill (taskkill /T)   <- codex_review_adapter.py:52-63 (_kill_tree)

--welle-id/--set-id sind OPTIONAL und tragen nur die Kennung der Mitschrift.
Der Absturz-Merker in der Sperrtafel (W-GRAPH-1b) ist mit W-ABBAU-3 E5
gestrichen: auf dem Ticket-Weg gibt es keinen Lock-Eintrag. --main-root bleibt
als Argument stehen, wirkt aber nicht mehr.

Exit-Vertrag (sauber + eindeutig, NICHT mit den Alt-Adaptern kollidierend;
2 bleibt argparse-Usage reserviert, damit ein Aufruf-Fehler NICHT als Schluessel-Ort-
Abweisung fehlgedeutet wird):
  0 = ok · 1 = Lauf-/IO-Fehler · 2 = Aufruf-/Usage-Fehler (argparse) ·
  3 = Schluessel-Ort als Papier abgewiesen, nichts gesendet · 4 = Timeout · 5 = CLI/Binary nicht gefunden.
"""
import argparse
import atexit
import base64
import codecs
from contextvars import ContextVar
import glob
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
from functools import lru_cache
from pathlib import Path
from shutil import rmtree, which

# clean_child_env + adapter_puls + wurzeln liegen neben uns in scripts/
sys.path.insert(0, str(Path(__file__).resolve().parent))
import adapter_puls  # noqa: E402
import ausfall_beleg  # noqa: E402  (#5345: Tail-Auszug ohne angeschnittenen Protokoll-Rest)
import model_registry  # noqa: E402
import oc_sitzung_art  # noqa: E402
import wurzeln  # noqa: E402
from clean_child_env import clean_child_env, echtes_home  # noqa: E402
import lastsicht  # noqa: E402  (W-TESTGATE-LASTSICHT-1: Prozessstart-Zaehlstelle, gleicher Ordner)
from start_hilfe import verborgen_kwargs  # noqa: E402
import startkoordination  # noqa: E402  (SYS-PCLAST-01 W7 E3: Einlass vor dem Modell-Start)
from vergleichslauf_p0_pruefer import SCHREIB_TOOLS  # noqa: E402 (existing write-tool names)

# agy write names: edit_file in tests/fixtures/mw9_e1/agy_A/B.jsonl;
# write_file in tests/fixtures/vergleichslauf/agy_hook_post.json (toolCall.name).
# Remaining names: native init.tools in tests/fixtures/mw9_e1/agy_A.jsonl:1.
# Names evidence writing, not the Path schema of every tool.
AGY_SCHREIB_TOOLS = frozenset({
    "edit_file", "write_file", "write_to_file", "replace_file_content",
    "multi_replace_file_content", "notebook_edit", "sed_file",
})

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

DEFAULT_TIMEOUT = 0
"""Aeusserste Zeit-NOTBREMSE in Sekunden. 0 = AUS (kein Zeitdeckel).

Wert: 0 · Quelle: **Hans-Entscheid D1 (2026-07-25)** — "standardmaessig aus, pro
Aufruf setzbar". Vorher 600 s ab Werk.
Warum hier KEINE Zahl steht (statt einer ⚠-BAUCH-Zahl): Hans woertlich — "es gibt
Bauten, die 2 h und mehr brauchen". Jede Zahl waere geraten, und eine geratene
Zahl ist genau der Blindflug, den diese Welle abschafft. Es wird also keine
behauptet.
Dies ist eine NOTBREMSE, kein Fehlersignal: sie sagt nichts ueber den Zustand des
Laufs aus, sie schneidet ihn nur ab. Die Fehler-Erkennung machen die drei
ZUSTANDS-Riegel in `adapter_puls` (Signal · Wiederholung · Stille).
Konsequenz, wenn kein Wert gesetzt ist (der Normalfall): ein Lauf endet **nur**
ueber diese drei Riegel oder von selbst. Ein *laut-aber-sinnloses* Programm, das
alle drei umgeht, laeuft, bis jemand hinsieht — abgemildert dadurch, dass der Puls
durchgehend `arbeitet` meldet, der Lauf also sichtbar ist (Bauplan §B13, D1-Risiko
bewusst getragen).
Pro Aufruf einschaltbar: `--timeout N` (N > 0). `--timeout 0` = ausdruecklich aus.
Greift sie, ist das weiterhin EX_TIMEOUT (4) — der Code bedeutet unveraendert
genau "Timeout", `meta.abbruch_grund` ist dann `notbremse`.
"""

POLL_TAKT_S = 0.1
"""Takt, in dem die Haupt-Schleife `Puls.pruefe()` und den Kind-Status abfragt.

Wert: 0,1 s · Quelle: ⚠ BAUCH.
Konsequenz zu gross: ein erkannter Abbruch-Grund wirkt spaeter (der Lauf laeuft
bis zur naechsten Abfrage weiter). Zu klein: mehr Leerlauf-Runden im Adapter-
Prozess (billig — die Runde macht nur zwei Speicher-Abfragen).
NICHT zu verwechseln mit dem Puls-DATEI-Takt (`adapter_puls.PULS_INTERVALL`,
Standard 2 s) — die Datei wird seltener geschrieben als geprueft wird.
"""

LESE_CHUNK = 4096
"""Wieviele Bytes ein Reader-Thread hoechstens pro Lesevorgang abholt.

Wert: 4096 · Quelle: ⚠ BAUCH (uebliche Pipe-Puffergroesse).
Wichtig: die Stroeme laufen UNGEPUFFERT (`bufsize=0`), der Lesevorgang liefert
also zurueck, was gerade da ist — er wartet NICHT, bis 4096 Bytes voll sind.
Genau das ist die Bedingung fuer "inkrementell": mit gepufferten Text-Stroemen
wuerde der Adapter wieder erst am Ende etwas sehen.
"""

JSONL_RESTPUFFER_MAX = 131072
"""Obergrenze des Restpuffers, in dem eine noch UNVOLLSTAENDIGE JSONL-Ereigniszeile
ueber mehrere `LESE_CHUNK`-Portionen zusammengehalten wird, bevor sie als
`unknown` verworfen wird (SYS-HERKUNFT-01).

Wert: 131072 Bytes (128 KiB) · Quelle: **Hans-Entscheid 2026-09-01**
(docs/tech/scripts/10b_cli_adapter.md, Abschnitt „Grenzwerte“, gemessen
2026-09-01): 141,5 % Abstand (76803 B) ueber dem groessten gemessenen Ereignis
(54269 B); 64 KiB haetten nur 20,8 % Reserve gelassen. Entspricht 32 Lese-Portionen
zu je LESE_CHUNK = 4096 B.
Konsequenz zu klein: gueltige mehrteilige Events werden vorschnell `unknown`.
Zu gross/deckellos: eine beschaedigte oder nie abgeschlossene Zeile haelt Speicher
laenger.
BAU-STAND E1: der Wert ist ENTSCHIEDEN und hier benannt; der JSONL-Parser, der ihn
verbraucht, wird erst in E2 gebaut (OpenCode `--format json`). E1 baut nur den
gemeinsamen Herkunftsvertrag, kein Werkzeug wird strukturiert angebunden."""

UNAUSWERTBAR_ANFANG_MAX = 200
"""Laenge des im S1-Diagnose-Satz gezeigten Zeilen-Anfangs, in Zeichen.

Wert: 200 Zeichen · Quelle: Karte `W-KONT-ADAPTER-1` (f) Grenzwerte,
Router-Entscheid 2026-10-09 · Konsequenz: `adapter_puls.grund_text` kuerzt den
ganzen Beleg auf 300 Zeichen (`scripts/adapter_puls.py:1695`, `:1718`), und
Fall-Art, `type`/`subtype` sowie die Byte-Laenge stehen davor; mehr als ~200
Zeichen erreichen weder FEHLER-Zeile noch Ausfall-Akte, weniger zeigt oft nur
die JSON-Huelle.
"""

# Begrenzter stderr-Auszug in der Envelope (W-NEU-ADAPTER-REASON-1): genug, um den
# Fehlergrund eines Anbieters zu tragen (z.B. Provider-Serverfehler), aber gedeckelt,
# damit kein Session-Log-Schwall die Rueckgabe flutet. Der Auszug ist bereits vom
# Ausgabe unveraendert (der Ausgabe-Riegel ist seit E1b-B abgebaut).
STDERR_TAIL_MAX = 2000

AGY_ARGV_MAX_ZEICHEN = 16000
"""Maximale Prompt-Laenge fuer `agy -p` als direkter argv-Wert.

Wert: 16000 Zeichen · Quelle: Messung B3 (16k gruen, 24k tot) · Konsequenz:
darueber ein zusaetzlicher Datei-Lesevorgang beim Modell.
"""

AGY_ZEILE_MAX = 32000
"""Laengste agy-Befehlszeile. Wert: 32000 Zeichen · Quelle: Windows-Grenze 32767
(CreateProcess) minus Reserve fuer `--log-file` · Konsequenz: Abbruch vor dem Start."""

# Kein `AGY_STANDARD_PRINT_TIMEOUT_MIN` mehr: der Adapter setzt `--print-timeout`
# jetzt IMMER ausdruecklich (`_agy_argv`). Der frueher hier gefuehrte CLI-Standard
# (5 Minuten laut W-AGY-1) ist damit unerheblich; `0s` heisst laut `agy --help`
# (1.4.6) „0 waits until the turn completes (default 0s)".
AGY_SETTINGS_PATH = echtes_home() / ".gemini" / "antigravity-cli" / "settings.json"

# Ticket #3126 E3a: Stufen-Endungen im agy-Modellnamen (`agy models` 1.5.22,
# 2026-12-03). Traegt der Name eine davon, setzt `_agy_argv` kein `--effort`.
AGY_STUFEN_SUFFIXE = ("-low", "-medium", "-high", "-xhigh")

# Ticket #3126 E1b: Schalter fuer den Pruefer-Modus des agy-Hakens
# (scripts/hooks/agy_gate_adapter.py). Reist nur an der Kindumgebung.
AGY_PRUEFER_ENV = "KS_AGY_PRUEFER"

# #3126 R4: git-Konfigurationswerte, die ein Fremdprogramm starten oder nach aussen gehen,
# per Prozess-Umgebung (GIT_CONFIG_PARAMETERS) fuer JEDES git, das der
# Pruefer-Lauf startet, neutralisiert (Git-Doku git-config): core.fsmonitor (Helfer bei jedem
# status), core.hooksPath (Haken), diff.external (Diff-Programm), core.pager/pager.<cmd>
# (Pager-Programm), core.sshCommand/core.askPass/credential.helper (Anmeldung, ssh),
# protocol.allow (Fernzugriff, ext::), gpg.program (Signatur-Pruefung bei log --show-signature),
# core.editor. diff.<treiber>.textconv hat keinen Joker-Schluessel: dort sichert der Haken
# `--no-textconv` (doppelt). hooksPath = os.devnull: kein Ordner, also kein Haken.
GIT_LEERER_BAUM = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
GIT_ATTR_SOURCE_AB = (2, 40)
AGY_GIT_KONFIG = (
    ("core.fsmonitor", "false"), ("core.hooksPath", os.devnull), ("diff.external", ""),
    ("core.pager", "cat"), ("core.sshCommand", ""), ("core.askPass", ""),
    ("credential.helper", ""), ("protocol.allow", "never"), ("gpg.program", "false"),
    ("core.editor", "true"), ("diff.guitool", ""),
    ("core.attributesFile", os.path.join(os.devnull, "attributes")),
    ("log.showSignature", "false"), ("gpg.openpgp.program", "false"),
    ("gpg.x509.program", "false"), ("gpg.ssh.program", "false"), ("gc.auto", "0"),
    ("maintenance.auto", "false"), ("trace2.normalTarget", ""), ("trace2.perfTarget", ""),
    ("trace2.eventTarget", ""),
    ("pager.log", "false"),
    ("pager.show", "false"), ("pager.diff", "false"), ("pager.status", "false"),
    ("pager.grep", "false"), ("pager.blame", "false"),
)


def _agy_git_attr_source_ok(git="git"):
    """(True, None), wenn die lokale git-Version `GIT_ATTR_SOURCE` kennt (ab 2.40); sonst
    (False, Grund). Ohne diese Unterstuetzung waere die Attribut-Sperre wirkungslos -> der
    Pruefer-Lauf bekommt keine command-Erlaubnis (fail-closed, #3126 R5)."""
    try:
        res = subprocess.run([git, "--version"], capture_output=True, text=True,
                             encoding="utf-8", timeout=20, check=False, **verborgen_kwargs())
        m = re.search(r"git version (\d+)\.(\d+)", res.stdout or "")
        if res.returncode == 0 and m and (int(m.group(1)), int(m.group(2))) >= GIT_ATTR_SOURCE_AB:
            return True, None
        grund = "git-Version nicht >= 2.40 (%s)" % ((res.stdout or "").strip() or "unlesbar")
    except (OSError, subprocess.SubprocessError) as exc:
        grund = "git nicht ausfuehrbar (%s)" % type(exc).__name__
    return False, "%s: GIT_ATTR_SOURCE nicht verfuegbar" % grund


GIT_PROGRAMM_SCHLUESSEL = (r"^(filter\..*\.(clean|smudge|process)|"
                           r"diff\..*\.(command|textconv))$")


def _agy_git_lokal_sauber(arbeitsordner, git="git"):
    """(True, None), wenn im Arbeitsordner (und seinem git-Repo, falls vorhanden) kein
    Programm ueber Attribute startbar ist: (a) `info/attributes` fehlt oder ist leer, (b) die
    lokale Konfiguration samt Includes hat kein `filter.*.clean|smudge|process` und kein
    `diff.*.command|textconv`. Laeuft in der gehaerteten Umgebung. Jeder Fehler -> (False, Grund)
    = keine command-Erlaubnis (fail-closed, #3126 R6). `.git/info/attributes` liest git auch
    mit GIT_ATTR_SOURCE; diese Luecke schliesst nur diese Pruefung."""
    try:
        env = clean_child_env(extra=_agy_git_haertung_env())

        res = subprocess.run([git, "-C", str(arbeitsordner), "rev-parse", "--git-path", "info/attributes"], capture_output=True,
                             text=True, encoding="utf-8", timeout=30, check=False,
                             env=env, **verborgen_kwargs())
        if res.returncode != 0:
            if "not a git repository" in (res.stderr or ""):
                return True, None  # kein Repo, kein git-Attribut-Weg
            return False, "git rev-parse fehlgeschlagen (%s)" % (res.stderr or "").strip()[:120]
        attr = Path(str(arbeitsordner)) / res.stdout.strip()
        if attr.is_file() and attr.stat().st_size > 0:
            return False, "git-Datei %s ist nicht leer" % attr
        res = subprocess.run([git, "-C", str(arbeitsordner), "config", "--includes", "--get-regexp", GIT_PROGRAMM_SCHLUESSEL], capture_output=True,
                             text=True, encoding="utf-8", timeout=30, check=False,
                             env=env, **verborgen_kwargs())
        if res.returncode == 1 and not (res.stdout or "").strip():
            return True, None
        if res.returncode == 0:
            return False, "lokale git-Konfiguration startet Programme (%s)" % (
                (res.stdout or "").splitlines()[0].split(" ")[0])
        return False, "git config fehlgeschlagen (rc %s)" % res.returncode
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return False, "Pruefung der lokalen git-Konfiguration fehlgeschlagen (%s)" % (
            type(exc).__name__)


def _agy_git_haertung_env():
    """Umgebung, die git-Helfer fuer den agy-Pruefer-Kindprozess abschaltet (#3126 R4)."""
    env = {"GIT_CONFIG_NOSYSTEM": "1",
           "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_PAGER": "cat",
           "GIT_ASKPASS": "", "GIT_SSH_COMMAND": "", "GIT_EDITOR": "true",
           # Programme ueber Attribute (filter.*.clean/smudge/process, diff.*.textconv/command,
           # merge.*.driver): leerer Baum als Attribut-Quelle = git liest weder .gitattributes
           # .gitattributes aus dem Arbeitsbaum (info/attributes: `_agy_git_lokal_sauber`).
           "GIT_ATTR_SOURCE": GIT_LEERER_BAUM, "GIT_ATTR_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": os.devnull}
    # GIT_CONFIG_PARAMETERS statt GIT_CONFIG_COUNT/KEY_n/VALUE_n: `clean_child_env` wirft jede
    # Variable mit `KEY` im Namen weg (Secret-Muster) - GIT_CONFIG_KEY_n kaeme nie im Kind an.
    env["GIT_CONFIG_PARAMETERS"] = " ".join(
        "'%s'='%s'" % (schluessel, wert) for schluessel, wert in AGY_GIT_KONFIG)
    return env

EX_OK = 0
EX_RUN_ERROR = 1
# 2 bleibt fuer argparse-Usage reserviert (kollidiert sonst mit EX_SECRET-Deutung).
# EX_USAGE benennt genau diese 2 — dieselbe Bedeutung, die der Exit-Vertrag schon
# fuehrt ("2=Aufruf/Usage", build.run_adapter-Docstring / WFB-DISPATCH-01). Kein
# neuer Code, nur ein Name fuer den bestehenden (SYS-NEUTRAL-REST A4: ein
# falscher/unbekannter Rollen-Name ist ein Aufruf-Fehler, kein Lauf-Fehler).
EX_USAGE = 2
EX_SECRET = 3
EX_TIMEOUT = 4
EX_NOT_FOUND = 5

# --------------------------------------------------------------------------- #
# S1a-1 (SYS-SICHTBARKEIT-01): Trace-Huelle um den Modell-Start.
#
# Zweck: JEDER Modell-Start des Bau-Systems wird sichtbar — Chat-Bau, Gegencheck,
# Panel, Abnahme laufen alle durch diese Datei. Ohne die Huelle sah der
# Spuren-Empfaenger nur den Ablaufplan (gemessen: run_type 100x `chain`, 0x `llm`).
#
# WAS NICHT IN DEN TRACE GEHT: Prompt-Text, Prompt-Pfad, Modell-Antwort. Das ist
# S2 und braucht eine eigene Groessen-Entscheidung ("keine stillen Limits").
# Deshalb eine EIGENE Huelle mit fester Feldliste statt @traceable direkt an
# cmd_run — der Dekorator legt SAEMTLICHE Argumente als `inputs` nach aussen,
# und cmd_run bekommt das ganze argparse-Namespace (gemessen, Bauplan M4).
#
# DREIFACH FAIL-OPEN, weil diese Datei P0-Infrastruktur ALLER sechs Sets ist:
#   1. Aus-Weiche   — ohne KS_SPUREN_AN wird gar keine Huelle gelegt.
#   2. Spaet-Import — `langsmith` wird NIE auf Modulebene geholt: Zeile 2 dieser
#      Datei sichert woertlich "Reine Stdlib" zu (SYS-NEUTRAL). Der Import
#      passiert erst HINTER der Aus-Weiche und gefangen.
#   3. Ausfuehrung  — jeder Fehler der Trace-Schicht wird gemeldet, nie an den
#      Aufrufer durchgereicht ("NIEMALS fatal fuer den eigentlichen
#      Modell-Lauf").
# In allen drei Faellen laeuft der Lauf GENAU EINMAL und liefert denselben Exit.
# --------------------------------------------------------------------------- #

TRACE_NAME = "cli_adapter.run"
"""Name des Trace-Eintrags. Wert: "cli_adapter.run" · Quelle: gewaehlt.
Konsequenz: unter diesem Namen erscheint jeder Modell-Start in Langfuse; eine
Aenderung bricht bestehende Filter/Auswertungen (S4/S5)."""

TRACE_AN_WERTE = ("1", "true", "yes", "on")
"""Welche Werte von KS_SPUREN_AN als "an" gelten. Quelle: die Doku des
SDK-Pakets nennt `true`; die uebrigen sind uebliche Schreibweisen und bewusst mit erlaubt.
Konsequenz: alles andere (auch leer/unbekannt) heisst AUS — fail-open."""

TRACE_SCHALTER_VAR = "KS_SPUREN_AN"
"""Das neutrale Tor der eigenen Mitschrift (W-LANGFUSE-UMSTIEG-1 E6a).

Wert: "KS_SPUREN_AN" · Quelle: Router-Entscheid E6a (der alte Spuren-Dienst wird
abgebaut, der Schalter traegt keinen Anbieter-Namen mehr) · Konsequenz: nur diese
Variable entscheidet, ob die Huelle, das Urteil-Anhaengen und die Wellen-Werte
laufen. `LANGSMITH_TRACING` wird von der Huelle selbst im eigenen Prozess
gesetzt (SDK-Vertrag fuer `@traceable`) und ist KEIN Tor mehr."""

TRACE_UNBEKANNT = "unbekannt"
"""Platzhalter, wenn ein Aufrufer keine Set-/Welle-Kennung mitgibt.
Quelle: gewaehlt · Konsequenz: die Luecke steht SICHTBAR im Trace, statt zu
fehlen. Heute betrifft das drei der vier Aufrufer (Bauplan M1) — S1a-2 reicht
die Kennung dort nach; bis dahin ist `unbekannt` der ehrliche Stand.
GILT NUR fuer set_id/welle_id: `cli` und `model` sind Pflichtargumente, ein
fehlender Wert waere dort ein Aufruf-Fehler und darf nicht kosmetisch
zugedeckt werden (Audit-Runde 1, Befund 4)."""

TRACE_ERGEBNIS_FELDER = ("duration_s", "returncode", "run_status", "abbruch_grund")
"""Welche Lauf-Werte aus `_LETZTER_LAUF` in den Trace wandern.
Quelle: Bauplan Schicht 4 · Konsequenz: genau diese vier stehen am Eintrag,
`raw_output`/`stderr_tail` bewusst NICHT (Modelltext ist Stufe S2)."""

TRACE_ERGEBNIS_OPTIONAL = ("verbrauch_quelle", "verbrauch_cache", "kontingent_ende")
"""Wie oben, aber nur wenn der Lauf den Wert gesetzt hat (W6 #1508):
`verbrauch_quelle` = `pi`/`agy` (Token-Generation erzeugt), `pi_unvollstaendig`
(erzeugt, Nebenzahlen lueckenhaft), `unvollstaendig` (der Anbieter meldete
Usage, aber mindestens eine Pflichtzahl `input`/`output` fehlte in einer
gezaehlten Antwort -> KEINE Generation, nie eine Null als Messwert),
`export_fehler` (echte Zahlen da, der Export scheiterte -> laut auf stderr,
keine Generation) oder `fehlt` (der Anbieter lieferte nichts) — so bleiben
die Faelle in der Spur unterscheidbar und zaehlbar.
`verbrauch_cache` = `fehlt`, wenn der Anbieter Cache-Zahlen (pi: `cacheRead`/
`cacheWrite`) in mindestens einer gezaehlten Antwort nicht meldete: die
Generation traegt dann nur die gemeldete Eingabe OHNE Cache-Anteil und keine
Cache-Details (nie eine Null als Messwert)."""

TRACE_MODUS_VAR = "LANGSMITH_TRACING_MODE"
"""E1a-1 (SYS-LANGSTACK-01): der Schalter des ANBIETERS, kein Eigenbau.
Wert: "LANGSMITH_TRACING_MODE" · Quelle: `langsmith/client.py:162-215`
(`_resolve_tracing_mode`, Paket 0.10.10, am installierten Stand nachgelesen).
Konsequenz: setzt der Aufrufer ihn selbst, gilt SEIN Wert — wir ueberschreiben
nie. Die Versand-Sperre hat Vorrang: Ohne OpenTelemetry-Pakete oder mit
unbrauchbarer Sammler-Adresse laeuft der Aufruf ohne Huellen-Mitschrift,
unabhaengig vom Modus."""

TRACE_MODUS = "otel"
"""Welchen Aufzeichnungs-Weg wir waehlen, wenn niemand etwas vorgibt.
Wert: "otel" · Quelle: `langsmith/client.py:126` kennt genau drei Werte —
`langsmith` (alter Weg), `otel` (nur OpenTelemetry), `hybrid` (beides).

WARUM "otel" und nicht mehr "hybrid": `hybrid` war die Reissleine von E1a-1 —
beide Wege gleichzeitig, solange der neue ungemessen war. **Gemessen
2026-08-12, damit erledigt (PROT_2026-08-12_set-r-3 §27):**

  * `hybrid` schreibt JEDEN Lauf ZWEIMAL ins Konto: zwei Wurzel-Eintraege mit
    verschiedener `trace_id`, gleiche Eingabe, gleiche Ausgabe, gleiche
    S1b-Unter-Eintraege (10 gegen 10). Belegt an vier Laeufen ueber zwei
    unabhaengige Abfragen (Server-Filter auf `metadata.welle_id` + roher
    Durchlauf). Kein Datenverlust — aber jede Zaehlung ueber Eintraege zaehlt
    doppelt.
  * `otel` allein: EIN Wurzel-Eintrag, Unter-Eintraege bleiben (Lauf
    `MESS-OTEL-1`, `opencode` mit Werkzeug-Griff: 4 Kinder inklusive `read`).
    Der neue Weg traegt den Bestand also vollstaendig; die Reissleine wird
    nicht gebraucht.

KONSEQUENZ: ein Eintrag je Lauf, und er traegt FUENF Merkmale mehr als der alte
(`OTEL_TRACE_ID`, `OTEL_SPAN_ID`, `ls_provider`, zwei `otel.resource.*`).
Setzt ein Aufrufer `LANGSMITH_TRACING_MODE` selbst, gilt SEIN Wert — auch
`hybrid` oder `langsmith`, falls der alte Weg je zurueckgeholt werden muss.
Die Versand-Sperre bleibt unabhaengig vom Modus wirksam: Ohne OpenTelemetry-
Pakete oder mit unbrauchbarer Sammler-Adresse laeuft der Aufruf ohne
Huellen-Mitschrift."""

TRACE_OTLP_VAR = "OTEL_EXPORTER_OTLP_ENDPOINT"
TRACE_OTLP_PFAD = "/v1/traces"
"""E1a-1 + E6 (W-LANGFUSE-DOPPEL-1): das Ziel der Spur-Sendung von Hand setzen.

Bis E6 stand hier der Direktweg zum Anbieter (`api.smith.langchain.com/otel`);
seit E6 geht die Huelle ueber den LOKALEN Sammel-Dienst, damit auch sie
umbenannt und an beide Ausgaenge verteilt wird (Bauplan B4 DOPPEL-1 E6).

**Der Vollpfad ist Pflicht.** `langsmith/_internal/otel/_otel_client.py:77-111`
(Paket 0.10.10) baut `<api_url>/otel` und reicht das als `endpoint=` direkt an
`OTLPSpanExporter` weiter; der generische OTel-Weg haengt `/v1/traces` selbst an,
dieser Weg NICHT (Bauplan B0:248). Am echten Dienst gemessen: `/otel` -> 404.

Wert: `<KS_OTEL_COLLECTOR_ENDPOINT oder OTEL_COLLECTOR_ENDPOINT>/v1/traces` ·
Quelle: OTLP/HTTP-Konvention + Bauplan B0:248 · Konsequenz: ohne diese Zeile
laeuft jeder Lauf weiter (fail-open), sendet aber am Sammel-Dienst vorbei und
kommt in Langfuse nie an. Setzt ein Aufrufer die Variable selbst, wird sein
Ziel um einen fehlenden Spuren-Pfad ergaenzt; abschliessende Schraegstriche
im Pfad werden entfernt, Abfrage und Fragment bleiben erhalten."""

TRACE_METADATA_FELDER = (
    "cli", "model", "rolle", "wahl_grund", "freigabe_ausnahme",
    "set_id", "welle_id", "anlass", "pruef_art",
    "pruefung_id", "pruef_runde", "pruef_platz", "pruef_versuch",
    "prompt_fassung",
    "konto", "kostenart", "kontingent_start",
    "bau_versuch", "bau_stufe", "bau_wechsel", "bau_weiterzug",
    "verbrauch_von", "verbrauch_bis", "verbrauch_nachrichten", "verbrauch_unlesbar",
)
"""Welche unserer Felder als METADATEN mitgehen statt nur als Eingabe.
Quelle: `langsmith/_internal/otel/_otel_exporter.py:101,588-595` — der Exporter
des Anbieters haengt jedes Metadaten-Paar als `langsmith.metadata.<name>` an die
Spur. Genau diese Benennung nimmt der Empfaenger an (Messung VII).
Konsequenz: dieselben Werte stehen dann ZWEIMAL an der Spur — als Eingabe
(heutiges Verhalten, unveraendert) und als Merkmal (neu, maschinell filterbar).
Das ist Absicht: der heutige Weg bleibt unangetastet.
E1d: `cli`, `model` und `rolle` sind dazugekommen — die Quell-Angaben "welche
CLI, welches Modell, welche Rolle" standen bisher nur im Eingabe-Block und waren
damit nicht maschinell filterbar. Folge (bewusst, KEINE Verhaltens-Aenderung):
liegt keine Rolle vor, fehlt der Schluessel ganz statt "unbekannt" (Eintrage-
Regel in `_trace_felder`: nur bei wahrem Wert) — rollenlose Laeufe erscheinen in
einer Gruppierung nach Rolle GAR NICHT, die Luecke bleibt so sichtbar.
W1c-E1: der Rollen-Wert kommt aus `_mitschrift_rolle` (Etikett `--lauf-rolle`
vor `--rolle` vor opencode-Maschinen-Schild); fehlt alles, warnt `main` laut."""

TRACEPARENT_VAR = "TRACEPARENT"
"""Wie der Faden an das Kind weitergereicht wird.
Wert: "TRACEPARENT" · Quelle: W3C Trace Context, die Umgebungs-Variable ist die
uebliche Uebergabe an einen Kindprozess.
Konsequenz: das Kind kann seine eigenen Spuren UNTER unsere haengen. Es wird
ueber `clean_child_env(extra=…)` gesetzt, also NACH der Allowlist — und ist kein
Geheimnis, die Denylist greift nicht (`scripts/clean_child_env.py:100-105`).
OHNE E1a-2 (Uebersetzer) bleibt das folgenlos: Claude Code sendet seine Spuren
an sein eigenes Ziel. Der Faden liegt dann bereit, ohne schon zu tragen — das
ist der bewusste Zuschnitt dieser Teil-Welle, keine Luecke."""

_TRACEPARENT = {}
"""Uebergabe-Slot fuer den Faden, gleiche Bauart wie `_LETZTER_LAUF`: die
Trace-Huelle legt ihn ab, `_spawn` liest ihn. Warum ein Slot und kein Argument:
zwischen Huelle und `_spawn` liegen `cmd_run` und `_claude_argv` — eine
durchgereichte Signatur haette vier Stellen geaendert statt einer."""

_KIND_TELEMETRIE = {}
"""Uebergabe-Slot fuer die E1a-2-Kind-Telemetrie (Claude-Zweig), gleiche
Bauart wie `_TRACEPARENT`: `cmd_run` fuellt ihn, `_spawn` liest ihn."""

_SELBST_SENDENDE_TELEMETRIE_CLIS = frozenset({"claude"})
"""Nur Claude sendet selbst: `_kind_telemetrie` aktiviert seinen OTLP-Exporter.
Opencodes Env ist historisch, sein Plugin abgeschaltet (`_opencode_kind_env`);
agy/pi melden Verbrauch ueber den Adapter, nicht als eigene Kind-Sender."""

OTEL_COLLECTOR_ENDPOINT = "http://127.0.0.1:4318"
"""Adresse des lokalen Uebersetzer-Dienstes (W-LANGSTACK-E1A-2).
Wert: OTLP/HTTP-Empfaenger des Collectors aus `config/otel_collector.yaml` ·
Quelle: Bauplan SYS-LANGSTACK-01, Messung I · Konsequenz: das Kind sendet an
localhost, nie direkt an den Anbieter. Ueberschreibbar per
`KS_OTEL_COLLECTOR_ENDPOINT` (z. B. anderer Port in Tests)."""

KIND_TELEMETRIE_SCHALTER = {
    # Beleg: Bauplan SYS-LANGSTACK-01, Messung I / Schritt 2 — Werte aus der
    # Anbieter-Doku (code.claude.com/docs/en/monitoring-usage).
    "CLAUDE_CODE_ENABLE_TELEMETRY": "1",          # schaltet die Mitschrift EIN
    "CLAUDE_CODE_ENHANCED_TELEMETRY_BETA": "1",   # die 26 Merkmale (Beta-Schalter)
    "OTEL_TRACES_EXPORTER": "otlp",               # Spuren per OTLP raus
    "OTEL_METRICS_EXPORTER": "none",              # nur Spuren: Sammel-Dienst hat keine Metrik-Strecke
    "OTEL_LOGS_EXPORTER": "none",                 # dito
    "OTEL_EXPORTER_OTLP_PROTOCOL": "http/protobuf",
}
"""E1a-2: welche Umgebungs-Variablen das Claude-Kind zur Mitschrift braucht.
BEWUSST KEIN `OTEL_EXPORTER_OTLP_HEADERS`: der Uebersetzer laeuft lokal und
meldet sich selbst bei Langfuse an (`LF_BASIC`) — das Kind braucht NIE einen
Schluessel. Die
Secret-Sperre in `clean_child_env` prueft NAMEN, nicht Werte; ein Header-Feld
mit dem Schluessel im Wert wuerde durchrutschen. Dieser Weg vermeidet das
strukturell (Bauplan, HART-Auflage)."""


OPENCODE_TELEMETRIE_SCHALTER = {
    # Beleg: Bauplan SYS-LANGSTACK-01, E1b — Werte aus der README des Plugins
    # `@devtheops/opencode-plugin-otel` (1.5.1, auf opencode 1.18.10 gemessen:
    # Sitzung, Modell-Aufrufe UND Werkzeug-Griffe kommen mit Token an).
    "OPENCODE_ENABLE_TELEMETRY": "1",          # schaltet die Mitschrift EIN
    "OPENCODE_OTLP_PROTOCOL": "http/protobuf", # derselbe Draht wie Claude-Zweig
}
"""Historisches E1b-1-Plugin-Env, seit #575 ohne aktives V1-OTEL-Plugin.
Welle D meldet Tokens stattdessen aus step_finish als Adapter-Generation;
dieses Env allein erzeugt keine Token-Spuren. ZWEI Konstanten (diese + KIND_TELEMETRIE_SCHALTER), EIN Ursprung: beide
beziehen ihre Ziel-Adresse aus OTEL_COLLECTOR_ENDPOINT. BEWUSST KEIN
`OPENCODE_OTLP_HEADERS`: derselbe Grund wie im Claude-Zweig oben — der
Uebersetzer meldet sich selbst bei Langfuse an, das Kind braucht NIE einen
Schluessel (Bauplan, HART-Auflage)."""

OPENCODE_SPAN_MERKMALE = (
    # (Feld aus `_trace_felder`, Merkmalsname am Plugin). `OPENCODE_SPAN_ATTRIBUTES`
    # haengt beliebige Merkmale an jede Spur — gemessen kommen sie bis zum
    # Uebersetzer, der damalige Empfaenger verwarf unbekannte Namen (Bauplan,
    # Messung VII);
    # die Umbenennung nach `langsmith.metadata.*` macht `config/otel_collector.yaml`.
    ("set_id", "ks.set"),
    ("welle_id", "ks.welle"),
    ("anlass", "ks.anlass"),
)

def _span_merkmal_wert(wert):
    """Saubert EINEN Wert fuer `OPENCODE_SPAN_ATTRIBUTES` (Format: `name=wert,...`).

    Komma und Gleichheitszeichen wuerden die Liste zerlegen — ein `=` im Wert
    liessen den Namensteil falsch enden, ein Komma einen Schein-Eintrag
    entstehen. Sie werden ENTFERNT (nicht ersetzt): die Werte sind
    Buchhaltungs-Kennungen (set-ids, welle-ids), keine Freitexte — ein
    fehlendes Zeichen ist lesbarer als ein Ersatzzeichen, und beide Trenner
    kommen in den geschlossenen Wertemengen (TRACE_ANLAESSE, Set-/Welle-IDs)
    ohnehin nicht vor.
    """
    return str(wert).replace(",", "").replace("=", "").strip()


def _opencode_kind_env(args):
    """Historisches E1b-1-Plugin-Env fuer das opencode-Kind (Plugin deaktiviert).

    Aktueller Token-Weg: OpencodeVerbrauch -> _verbrauch_in_spur, nicht Plugin.

    Vorbedingung (`_kind_telemetrie` garantiert): Mitschrift ist AN.
    `args` ist dasselbe Argument-Objekt, aus dem die Huelle ihre Felder fuellt
    (`_trace_felder`) — KEINE zweite Quelle. Fehlt eine Angabe, fehlt sie in
    der Liste (kein "unbekannt"-Platzhalter, s. u.).
    """
    basis = (os.environ.get("KS_OTEL_COLLECTOR_ENDPOINT", "").strip()
             or OTEL_COLLECTOR_ENDPOINT)
    out = dict(OPENCODE_TELEMETRIE_SCHALTER)
    # ADRESSE UNTERSCHEIDET SICH VOM CLAUDE-ZWEIG: Claude bekommt den vollen
    # Pfad `…/v1/traces`, das opencode-Plugin die BASIS — es haengt `/v1/traces`
    # selbst an (README des Plugins). Ein Ursprung (OTEL_COLLECTOR_ENDPOINT),
    # zwei Zuschnitte.
    out["OPENCODE_OTLP_ENDPOINT"] = basis.rstrip("/")
    # Span-Merkmale aus `_trace_felder` — DIE vorhandene Feld-Sammlung, nicht
    # neu gesammelt. `_trace_felder` ersetzt fehlende Angaben durch
    # TRACE_UNBEKANNT; hier wird der Platzhalter ZURUECKGEFILTERT, damit eine
    # fehlende Angabe fehlt statt "unbekannt" zu heissen (Aufgaben-Vorgabe E1b-1).
    merkmale = _kind_merkmale(args)
    if merkmale:
        out["OPENCODE_SPAN_ATTRIBUTES"] = merkmale
    # else: keine Angaben vorhanden -> der Schluessel fehlt GANZ. Ein leerer
    # Wert ist im Plugin nicht gemessen; fehlend ist die sichere Seite.
    # BAUM-1 (W-LANGFUSE-BAUM-1): SEIT HEUTE GESETZT — das Plugin haengt seine
    # Kind-Spuren an diesen Faden. Der alte Verzicht (W-LANGSTACK-E1B-1,
    # "BEWUSST KEIN OPENCODE_TRACEPARENT") galt gegen den stillen Verlust beim
    # alten Spuren-Dienst: die Kind-Spur traf dort vor der Huelle ein und
    # wurde weggeworfen (gemessen: 4 gesendet / 0 sichtbar). E0 hat jetzt
    # gemessen, dass der Faden ohne Verlust traegt, sobald zwei Bauteile stehen:
    #   * die Run-ID der Huelle wird vorab festgelegt (`langsmith_extra.run_id`)
    #     und der Faden geht als Huellen-Merkmal `ks_tp` mit (in `_mit_trace`);
    #   * der Sammel-Dienst schreibt die Kennungen der Huelle auf den Faden um
    #     (`transform/huelle`) — Langfuse ordnet Kinder VOR dem Elternteil
    #     korrekt ein (E0, Lauf 2/3, kein Verlust).
    # Der Sammel-Dienst hat nur noch einen Ausgang, Langfuse
    # (`config/otel_collector.yaml`); eine zweite Strecke gibt es nicht mehr.
    # Fehlt der Faden (Altlauf, Fehler): Schluessel ganz weg — Altzustand,
    # getrennter Baum, kein Verlust.
    faden = _TRACEPARENT.get(TRACEPARENT_VAR)
    if faden:
        out["OPENCODE_TRACEPARENT"] = faden
    return out


def _kind_merkmale(args):
    """Set/Welle/Anlass fuer beide Kind-Zweige, ohne fehlende oder leere Werte."""
    merkmale = []
    if args is not None:
        felder = _trace_felder(args, mit_kontingent=False)
        for feld, name in OPENCODE_SPAN_MERKMALE:
            wert = felder.get(feld)
            if wert and wert != TRACE_UNBEKANNT:
                wert = _span_merkmal_wert(wert)
                if wert:
                    merkmale.append("%s=%s" % (name, wert))
    return ",".join(merkmale)


def _kind_telemetrie(cli, args=None):
    """E1a-2/E1b-1: das Telemetrie-Env fuer das Kind — NUR bei Mitschrift an.

    EIN Einstieg, zwei Zweige: `claude` bekommt die E1a-2-Schalter und seit B2
    Resource-Merkmale; `opencode` bekommt das Plugin-Env (`_opencode_kind_env`).
    Sonst leeres Dict und der Lauf laeuft EXAKT wie heute. Beide Zweige lesen
    Set/Welle/Anlass aus `args`, fehlende Angaben fehlen auch im Kind-Env.
    Eine Ordner-Einstellungs-Datei im Arbeitsordner des Kindes
    (`.claude/settings.local.json`, `env.OTEL_RESOURCE_ATTRIBUTES`) ersetzt
    diese Kennzeichen vollstaendig (gemessen MB3, 2026-10-08). Eine Sitzung
    aus der Desktop-App nimmt ein Kennzeichen aus dieser Datei dagegen nicht
    an, weder sie selbst noch ihr eingebauter Helfer (gemessen MB3, 2026-10-08).
    """
    if not _trace_an():
        return {}
    if cli == "opencode":
        return _opencode_kind_env(args)
    if cli != "claude":
        return {}
    basis = (os.environ.get("KS_OTEL_COLLECTOR_ENDPOINT", "").strip()
             or OTEL_COLLECTOR_ENDPOINT)
    out = dict(KIND_TELEMETRIE_SCHALTER)
    # Der Collector-Empfaenger erwartet den VOLLEN Pfad /v1/traces (OTLP/HTTP-
    # Konvention) — im Gegensatz zum Exporter der Huellen-Spur haengt das
    # Claude-Kind nichts selbst an, es uebernimmt die Adresse woertlich.
    out["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] = basis.rstrip("/") + "/v1/traces"
    merkmale = _kind_merkmale(args)
    # BAUM-1 (W-LANGFUSE-BAUM-1): derselbe Faden auch an das Claude-Kind —
    # als RESOURCE-Attribut `ks.traceparent` (TRACE_FADEN_MERKMAL_BAUM); der
    # Sammel-Dienst liest ihn in der Langfuse-Strecke in `transform/baum` und
    # haengt `claude_code.*` an die (durch `transform/huelle` umgeschriebene)
    # Huellen-Spur unter der Langfuse-Strecke. Claude selbst uebernimmt den
    # Faden NICHT (gemessen, W-LANGSTACK-E1A-2) — deshalb der Umweg ueber das
    # Merkmal. Fehlt der Faden: Schluessel ganz weg, Altzustand (Waise unter
    # `transform/waise`).
    faden = _TRACEPARENT.get(TRACEPARENT_VAR)
    if faden:
        # Der Faden kann die Liste nicht zerlegen: kein Komma, kein `=`
        # (W3C-Format: nur Hex + Bindestrich) — kein `_span_merkmal_wert`.
        traeger = TRACE_FADEN_MERKMAL_BAUM + "=" + faden
        merkmale = merkmale + "," + traeger if merkmale else traeger
    if merkmale:
        out["OTEL_RESOURCE_ATTRIBUTES"] = merkmale
    return out

_LETZTER_LAUF = {}
"""Uebergabe-Slot: `cmd_run` legt hier die Lauf-Werte ab, die NICHT im
Rueckgabewert stecken (der ist nur der Exit-Code) — die Trace-Huelle liest sie.

Warum ein Slot und kein zweiter Rueckgabewert: `cmd_run` wird von Tests und
Fixtures direkt gerufen; eine geaenderte Signatur braeche sie. Warum unbedenklich:
ein `cli_adapter`-Prozess fuehrt GENAU EINEN Lauf aus, und die Huelle leert den
Slot vor dem Lauf — es kann kein Wert eines fremden Laufs stehenbleiben."""


def _trace_an():
    """Riegel 1 — Aus-Weiche. Ohne den Schalter passiert gar nichts."""
    return os.environ.get(TRACE_SCHALTER_VAR, "").strip().lower() in TRACE_AN_WERTE


TRACE_ANLAESSE = ("bau", "pruefung", "panel", "abnahme", "smoke", "sitzung")
"""S1c — WOFUER ein Lauf gefahren wurde. GESCHLOSSENE Wertemenge, je ein Wert
je Aufrufer: `bau` (build.py) · `pruefung` (gegencheck.py, inkl. Kontra- und
Code-Audit-Laeufen, die ueber dasselbe Werkzeug gehen) · `panel`
(panel_plan_dispatch.py) · `abnahme` (abnahme_router_matrix.py) · `smoke`
(adapter_smoke.py).

WARUM GESCHLOSSEN und nicht freier Text: Bau-Fehlerbild 2 ("Der positionsblinde
Leser", Befund-Akte MEMO_Bau-Fehlerbilder) hat zweimal belegt, dass ein
unbekannter Zustandswert still durchfaellt. Ein Fremdwert prallt deshalb mit
Exit 2 ab (argparse `choices`), gleiche Haltung wie `--rolle` (:1297-1302).

WARUM KEIN DEFAULT auf `bau`: ein falscher Wert waere schlimmer als ein
sichtbar leerer. Fehlt der Schalter, steht `TRACE_UNBEKANNT` — und genau das
ist der Melder fuer einen vergessenen Aufrufer (Bauplan S1c, Mittel 2): er
erscheint im Konto als `anlass=unbekannt`, in derselben Tabelle wie alle
anderen. Zwei Versuche, dieselbe Vollstaendigkeit ueber Quelltext-Analyse zu
garantieren (Grep, dann AST), sind in den Gegencheck-Runden 1 und 2 an den
gemischten Pfad-Bauformen der Aufrufer gescheitert und wurden gestrichen."""


TRACE_PRUEF_ARTEN = ("plan", "audit", "kontra", "smoke", "treue", "beispiel", "go_nachpruefung", "go_sichtung", "holdout")
"""E11b-0 — WELCHE Art Pruefung gefahren wurde.

GESCHLOSSENE Wertemenge neben `anlass`: `anlass` erklaert den Verbrauch
(`pruefung`), `pruef_art` die Qualitaets-Station. Kein Default: der Wert muss
vom Aufrufer kommen, der seine Station kennt; Fremdwerte prallen per argparse
`choices` ab.
"""


# Wert: drei Arten; Quelle: W8b-E0/E4b; Konsequenz: nur diese erhalten Lesegrenzen.
BEGRENZTES_LESEN_PRUEF_ARTEN = ("treue", "go_nachpruefung", "go_sichtung")

TRACE_LAUF_ROLLEN = (
    "bauer", "planer", "pruefer", "pruefer-audit", "pruefer-plan", "kontra",
    "treue", "smoke", "spaeher", "klassifikator", "abnahme", "messung", "worker",
    "pruefer-beispiel", "go_nachpruefung", "go_sichtung", "test-schreiber",
    "hauptsitzung", "helfer",
)
"""W1c-E1 (#1502) — IN WELCHER ROLLE das Modell arbeitet, als reines
Mitschrift-Etikett (`--lauf-rolle`, Merkmal `rolle` an der Huelle).

GESCHLOSSENE Wertemenge wie `anlass`/`pruef_art`; Fremdwert = Exit 2 (argparse
`choices`). Je Aufrufer ein Wert:
  bauer          build.py (Default ihres `--lauf-rolle`)
  planer         graph_prototype_w_graph2.py plandoc_node (Plan-Schreiben ueber build.py)
  test-schreiber graph_prototype_w_graph2.py beispiel_node (Beispiel-Tests vor dem Bau)
  pruefer-audit / pruefer-plan / kontra / treue / smoke
                 gegencheck.py je `--pruef-art` (kontra.py faehrt ueber gegencheck)
  pruefer        gegencheck.py ohne `--pruef-art`; holdout_probe.py Schreiber
  spaeher        holdout_probe.py Ausfuehrer (Rolle ks-recon-empirie)
  klassifikator  classifier.py
  abnahme        abnahme_router_matrix.py
  smoke          adapter_smoke.py
  messung        Mess-/Bench-Laeufe (langstack_*, scripts/bench/*, tools/lern_vergleich)
  worker         worker_start.py (SYS-WORKER-01 W1-E2b, Bericht-Text der Worker)

WARUM ein EIGENER Schalter neben `--rolle`: `--rolle` ist bei opencode/pi ein
START-Schalter und muss eine Rollendatei `.opencode/agent/<name>.md` haben
(`_resolve_rolle`, fail-closed). Etiketten wie `pruefer-audit` haben keine
solche Datei; ueber `--rolle` gesendet braechen sie jeden opencode-Lauf mit
Exit 2. `--lauf-rolle` geht deshalb NIE an ein CLI-argv — der opencode-/pi-Start
bleibt byte-gleich. Welcher Wert ins Merkmal kommt: `_mitschrift_rolle`."""


def _mitschrift_rolle(args):
    """W1c-E1: der Wert des Merkmals `rolle` an der Huelle — eine Stelle fuer
    `_trace_felder` und die Warnung in `main`.

    Vorrang (Wert · Quelle · Konsequenz, nichts davon still):
      1. `--lauf-rolle` (TRACE_LAUF_ROLLEN) — das Etikett des Aufrufers.
      2. `--rolle` — Start-Rolle (opencode/pi) bzw. Mitschrift-Feld (agy/claude),
         Stand vor W1c; Altaufrufer behalten so ihr Merkmal.
      3. `OC_MASCHINEN_ROLLE` bei `--cli opencode` ohne beides — genau das
         Schild, mit dem cmd_run den Lauf startet (W-NEUTRAL-M6-2); es zaehlt
         als gesetzt, weil der Lauf wirklich in dieser Rolle laeuft.
      sonst None — dann fehlt das Merkmal und `main` warnt laut auf stderr.
    """
    etikett = getattr(args, "lauf_rolle", None)
    if etikett:
        return str(etikett)
    start = getattr(args, "rolle", None)
    if start:
        return str(start)
    if getattr(args, "cli", None) == "opencode":
        return OC_MASCHINEN_ROLLE
    return None


def prompt_fassung(text: str) -> str:
    """W5a: 48 Bit der UTF-8-Vorlage, CRLF/LF-gleich (Router-Wahl)."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:12]


def prompt_fassung_argument(wert: str) -> str:
    """Gemeinsamer argparse-Vertrag fuer die 12-stellige Hex-Kennung."""
    if re.fullmatch(r"[0-9a-fA-F]{12}", wert) is None:
        raise argparse.ArgumentTypeError("erwartet 12 Hex-Zeichen (0-9, a-f, A-F)")
    return wert.lower()


def _trace_felder(args, *, mit_kontingent=True):
    """Die AUSDRUECKLICHE Feldliste — nie das ganze args-Objekt (Bauplan M4).

    Nur Zeichenketten: damit kann die Serialisierung der Trace-Schicht praktisch
    nicht scheitern. Prompt-Pfad, Prompt-Text und Modell-Antwort sind bewusst
    NICHT dabei. Kind-Merkmale setzen `mit_kontingent=False`, damit je Lauf
    nur die Huelle am Start und Ende die lokale Verlaufsdatei liest.
    """
    felder = {
        # cli/model OHNE Platzhalter — Pflichtargumente, siehe TRACE_UNBEKANNT.
        "cli": getattr(args, "cli", None),
        "model": getattr(args, "model", None),
        "set_id": getattr(args, "set_id", None) or TRACE_UNBEKANNT,
        "welle_id": getattr(args, "welle_id", None) or TRACE_UNBEKANNT,
        # S1c: gleiche Platzhalter-Haltung wie set_id/welle_id — die Luecke
        # steht SICHTBAR im Eintrag, statt zu fehlen.
        "anlass": getattr(args, "anlass", None) or TRACE_UNBEKANNT,
        "pruef_art": getattr(args, "pruef_art", None) or TRACE_UNBEKANNT,
    }
    # W1c-E1: die Rolle kommt aus EINER Vorrang-Stelle (`_mitschrift_rolle`).
    rolle = _mitschrift_rolle(args)
    if rolle:
        felder["rolle"] = rolle
    for name in (
        "effort", "wahl_grund", "freigabe_ausnahme", "pruefung_id", "pruef_runde", "pruef_platz",
        "pruef_versuch", "prompt_fassung",
        "verbrauch_von", "verbrauch_bis", "verbrauch_nachrichten", "verbrauch_unlesbar",
    ):
        wert = getattr(args, name, None)
        if wert:
            felder[name] = str(wert)
    for name in ("bau_versuch", "bau_stufe", "bau_wechsel", "bau_weiterzug"):
        wert = getattr(args, name, None)
        if wert is not None:
            felder[name] = str(wert)
    # W-MW-1a: optionale Messung an der lokalen Dateigrenze, nie Lauf-Fehler.
    try:
        from model_registry import konto
        from lauf_kosten import kostenart, kontingent_stand
        kontolabel = konto(args.model, args.cli)
        if kontolabel:
            felder["konto"] = kontolabel
            felder["kostenart"] = kostenart(kontolabel)
            if mit_kontingent and felder['anlass'] != 'sitzung' and _trace_an():
                stand = kontingent_stand(kontolabel, modell=args.model)
                if stand:
                    felder["kontingent_start"] = stand
    except Exception:
        sys.stderr.write("[trace] Kosten-/Kontingent-Messung am Start fehlgeschlagen.\n")
    return {k: (v if isinstance(v, str) else str(v)) for k, v in felder.items()}


def _trace_modus_setzen():
    """E1a-1/E6/E6a: SDK-Schalter setzen, Modus vorbelegen, Ziel vervollstaendigen.

    Riegel 1 (Aus-Weiche) liegt davor: ohne `KS_SPUREN_AN` wird diese
    Funktion nie gerufen. Fail-open fuer den Lauf, nicht fuer den Versand:
    Erfolg gibt True zurueck; bei Fehler wird laut False gemeldet und der
    SDK-Schalter ausgeschaltet. Die Huelle laeuft dann ohne Mitschrift weiter.

    E6a (W-LANGFUSE-UMSTIEG-1): Zusaetzlich wird `LANGSMITH_TRACING` im
    EIGENEN Prozess gesetzt — bewusst IMMER, nicht nur wenn leer: der
    SDK-Vertrag des Pakets ist, dass `@traceable` nur bei diesem Namen schreibt
    (am installierten SDK abgelesen), und bei `KS_SPUREN_AN` an entscheidet
    allein der neue Schalter. Die Huelle bleibt auf dem SDK (Etappe E6d).

    E6 (W-LANGFUSE-DOPPEL-1): Ziel ist der lokale Sammel-Dienst; die Adresse
    kommt aus derselben Quelle wie die Kind-Telemetrie
    (`KS_OTEL_COLLECTOR_ENDPOINT`, sonst `OTEL_COLLECTOR_ENDPOINT`).
    """
    try:
        basis = (os.environ.get(TRACE_OTLP_VAR, "").strip()
                 or os.environ.get("KS_OTEL_COLLECTOR_ENDPOINT", "").strip()
                 or OTEL_COLLECTOR_ENDPOINT)
        # Wie langsmith 0.18.2: nur fehlenden Spuren-Pfad ergaenzen.
        # URL-Teile getrennt halten, damit Abfragen nicht zum Pfad werden.
        teile = urllib.parse.urlsplit(basis)
        # urlsplit validiert Zahl und Bereich des Ports erst beim Zugriff.
        _ = teile.port
        if teile.scheme not in {"http", "https"} or not teile.hostname:
            raise ValueError("Sammler-Ziel ohne HTTP(S) oder Rechnername")
        teile = teile._replace(path=teile.path.rstrip("/"))
        if not teile.path.endswith("/traces"):
            teile = teile._replace(path=teile.path + TRACE_OTLP_PFAD)
        ziel = urllib.parse.urlunsplit(teile)
        # Erst nach erfolgreicher Ziel-Pruefung darf das SDK aktiviert werden.
        if not os.environ.get(TRACE_MODUS_VAR, "").strip():
            os.environ[TRACE_MODUS_VAR] = TRACE_MODUS
        os.environ[TRACE_OTLP_VAR] = ziel
        # Wert: beide OTLP-Ziele gleich dem vervollstaendigten Ziel.
        # Quelle: langsmith 0.18.2, get_otlp_tracer_provider() bevorzugt
        # TRACES_ENDPOINT; 0.10.10 las nur ENDPOINT. Konsequenz: dieselbe
        # Route in beiden Fassungen, nur im eigenen Prozess (Kind-Env gesaeubert).
        traces_var = "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"
        vorher = os.environ.get(traces_var, "")
        os.environ[traces_var] = ziel
        if vorher.strip() and vorher != ziel:
            # Keine Adressen ausgeben: der vorgefundene Wert kann Secrets tragen.
            sys.stderr.write("[trace] Abweichendes OTEL_EXPORTER_OTLP_TRACES_ENDPOINT "
                             "ueberschrieben; Ziel folgt OTEL_EXPORTER_OTLP_ENDPOINT.\n")
        os.environ["LANGSMITH_TRACING"] = "true"
        return True
    except Exception:                                         # noqa: BLE001
        os.environ["LANGSMITH_TRACING"] = "false"
        # Weder Adresse noch Exception ausgeben: beide koennen Secrets tragen.
        sys.stderr.write("[trace] Sammler-Ziel nicht nutzbar; Lauf OHNE Mitschrift.\n")
        return False


def _traceparent():
    """Der W3C-Faden der GERADE offenen Spur, oder None.

    Liest die aktive OpenTelemetry-Spur ueber die Standard-Verpackung des
    OTel-SDK (`TraceContextTextMapPropagator`) statt die Zeichenkette selbst zu
    bauen — dasselbe Prinzip wie ueberall in dieser Welle: die Fremdlösung
    formatiert, wir reichen nur weiter.

    Gibt None zurueck, wenn keine Spur offen ist (z. B. Modus `langsmith`, oder
    das SDK fehlt). Das ist kein Fehler, sondern der normale Fall ohne OTel.
    """
    try:
        from opentelemetry.propagate import inject
    except Exception:                                         # noqa: BLE001
        return None                                           # ohne SDK kein Faden
    try:
        traeger = {}
        inject(traeger)
        return traeger.get("traceparent")
    except Exception as exc:                                  # noqa: BLE001
        sys.stderr.write("[trace] Faden nicht lesbar, Lauf unveraendert: %s\n" % exc)
        return None


TRACE_FADEN_MERKMAL = "ks_tp"
"""BAUM-1 E0 (W-LANGFUSE-BAUM-1): unter welchem MERKMAL die Huelle den Faden
mitgibt (eine Quelle fuer collector + Tests). Wert: "ks_tp" · Quelle:
E0-Bericht Abschnitt 6, "Merkmal ks_tp" · Konsequenz: der gesammelte Wert
steht als `langsmith.metadata.ks_tp` an der Huellen-Spur (Standard-Weg der
Metadaten) und dort liest ihn der Sammel-Dienst (`transform/huelle`); fehlt
er (Altlauf, Fehler), bleibt der Altzustand: getrennter Baum, kein Verlust."""

TRACE_FADEN_MERKMAL_BAUM = "ks.traceparent"
"""BAUM-1 E0: derselbe Faden als RESOURCE-Attribut im Claude-Kind
(OTEL_RESOURCE_ATTRIBUTES). Wert: "ks.traceparent" · Quelle: E0-Bericht
Abschnitt 5 ("Merkmal im Kind-Env, das die Huelle-ID liefert") · Konsequenz:
der Sammel-Dienst liest ihn in `transform/baum`; Komma und `=` kann der Wert
nicht tragen (W3C-Faden: nur Hex + Bindestrich), also kein Listen-Zerlegen."""


def _faden_aus_run_id(run_id):
    """BAUM-1 E0: der Faden zur VORAB festgelegten Run-ID, oder None.

    Der uebliche Leseweg (`_traceparent` via `inject()`) oeffnet sich erst
    INNERHALB der Huelle — zu spaet fuer die Metadaten, die den Faden als
    Huellen-Merkmal `ks_tp` tragen muessen. Deshalb einmalig, mit vom
    Aufrufer gesetzter Run-ID (`langsmith_extra={"run_id": …}`), MUSS man
    den Faden ableiten koennen. Die Umrechnung ist DIESE DES ANBIETERS — wir
    bauen woertlich nichts Eigenes um (Fremdloesung formatiert, wir reichen
    nur weiter):

      * trace_id = `uuid.hex` und span_id = `uuid.bytes[:8]`
        (`langsmith/_internal/_otel_utils.py:6-31`, Paket 0.10.10, am
        installierten Stand nachgelesen; eine root-RunTree setzt
        `trace_id = id`, `langsmith/run_trees.py:378-382`).
      * Rest der Zeichenkette: das W3C-Trace-Context-Format selbst —
        `00-<32 Hex>-<16 Hex>-01` (Version 00, aufgenommene Spur).

    Gibt None zurueck, wenn das Paket die Umrechnung nicht hergibt: dann
    fehlen `ks_tp` im Merkmal und der Faden bleibt ein Leseweg nur
    innerhalb der Huelle — Altzustand, kein stiller Abbruch."""
    try:
        from langsmith._internal._otel_utils import (
            get_otel_trace_id_from_uuid,
            get_otel_span_id_from_uuid,
        )
        trace_hex = "%032x" % get_otel_trace_id_from_uuid(run_id)
        span_hex = "%016x" % get_otel_span_id_from_uuid(run_id)
    except Exception as exc:                                  # noqa: BLE001
        sys.stderr.write(
            "[trace] Faden aus Run-ID nicht ablesbar, Lauf unveraendert: %s\n" % exc)
        return None
    return "00-%s-%s-01" % (trace_hex, span_hex)


def _trace_ergebnis(rc):
    """Exit-Code plus die Lauf-Werte aus dem Uebergabe-Slot: die vier festen aus
    `TRACE_ERGEBNIS_FELDER` und, nur wenn der Lauf sie gesetzt hat, die
    optionalen aus `TRACE_ERGEBNIS_OPTIONAL` (W6: `verbrauch_quelle`,
    `verbrauch_cache`).

    BEWUSSTE ALLOWLIST, kein `dict(_LETZTER_LAUF)`: was in die `outputs` des
    Haupt-Eintrags wandert, steht in `TRACE_ERGEBNIS_FELDER` bzw.
    `TRACE_ERGEBNIS_OPTIONAL` und nirgendwo sonst — fremde Slot-Inhalte bleiben draussen, egal wer sie ablegt.
    (Bis W-LANGSTACK-E1B-2 hielt die Liste zusaetzlich die S1b-Ereignisliste
    `ereignisse` draussen; die Auswertung ist abgebaut, der Riegel bleibt.)
    """
    ergebnis = {"exit_code": rc}
    for feld in TRACE_ERGEBNIS_FELDER + TRACE_ERGEBNIS_OPTIONAL:
        if feld in _LETZTER_LAUF:
            ergebnis[feld] = _LETZTER_LAUF[feld]
    return ergebnis


VERBRAUCH_NAME = "cli_adapter.verbrauch"
"""W6 (#1508): Name des Kind-Laufs `run_type="llm"` unter der Huelle."""

SITZUNGS_NAME = "cli_adapter.sitzung"
"""W-MW-1a (#5533): Nachgetragene Sitzungs-Generation, keine Adapter-Nutzung."""

_HUELLE_FADEN = {}
"""W6: der Faden (`ks_tp`) der laufenden Huelle, den `_mit_trace` ablegt; leer
= kein Faden bekannt (dann bleibt die Generation ein normales Kind)."""


def _faden_als_otel_kontext(stapel, faden):
    """Macht den Faden `00-<trace>-<span>-01` zum aktuellen OTel-Span (im
    `stapel`). True bei Erfolg; sonst laute Zeile und False (Systemgrenze:
    Generation bleibt normales Kind, kein Verlust der Zahlen)."""
    try:
        from opentelemetry import trace as _ot
        teile = faden.split("-")
        ctx = _ot.SpanContext(trace_id=int(teile[1], 16), span_id=int(teile[2], 16),
                              is_remote=True, trace_flags=_ot.TraceFlags(1))
        stapel.enter_context(_ot.use_span(_ot.NonRecordingSpan(ctx), end_on_exit=False))
        return True
    except Exception as exc:                                  # noqa: BLE001
        sys.stderr.write("[trace] Faden nicht als OTel-Kontext nutzbar: %s\n" % exc)
        return False


def _otel_pakete_nutzbar():
    """Ohne OTel faellt langsmith auch im Modus otel auf Hersteller-Versand.

    Gemessen an 0.10.10 und 0.18.2, Ziel-Probe 2026-12-24 (#3639).
    Vor JEDEM langsmith-Einstieg pruefen, auch bei separater Verbrauchs-Spur.
    """
    try:
        __import__("opentelemetry.sdk.trace")
        __import__("opentelemetry.exporter.otlp.proto.http.trace_exporter")
    except Exception as exc:
        sys.stderr.write(
            "[trace] OpenTelemetry-Pakete nicht nutzbar; Lauf laeuft "
            "OHNE Mitschrift, kein langsmith-Import: %s\n" % exc)
        return False
    return True


_TRACE_VERSAND_GESPERRT = ContextVar("trace_versand_gesperrt", default=False)


def _trace_versand_nutzbar():
    """Gemeinsamer Riegel VOR beiden langsmith-Imports.

    Eine abgewiesene Huelle sperrt auch ihren Verbrauchsweg; ihre Warnung
    genuegt fuer diesen Lauf. Separate Einstiege pruefen und melden selbst.
    """
    return (not _TRACE_VERSAND_GESPERRT.get() and _trace_an()
            and _otel_pakete_nutzbar() and _trace_modus_setzen())


def _sitzungs_spur(name, run_type, startzeit, metadata, *, inputs=None, run_id=None):
    """RunTree mit historischer Startzeit VOR post(), nur fuer Sitzungen.

    trace()/traceable() 0.18.2 nehmen keine Startzeit an. Nachtraegliches
    Setzen reicht nicht: OTel kann post bereits vor patch exportieren.
    RunTree-API: docs.langchain.com/langsmith/annotate-code#use-the-runtree-api.
    """
    from contextlib import contextmanager
    from langsmith import get_tracing_context, tracing_context
    from langsmith.run_trees import RunTree

    @contextmanager
    def spur():
        kw = {}
        if inputs is not None:
            kw["inputs"] = inputs
        if run_id is not None:
            kw["id"] = run_id
        lauf = RunTree(name=name, run_type=run_type, start_time=startzeit,
                       extra={"metadata": metadata},
                       client=get_tracing_context().get("client"), **kw)
        lauf.post()
        try:
            with tracing_context(parent=lauf, client=lauf.client):
                yield lauf
        finally:
            lauf.end(end_time=startzeit)
            lauf.patch()
    return spur()


def _verbrauch_in_spur(kurzname, modell, zahlen, *, startzeit=None):
    """Gemeinsamer Baustein W6: je Aufruf EINE Generation (`run_type="llm"`) unter der
    laufenden Huelle — mit Modellname und Token-Zahlen, die das Kind-Programm
    selbst gemeldet hat.

    `zahlen`: `None`/`{}` oder ein dict mit `input_tokens`, `output_tokens` (Pflicht,
    echte ints >= 0) sowie optional `total_tokens`, `cache_read`, `cache_creation`. `cache_fehlt=True`
    heisst: der Anbieter meldete Cache-Zahlen nicht durchgehend; dann tragen
    `input_tokens` nur die gemeldete Eingabe (Cache unbekannt), die Generation
    keine Cache-Details, die Huelle `verbrauch_cache="fehlt"`.
    KEINE Schaetzung, KEIN Ersatzwert: fehlen Pflichtzahlen oder sind beide 0,
    entsteht keine Generation und die Huelle traegt `verbrauch_quelle="fehlt"`.
    Meldet der Aufrufer `{"unvollstaendig": True}` (Anbieter lieferte Usage, aber
    eine Pflichtzahl fehlte), entsteht ebenfalls keine Generation; die Huelle
    traegt `"unvollstaendig"`. Scheitert der Export trotz echter Zahlen, traegt
    sie `"export_fehler"` (stderr laut, Lauf bricht nicht).

    W-MW-1a: `kurzname="sitzung"` traegt zusaetzlich `sitzungs_usage` als
    exakten Nutzungsarten-JSON-Text zum Collector. Nur hier ist input_tokens
    OHNE Cache; getrenntes 5m-/1h-Schreiben steht in diesen Nutzungsarten.

    Eingabe-Semantik der bisherigen CLI-Laeufe: `input_tokens` ist die Eingabe GESAMT inkl. Cache-Anteil
    (Langfuse/OpenAI-Semantik, wie der Sammel-Dienst bei Claude), ausser bei
    `cache_fehlt` (dann nur gemeldete Eingabe, Cache unbekannt); der Exporter
    verwirft `total_tokens` und bildet `input + output`, `cache_read`/
    `cache_creation` sind nie Summanden. Fuer pi und opencode gehen sie
    zusaetzlich als numerische Metadaten `ks_cache_read`/`ks_cache_creation`
    an den Collector; `transform/pi_cache` / `transform/opencode_cache`
    machen daraus eigene Langfuse-Nutzungsarten. Der Claude-Aufschlag in
    `transform/cache_input` gilt weder fuer pi noch fuer opencode.

    Feldnamen laut installiertem langsmith-Exporter (0.10.10,
    `_internal/otel/_otel_exporter.py`): Modell aus `metadata.ls_model_name` ->
    `gen_ai.request.model` (:516-518, :568-570); `outputs["usage_metadata"]`
    `input_tokens`/`output_tokens` -> `gen_ai.usage.input_tokens`/`output_tokens`
    (:757-760, :898-912), `total_tokens` bildet der Exporter selbst als Summe
    (:761-763); `input_token_details` wird als Text mitgegeben (:804-811).

    Nur bei Spur an (`_trace_an()`, wie die Huelle). Fail-open: ein Fehler hier
    ist nie ein Lauf-Fehler. Gibt die gesetzte Quelle zurueck (oder `None`, wenn
    die Spur aus ist).
    """
    if not _trace_an() or (kurzname == "sitzung" and _TRACE_VERSAND_GESPERRT.get()):
        return None

    def _ok(v):
        return type(v) is int and v >= 0

    zahlen = zahlen or {}
    if zahlen.get("unvollstaendig"):
        _LETZTER_LAUF["verbrauch_quelle"] = "unvollstaendig"
        return "unvollstaendig"
    if not (_ok(zahlen.get("input_tokens")) and _ok(zahlen.get("output_tokens"))):
        _LETZTER_LAUF["verbrauch_quelle"] = "fehlt"
        return "fehlt"
    token_summe = (sum(zahlen["sitzungs_usage"].values()) if kurzname == "sitzung"
                   else zahlen["input_tokens"] + zahlen["output_tokens"])
    if token_summe == 0:
        _LETZTER_LAUF["verbrauch_quelle"] = "fehlt"
        return "fehlt"
    usage = {"input_tokens": zahlen["input_tokens"],
             "output_tokens": zahlen["output_tokens"],
             "total_tokens": zahlen["input_tokens"] + zahlen["output_tokens"]}
    if _ok(zahlen.get("total_tokens")):
        usage["total_tokens"] = zahlen["total_tokens"]
    details = {}
    if zahlen.get("cache_fehlt"):
        _LETZTER_LAUF["verbrauch_cache"] = "fehlt"
    else:
        details = {k: zahlen[k] for k in ("cache_read", "cache_creation")
                   if _ok(zahlen.get(k))}
    if details:
        usage["input_token_details"] = details
    if not _trace_versand_nutzbar():
        _LETZTER_LAUF["verbrauch_quelle"] = "export_fehler"
        return "export_fehler"
    try:
        from langsmith import trace as _ls_trace
        import contextlib
        with contextlib.ExitStack() as _stapel:
            _kw = {}
            # Im OTel-Weg exportiert der Anbieter die Huelle mit ZUFAELLIGEN
            # Kennungen; der Sammel-Dienst schreibt NUR die Huelle auf den
            # Faden (`transform/huelle`, otel_collector.yaml:249-250) um. Ein
            # normales Kind erbte die Vor-Umschreibungs-Kennung und wuerde zur
            # Waise. Darum: Wurzel-Lauf (`parent="ignore"`) mit dem Faden der
            # Huelle als OTel-Eltern-Kontext — der Exporter nimmt bei Wurzeln
            # den aktuellen OTel-Kontext (`_otel_exporter.py:366-376`), Kind
            # und umgeschriebene Huelle teilen so die trace_id; die Generation
            # hat eine EIGENE span_id, ihre `parent_span_id` ist die span_id der
            # umgeschriebenen Huelle.
            if _HUELLE_FADEN.get("tp") and _faden_als_otel_kontext(
                    _stapel, _HUELLE_FADEN["tp"]):
                _kw["parent"] = "ignore"
            elif kurzname == "sitzung":
                # Ein Nachtrag ohne gebundenen Huellen-Faden waere eine Waise.
                _LETZTER_LAUF["verbrauch_quelle"] = "export_fehler"
                sys.stderr.write("[trace] Sitzungs-Generation ohne Huellen-Kontext nicht erzeugt.\n")
                return "export_fehler"
            metadata = {"ls_model_name": modell, "ks_verbrauch_cli": kurzname}
            if kurzname == "sitzung":
                # W-MW-1a: JSON-Text hat in Langfuse Vorrang vor gen_ai.usage.
                # input ist hier OHNE Cache; 5m und 1h bleiben eigene Preisarten.
                metadata["ks_sitzungs_usage"] = json.dumps(zahlen["sitzungs_usage"])
                if "sitzungs_kosten" in zahlen:
                    metadata["ks_sitzungs_kosten"] = json.dumps(zahlen["sitzungs_kosten"])
            if kurzname in ("pi", "opencode"):
                # E2/D: Exporter 0.10.10 schreibt input_token_details nur als
                # Text. Freie numerische Metadaten bleiben numerisch; der
                # Collector mappt sie nach gen_ai.usage.cache_*_input_tokens.
                metadata.update({"ks_" + k: v for k, v in details.items()})
            kontext = (_sitzungs_spur(SITZUNGS_NAME, "llm", startzeit, metadata)
                       if kurzname == "sitzung" else _ls_trace(
                           name=VERBRAUCH_NAME, run_type="llm", metadata=metadata, **_kw))
            with kontext as lauf:
                ende = {"end_time": startzeit} if kurzname == "sitzung" else {}
                lauf.end(outputs={"usage_metadata": usage}, **ende)
    except Exception as exc:
        sys.stderr.write("[trace] Verbrauchs-Generation nicht erzeugt: %s\n" % exc)
        _LETZTER_LAUF["verbrauch_quelle"] = "export_fehler"
        return "export_fehler"
    _LETZTER_LAUF["verbrauch_quelle"] = kurzname
    return kurzname


COLLECTOR_PRUEF_TIMEOUT = 0.3
"""E1B-2: Wie lange der Erreichbarkeits-Griff vor dem Lauf hoechstens wartet.
Wert: 0,3 s · Quelle: Aufgaben-Vorgabe W-LANGSTACK-E1B-2 ("kurzer Zeitablauf") ·
Konsequenz: der Lauf wird nie spuerbar verzoegert (localhost: lauschen oder
verweigern antwortet sofort); ein Dienst, der laenger braucht, gilt als nicht
erreichbar — und die Warnzeile sagt das dann zu Recht."""

COLLECTOR_ENSURE_BUDGET_S = 5.0
"""E1B-3: Obergrenze fuer den GANZEN Vorgang (Pruefen + EIN Start + Warten
aufs Horchen), bevor der Lauf unveraendert weitergeht.
Wert: 5,0 s · Quelle: Aufgaben-Vorgabe W-LANGSTACK-E1B-3 („wenige Sekunden");
die Wartezeit nach dem Start ist in otel_collector.py mit 3,0 s bemessen
(ENSURE_WARTE_S, dort begruendet), dazu kommen der 0,3-s-Erreichbarkeits-Griff
und der lokale Start-Aufruf selbst · Konsequenz: der NORMALFALL (Dienst da)
kostet nur den kurzen Griff; nur ein fehlender Dienst verzoegert den Lauf um
bis zu ~5 s. Laeuft das Budget ab, gilt Fehlschlag: die laute Zeile geht raus
und der Lauf laeuft OHNE Mitschrift weiter (fail-open). Kein Waechter — es
gibt genau diesen einen Anlauf je Lauf."""

COLLECTOR_ENSURE_START_RESERVE_S = 1.0
"""Reserve innerhalb des Budgets fuer den Start-Aufruf selbst (Popen auf
localhost, liegt weit unter einer Sekunde) — der Rest des Budgets ist die
Wartezeit aufs Horchen. Wert: 1,0 s · Quelle: Sicherheits-Puffer, keine
Messung noetig (lokaler Prozess-Start) · Konsequenz: die Wartezeit betraegt
5,0 - 0,3 - 1,0 = 3,7 s und deckt ENSURE_WARTE_S (3,0 s) mit Rand ab."""


def _collector_sicherstellen():
    """E1B-3: der Lauf sorgt selbst fuer den Uebersetzer — EINMAL je Lauf.

    Loest die E1B-2-Warnung ab (Hans-Entscheid 2026-08-15: „ensure will auch
    nicht ich machen. Das sollten einfach die Sets machen."). Ablauf:

      * Antwortet der Dienst: nichts tun, keine Meldung — der Normalfall
        kostet nur den kurzen Verbindungs-Versuch.
      * Antwortet er nicht: EIN Aufruf der Ensure-Funktion. Gelingt der
        Start, geht eine knappe Zeile raus (ein Start ist eine
        Zustandsaenderung und wird gemeldet); scheitert er, die bekannte
        laute Zeile PLUS Grund des Fehlschlags.

    Drei feste Grenzen, unveraendert zu E1B-2:

      * FAIL-OPEN — der Lauf laeuft in jedem Fall weiter; die Mitschrift darf
        einen Bau nie blockieren (Haltung der ganzen Schicht).
      * KEIN WAECHTER — hoechstens EIN Anlauf je Lauf: keine Schleife, kein
        zweiter Versuch, kein Neustart nach Absturz, kein Warten in Runden
        (Hans-Entscheid 2026-08-14 gilt).
      * FEHLER BEIM PRUEFEN = STILL — geht die Pruefung selbst schief (Modul
        fehlt, Adresse unlesbar), wird weder gemeldet noch abgestuerzt.
      * ZEITGRENZE — der ganze Vorgang bleibt unter COLLECTOR_ENSURE_BUDGET_S.

    Rueckgabe: True nur bei erreichbarem Dienst (auch fremde Konfiguration),
    sonst False. Sitzungs-Verbrauch prueft zusaetzlich den aktiven Dienst-Stand.
    """
    try:
        import otel_collector
        warte_s = (COLLECTOR_ENSURE_BUDGET_S - COLLECTOR_PRUEF_TIMEOUT
                   - COLLECTOR_ENSURE_START_RESERVE_S)
        erg = otel_collector.ensure_dienst(
            pruef_timeout=COLLECTOR_PRUEF_TIMEOUT, warte_s=warte_s)
    except Exception:                                         # noqa: BLE001
        return False                                          # Pruefer kaputt: still
    if erg["zustand"] == "antwortet":
        return True                                           # Normalfall: still
    if erg["zustand"] == "gestartet":
        sys.stderr.write(
            "[trace] Uebersetzer-Dienst fehlte und wurde gestartet — die "
            "Mitschrift dieses Laufs laeuft.\n")
        return True
    if erg["zustand"] == "laeuft_fremd":
        sys.stderr.write(
            "[TELEMETRIE] Sammel-Dienst laeuft mit FREMDER Konfiguration "
            "(%s) — Spuren dieses Laufs gehen ueber diesen Dienst und nicht "
            "ueber die Konfiguration dieses Stands.\n" % erg["konfiguration"])
        return True
    sys.stderr.write(
        "[trace] Uebersetzer-Dienst antwortet nicht auf %s — die Mitschrift "
        "dieses Laufs geht verloren. Grund: %s. Start von Hand: python "
        "scripts/otel_collector.py ensure\n"
        % (os.environ.get("KS_OTEL_COLLECTOR_ENDPOINT", "").strip()
           or OTEL_COLLECTOR_ENDPOINT, erg["grund"]))
    return False


LANGFUSE_HEALTH_TIMEOUT_S = 2.0
"""E8 (W-LANGFUSE-DOPPEL-1): Zeitgrenze der Erreichbarkeits-Abfrage.
Wert: 2,0 s · Quelle: Muster `scripts/graph_telemetrie.py:28` (dort begruendet:
lokaler Dienst antwortet in Millisekunden) · Konsequenz: ein haengender
Langfuse-Dienst kostet den Lauf hoechstens diese Zeit; danach geht die eine
laute Zeile raus und der Lauf laeuft weiter (fail-open)."""

LANGFUSE_HEALTH_BASIS = "http://127.0.0.1:3100"
"""Wohin die Erreichbarkeits-Abfrage geht, wenn `LANGFUSE_BASE_URL` fehlt.
Wert: `http://127.0.0.1:3100` (Web-Port der festen lokalen Instanz, DIENST-1
Teil A) · Quelle: Bauplan "B3 - Pipeline-Werte", Zeile mit dem Web-Port
(DIENST-1), bzw. PROT 2026-10-19; `B3:343` nennt 3001 und meint die
TEST-Instanz · Konsequenz: ohne gesetzte Variable wird der bekannte lokale
Port geprueft, statt still nichts zu tun."""

_LANGFUSE_GEMELDET = False
"""E8: Merker — genau EINE laute Zeile je Prozess, nie bei jedem Aufruf."""


def _langfuse_pruefen():
    """E8: Ist Langfuse erreichbar? Wenn nicht: EINE laute Zeile, Lauf laeuft.

    Systemgrenze Fremddienst (P0 "Fallbacks nur an Systemgrenzen"): der Ausfall
    darf einen Bau nie blockieren. Geprueft wird `/api/public/health` (derselbe
    oeffentliche Endpunkt wie in `scripts/graph_telemetrie.py:59`); in der
    Meldung steht nur die Fehlerart, nie ein Schluesselwert und nie die URL.

    Kein Waechter, nur ein Melde-Merker: `_LANGFUSE_GEMELDET` wird allein im
    Fehlerfall gesetzt, damit ein spaeterer Aufruf nicht erneut laermt. Eine
    erfolgreiche Pruefung setzt ihn nicht — sie darf im selben Prozess erneut
    abfragen, bleibt dabei aber still (hoechstens EINE laute Zeile je Prozess).
    """
    global _LANGFUSE_GEMELDET
    if _LANGFUSE_GEMELDET:
        return
    basis = (os.environ.get("LANGFUSE_BASE_URL", "").strip().rstrip("/")
             or LANGFUSE_HEALTH_BASIS)
    try:
        with urllib.request.urlopen(basis + "/api/public/health",  # noqa: S310 - Langfuse-Endpunkt aus eigener Umgebung oder lokaler Vorgabe
                                    timeout=LANGFUSE_HEALTH_TIMEOUT_S) as antwort:
            if antwort.status == 200:
                return
            art = "HTTP %s" % antwort.status
    except Exception as exc:                                  # noqa: BLE001
        art = type(exc).__name__
    _LANGFUSE_GEMELDET = True
    sys.stderr.write(
        "[LANGFUSE] nicht erreichbar (%s) — der Lauf laeuft weiter, Spuren "
        "dieses Laufs kommen evtl. nicht an.\n" % art)


def _mit_trace(fn, args):
    """Legt die Trace-Huelle um `fn(args)` und gibt deren Rueckgabe zurueck.

    **`fn` laeuft in JEDEM Pfad hoechstens einmal und mindestens einmal.**
    Die Faelle (alle aus Audit-Runde 1, dort als Blocker belegt):

      * Trace-Schicht ruft den Kern gar nicht  -> Lauf wird ungehuellt nachgeholt.
      * Trace-Schicht ruft den Kern zweimal    -> zweiter Start wird verweigert,
        der Exit des ERSTEN Laufs bleibt gueltig.
      * Fehler VOR dem Kern                    -> Lauf wird ungehuellt nachgeholt.
      * Fehler NACH dem Kern                   -> Fehler melden, Exit liefern.
      * `fn` selbst wirft                      -> Ausnahme unveraendert weiter.

    **Abbruch-Signale bleiben Abbruch-Signale.** `KeyboardInterrupt` und
    `SystemExit` laufen ueberall durch — aus dem Lauf, aus der Trace-Schicht, an
    jeder Stelle gleich (Audit-Runde 1, Blocker 2). Der aeussere Riegel faengt
    zwar formal `BaseException`, reicht Signale aber sofort weiter; das ist
    noetig, damit auch ein Nicht-`Exception`-Ersatz die echte Ursache des Laufs
    nicht verdraengen kann (Audit-Runde 3, Punkt 2).

    **Zwei geprueffte Grenzen, ausdruecklich benannt statt verschwiegen:**

    * *Nebenlaeufigkeit.* `_LETZTER_LAUF` ist Modul-Zustand. Zwei gleichzeitige
      `cmd_run`-Aufrufe im selben Prozess wuerden ihn teilen. Traegt hier, weil
      ein `cli_adapter`-Prozess genau EINEN Lauf ausfuehrt (`main` → ein
      Subcommand); alle vier Aufrufer starten ihn als eigenen Prozess.
    * *Ausnahme-Kanal.* Eine Ausnahme, die bis hierher durchkaeme, sieht die
      Trace-Schicht und koennte ihren Text mitschreiben. Der einzige bekannte
      Traeger von Modelltext ist `subprocess.TimeoutExpired(output=…)` aus
      `_spawn` — und die faengt `cmd_run` selbst ab (Exit 4), sie erreicht diese
      Huelle nicht. `cmd_run` wirft selbst nirgends.
    """
    sitzung = getattr(args, "anlass", None) == "sitzung"
    if sitzung:
        args.sitzungs_huelle_ok = False

    def _ohne_huelle():
        # Jeder ungehuellte Kern sperrt auch den Adapter-Verbrauchsweg.
        # ContextVar-Token stellt bei Rueckgabe UND Ausnahme den Vorwert her.
        token = _TRACE_VERSAND_GESPERRT.set(True)
        try:
            return fn(args)
        finally:
            _TRACE_VERSAND_GESPERRT.reset(token)

    if not _trace_an():                                   # Riegel 1
        return _ohne_huelle()

    if not _trace_versand_nutzbar():                      # vor dem SDK-Import
        return _ohne_huelle()

    try:                                                  # Riegel 2
        from langsmith import traceable
    except Exception as exc:
        sys.stderr.write(
            "[trace] langsmith nicht nutzbar, Lauf unveraendert OHNE Mitschrift: %s\n" % exc)
        return _ohne_huelle()

    zustand = {}
    _TRACEPARENT.clear()                                  # nie ein Faden von vorher
    _HUELLE_FADEN.clear()

    def _kern(**_felder):
        # Die Felder stehen bewusst nur in der Signatur (die Trace-Schicht liest
        # sie dort als `inputs`); der Lauf selbst braucht sie nicht.
        if "gestartet" in zustand:                        # Einmal-Riegel
            raise RuntimeError(
                "Trace-Schicht hat den Lauf ein zweites Mal gestartet — "
                "verweigert (der erste Lauf gilt).")
        zustand["gestartet"] = True
        _LETZTER_LAUF.clear()
        # E1a-1: den Faden HIER lesen — nur innerhalb des Huellen-Aufrufs ist
        # die Spur offen. Vor `fn`, damit `_spawn` ihn beim Start des Kindes
        # schon findet. Schlaegt es fehl, bleibt der Slot leer und der Lauf
        # geht ohne Faden weiter (fail-open wie die ganze Schicht).
        faden = _traceparent()
        if faden:
            _TRACEPARENT[TRACEPARENT_VAR] = faden
        try:
            zustand["rc"] = fn(args)
        except BaseException as exc:      # nur markieren, sofort weiterwerfen
            zustand["exc"] = exc
            raise
        finally:
            try:
                from lauf_kosten import kontingent_stand
                kontolabel = _felder.get("konto")
                if kontolabel and _felder.get('anlass') != 'sitzung' and _trace_an():
                    stand = kontingent_stand(kontolabel, modell=args.model)
                    if stand:
                        _LETZTER_LAUF["kontingent_ende"] = stand
            except Exception:
                sys.stderr.write("[trace] Kontingent-Messung am Ende fehlgeschlagen.\n")
        return _trace_ergebnis(zustand["rc"])

    try:                                                  # Riegel 3
        gehuellt = traceable(name=TRACE_NAME, run_type="chain")(_kern)
        felder = _trace_felder(args)
        # Dieselben ausgewaehlten Werte zusaetzlich als METADATEN. Der Exporter des
        # Anbieters macht daraus `langsmith.metadata.<name>` — die Benennung, die
        # der Empfaenger annimmt (Messung VII). Die Eingabe-Felder bleiben
        # unveraendert daneben stehen.
        metadaten = {n: felder[n] for n in TRACE_METADATA_FELDER if n in felder}
        # BAUM-1 E0 (W-LANGFUSE-BAUM-1): die Run-ID VORAB festlegen — deshalb
        # ist der Faden schon vor dem Kind-Start bekannt (`inject()` folgt der
        # Run-ID, E0 gemessen) und geht als Huellen-Merkmal `ks_tp` mit; der
        # Sammel-Dienst (`transform/huelle`) schreibt die Huellen-Kennungen
        # darauf um. Schlaegt die Ableitung fehl, fehlt nur das Merkmal —
        # Altzustand, kein stiller Abbruch.
        run_id = uuid.uuid4()
        faden = _faden_aus_run_id(run_id)
        if faden:
            metadaten[TRACE_FADEN_MERKMAL] = faden
            _HUELLE_FADEN["tp"] = faden
        if sitzung:
            with _sitzungs_spur(TRACE_NAME, "chain", args.sitzungs_startzeit,
                               metadaten, inputs=felder, run_id=run_id) as lauf:
                lauf.end(outputs=_kern(**felder), end_time=args.sitzungs_startzeit)
            # Erst NACH dem Context-Ende: post UND patch muessen gelaufen sein.
            args.sitzungs_huelle_ok = True
        else:
            gehuellt(**felder, langsmith_extra={"metadata": metadaten,
                                                "run_id": run_id})
    except BaseException as exc:
        # `BaseException` statt `Exception` (Audit-Runde 3, Punkt 2): wirft die
        # Trace-Schicht einen Ersatz, der KEIN `Exception` ist, kaeme sonst
        # dieser Ersatz beim Aufrufer an statt der echten Ursache. Die
        # Signal-Semantik bleibt trotzdem erhalten — die Verzweigung unten
        # reicht Abbruchsignale unveraendert weiter, siehe Docstring.
        if "exc" in zustand:
            pass          # die ECHTE Ausnahme des Laufs kommt unten heraus
        elif isinstance(exc, Exception):
            sys.stderr.write(
                "[trace] Trace-Schicht %s dem Lauf fehlgeschlagen: %s\n"
                % ("nach" if "gestartet" in zustand else "vor", exc))
        else:
            raise         # Strg-C / sys.exit aus der Trace-Schicht: unveraendert

    # ---- Nachbereitung: die Entscheidung haengt AN `gestartet`, nicht an `rc`.
    # Grund (Audit-Runde 2, Blocker 1, selbst reproduziert): schluckt die
    # Trace-Schicht eine Ausnahme des Laufs, fehlt `rc` — obwohl der Lauf
    # stattgefunden hat. Eine Nachhol-Entscheidung an `rc` startete ihn ein
    # ZWEITES Mal (gemessen: 2 Laeufe). `gestartet` ist das einzige Merkmal,
    # das "hat der Modell-Lauf stattgefunden" verlaesslich beantwortet.
    if "gestartet" not in zustand:
        # Der Marker wird VOR dem Nachhol-Lauf gesetzt (Audit-Runde 3, Punkt 1):
        # startet eine Trace-Schicht den Kern verzoegert (Thread/Callback), waere
        # er sonst nicht gesperrt und der Lauf liefe ein zweites Mal.
        zustand["gestartet"] = True
        sys.stderr.write(
            "[trace] Trace-Schicht hat den Lauf nicht gestartet — Lauf laeuft "
            "OHNE Mitschrift weiter.\n")
        return _ohne_huelle()                             # fail-open, erster Lauf
    if "exc" in zustand:
        raise zustand["exc"]                              # Original, nie ein Ersatz
    return zustand["rc"]


# --------------------------------------------------------------------------- #
# CLI-Registry — pro CLI: Binary-Namen, argv-Builder, stdin-Verhalten.
# OpenCode/Claude bekommen den Prompt via stdin (feed + close/EOF, siehe _spawn).
# `agy` ist die gemessene Ausnahme: es liest stdin nicht und braucht den Auftrag
# als `-p`-Wert; der argv-Bauer entscheidet kurz/direkt vs. lang/Dateiverweis.
# --------------------------------------------------------------------------- #

# --- S1-1: das Ziel-Verzeichnis an die drei CLIs ---------------------------- #
# Gemessen 2026-08-15 an den echten `--help`-Ausgaben, nichts uebernommen und
# nichts erfunden:
#   opencode : `--dir`      "directory to run in"          -> WO der Lauf steht
#   claude   : `--add-dir`  "Additional directories to allow tool"
#   agy      : `--add-dir`  "Add a directory to the workspace (repeatable)"
# Die Bedeutungen sind NICHT dieselbe: `--dir` verschiebt den Lauf, `--add-dir`
# erweitert nur den erlaubten Bereich. Deshalb traegt das Arbeitsverzeichnis
# selbst immer das `cwd` des Kind-Prozesses (stdlib, fuer alle drei gleich);
# `--add-dir` haelt zusaetzlich den STEUERBAUM erreichbar, wenn der Lauf
# woanders steht.
_ADD_DIR_CLIS = ("claude", "agy")
_OPENCODE_ADD_DIR_HINWEIS_GEMELDET = False


def _add_dir_argv(cli, control_root):
    """`--add-dir <control_root>` — oder eine laute Leerstelle.

    `opencode` hat KEIN `--add-dir` (gemessen an `opencode run --help`,
    2026-08-15: dort gibt es nur `--dir`). Steht ein opencode-Lauf in einem
    fremden Verzeichnis, findet er `.opencode/agent/` dort — und sonst nirgends.
    Diese Luecke sollte S1-3 (Verzeichnis-Verknuepfung) schliessen; der Weg ist
    verworfen (2026-11-04, #1226).
    Hier wird sie EINMAL je Prozess gemeldet statt durch einen erfundenen
    Schalter verdeckt (Modellkarten-Regel: kann nicht -> laut sagen).
    """
    if not control_root:
        return []
    if cli in _ADD_DIR_CLIS:
        return ["--add-dir", control_root]
    global _OPENCODE_ADD_DIR_HINWEIS_GEMELDET
    if not _OPENCODE_ADD_DIR_HINWEIS_GEMELDET:
        sys.stderr.write(
            "HINWEIS (S1-1): cli=%s kennt kein gemessenes `--add-dir` — der "
            "Steuerbaum %s ist fuer diesen Lauf NICHT zusaetzlich freigegeben. "
            "Rollen und Regeln muessen im Arbeitsverzeichnis liegen "
            "(Verzeichnis-Verknuepfung S1-3 verworfen 2026-11-04, #1226; "
            "Ersatz: Ticket mit Marke projekt:<name>, dann scripts/orca_ticket.py auf <nr>).\n"
            % (cli, control_root))
        _OPENCODE_ADD_DIR_HINWEIS_GEMELDET = True
    return []


def _opencode_argv(exe, model, effort=None, rolle=None, prompt_text=None,
                   timeout=None, workspace_root=None, control_root=None,
                   bau_modus=False):
    """OpenCode headless, SCHLANK fuer einen reinen Prompt-Review (keine Tools noetig).

    Muster aus backend_adapter._opencode_argv (:180-198), ohne den
    werkzeuglosen Generator-Agent.
    2.4.4: Denkstufe als provider/model#variant; cwd statt entferntem --dir.
    Quelle: MESSUNG_E3_roh/run-help.txt (#575).
    W-NEUTRAL-M6-2: rolle=None -> Default-Schild OC_MASCHINEN_ROLLE
    ("ks-maschine") im argv — kein rollenloser OC-Lauf ohne Markierung.

    `--format json` (SYS-HERKUNFT-01 E2): opencode gibt sein Protokoll dann als
    JSONL aus (ein JSON-Objekt je Zeile, top-level `type` = step_start | text |
    tool_use | step_finish | error). Der Chunk-Leser (`_spawn`, opencode-Zweig)
    typt jede Zeile ueber den E1-Herkunftsvertrag (`LaufEreignis`), statt die
    Ausgabe als unmarkierten Text am Wortlaut zu raten. Belegt an den
    Mess-Fixturen `plan/_runtime/cli_struct_20260901_opencode_*_json_*`.
    Reissleine: NUR der Modelltext (`type=text` -> `part.text`) wandert in
    `raw_output`; Werkzeug-/Struktur-/Fehler-Ereignisse gehen an den Waechter
    (adapter_puls), nie in den Verdikt-Kanal.
    Der Prompt steht NICHT im argv -> er kommt via stdin (mehrzeilig-sicher).

    KEIN --pure mehr (SYS-SEC0 / W-NEUTRAL-PURE-WAECHTER, 2026-07-31): `--pure` entfernt
    ALLE Plugins — auch die projekteigenen KS-Waechter (.opencode/plugins/ks_gate_hook/
    -> opencode_gate_adapter.py: Persona-/Hauptordner-/git-stash-/Geheimnis-Schutz). Unter
    --pure griff auf dem Adapter-Weg (jeder gegencheck.py-/build.py-Lauf) KEINE Schranke
    (Memo Messung 2; hier 2026-07-31 frisch nachgemessen: mit --pure 0 Gate-Zeilen, ohne
    --pure blockt das Gate den sperr-klassifizierten Befehl). Praemisse verifiziert: die
    PreToolUse-Haken feuern im headless `run`-Modus. Das *dauerhafte* Isolieren fremder
    Plugins (Allowlist mit Load-Zeit-Verhinderung) ist als SYS-SEC-ISO-01 GEPARKT;
    fuer Stufe 0 genuegt das Weglassen des Flags. KORRIGIERT (W-LADELAST-1,
    MEMO_SYS-LADELAST-01 §5): die fruehere Aussage „global laedt nichts Fremdes"
    war gemessen falsch — global liegen `opencode.json` UND `opencode.jsonc` mit
    `mcp` notion/fal-ai/magnific/klingai. Den MCP-Kanal sperrt seither nicht
    dieser argv, sondern `cmd_run` per Kind-Env `OPENCODE_CONFIG_CONTENT`
    (`_opencode_dienst_sperre`): fremde Dienste `enabled:false`, Projekt-Dienste
    (context7) bleiben an.

    `--print-logs --log-level debug` (W-NEU-ADAPTER-ZUSTAND-1, A5): oeffnet den
    Kanal, auf dem der Fehlergrund ueberhaupt erst sichtbar wird. Ohne die Flags
    bleibt der Limit-Fehler unsichtbar (Massstab §3b: "Fehler erscheint NUR mit
    --print-logs --log-level debug") — der Signal-Riegel haette dann nichts zu
    lesen.
    BELEGT ZULAESSIG: gemessen landet die Log-Flut vollstaendig auf stderr, stdout
    traegt nur die Modell-Antwort (`MESSUNG_logkanal.md`: 33 `level=`-Zeilen auf
    stderr / 0 auf stdout, 5261 vs. 4 Bytes; mit `--pure` nachgemessen). Der
    Verdikt-Kanal `raw_output` (= stdout) wird also NICHT vermuellt — die
    Zusicherung (B) aus tests/test_cli_adapter_envelope.py bleibt gewahrt.

    `bau_modus` (W-CLAUDE-SCHREIB-1): accept-and-ignore. Der gemeinsame
    Dispatcher reicht das Schlüsselwort einheitlich an ALLE argv-Bauer durch
    (uniforme Signatur — sonst TypeError); nur _claude_argv wertet es aus.
    OpenCode regelt seine Schreibrechte ueber die eigenen Gates/Plugins, hier
    wird kein Permission-Flag angehaengt.
    """
    if effort:
        basis, trenner, variante = model.partition("#")
        if trenner and variante != effort:
            raise ValueError("opencode: conflicting model variant and effort")
        model = basis + "#" + effort
    # 2.4.4 otherwise executes plugins in the shared background service, where
    # per-child KS_OC_SITZUNG_ART is absent: helper completions get reported as
    # router reports. Private server preserves the V1 child-environment contract.
    # Source: run-help.txt, #575 E3; no new timeout or fallback.
    argv = [exe, "run", "--standalone", "-m", model, "--print-logs",
            "--log-level", "debug", "--format", "json"]
    # 2.4.4 removed --dir. cmd_run already passes workspace_root to _spawn(cwd).
    # Do not silently drop cwd there; test_cli_adapter_workspace drives that path.
    argv += _add_dir_argv("opencode", control_root)
    if rolle is None:
        # W-NEUTRAL-M6-2: rollenloser Dispatch -> Maschinen-Schild. Der Default
        # lebt HIER im argv-Bauer, damit die Zusicherung „kein rollenloser
        # OC-Lauf verlaesst den Adapter ohne --agent" nicht vom Dispatcher
        # abhaengt; cmd_run loest den Default-Namen zusaetzlich fail-closed
        # ueber _resolve_rolle auf (dort geprueft, hier nur durchgereicht).
        rolle = OC_MASCHINEN_ROLLE
    if rolle:
        # SYS-NEUTRAL-REST A4: der Rollen-Startknopf. `--agent <name>` laedt die
        # Rollendatei .opencode/agent/<name>.md — deren KOERPER ist der Auftrag
        # (gemessen: Kennmarke aus dem Koerper woertlich zurueckgegeben, auch
        # unter --pure). Der Name ist VORHER aufgeloest worden (_resolve_rolle),
        # hier wird nur durchgereicht.
        argv += ["--agent", rolle]
    return argv


# W-KONT-BAUER-BEFEHLE-1 (SYS-KONTINGENT-ROBUST-01): feste Befehls-Liste des
# Claude-Bauers, angehaengt NUR auf dem Bau-Weg (`_claude_argv`, bau_modus=True)
# hinter `--allowedTools Write Edit`. Keine stillen Limits:
#   Wert: acht Regeln — drei Python (`python`/`python3`/`py`), fuenf lesendes
#     git (status/diff/log/show, `branch --show-current`). Vor jedem `*` steht
#     ein Leerzeichen (sonst traefe z.B. `git diff *` auch `git diff-index`).
#   Quelle: BAUPLAN_SYS-KONTINGENT-ROBUST-01_W-BAUER-BEFEHLSRECHTE.md Ebene B d,
#     Hans-Entscheid 2026-10-09 Weg A.
#   Konsequenz: jeder nicht gelistete DIREKTE Befehl wird im Lauf ohne Mensch
#     abgelehnt. Die Liste begrenzt Programme, nicht was ein erlaubter
#     Python-Aufruf selbst tut (er kann jede Datei lesen und schreiben) —
#     Schutz gegen Versehen, nicht gegen Absicht; darum ist der Bau-Weg nicht
#     geheimnis-gehaertet. Die Liste waechst nur ueber
#     eine Code-Aenderung hier nach Draft-first — kein Schalter, keine
#     durchreichbare Liste.
CLAUDE_BAU_BEFEHLS_REGELN = (
    "Bash(python *)",
    "Bash(python3 *)",
    "Bash(py *)",
    "Bash(git status *)",
    "Bash(git diff *)",
    "Bash(git log *)",
    "Bash(git show *)",
    "Bash(git branch --show-current)",
)

# SYS-FREMD-REPARATUR-01 W1: Zusatz NUR im Fremd-Werkstueck. Keine stillen Limits:
#   Wert: je Programm (npm, npm.cmd) sieben Regeln fuer ci/install/run/test und
#     drei Sperren fuer global; nur diese zwei Programme stehen auf der Liste.
#   Quelle: Messung BAUPLAN_SYS-FREMD-REPARATUR-01_W1 Abschnitt C; Regeln greifen
#     woertlich, darum beide Schreibweisen (npm install / npm.cmd install).
#   Konsequenz: publish, -g, --global, --location und jedes andere Programm werden
#     im Lauf ohne Mensch abgelehnt. Erster Eintrag von ks-projekt.json waehlt nur,
#     OB die Liste gilt. Schutz gegen Versehen, nicht gegen Absicht
#     (`Bash(python *)` kann npm selbst starten); 14 Regeln, 6 Sperren, 2 Programme
#     — `npm exec`, `npm uninstall`, `npx` fehlen bewusst (eine Abhaengigkeit
#     entfernt der Bauer ueber package.json); `npm install` laedt aus dem Netz,
#     gleiches Risiko wie `npm ci` in der Test-Station der Landung.
#   Datei-Name wie der eine Ort: `PROJEKT_DATEI` in ticket_sitzung.py (:108) —
#     zweites Literal, ein Doppel wuerde einen Kreis-Import bauen.
_FREMD_NPM_PROGRAMME = ("npm", "npm.cmd")
CLAUDE_BAU_FREMD_REGELN = tuple(
    regel % name for name in _FREMD_NPM_PROGRAMME
    for regel in ("Bash(%s ci)", "Bash(%s ci *)", "Bash(%s install)", "Bash(%s install *)",
                  "Bash(%s run *)", "Bash(%s test)", "Bash(%s test *)"))
CLAUDE_BAU_FREMD_SPERREN = tuple(
    regel % name for name in _FREMD_NPM_PROGRAMME
    for regel in ("Bash(%s * -g*)", "Bash(%s * --global*)", "Bash(%s * --location*)"))


def _claude_fremd_stellung(workspace_root):
    """(gilt, zeile) der festen Fremd-Zulassungsliste am Bau-Weg
    (SYS-FREMD-REPARATUR-01 W1, Abschnitt C).

    Die Datei (`ks-projekt.json` im Werkstueck) steuert nur OB die feste Liste
    gilt, nie deren Inhalt (benannter Schaden bei blinder Freigabe: der Bauer
    schreibt die Datei im selben Werkstueck; `{"test": ["powershell", ...]}`
    haette der naechsten Bau-Runde `Bash(powershell *)` beschenkt).

    Geht nur bei `bau_modus` und gesetztem `workspace_root`; sonst bleibt argv
    byte-gleich (die Tests „genau acht" bleiben ohne Änderung gruen).
    Rueckgabe: (True, None) · (False, None) ohne Teilnahme (kein
    Fremd-Werkstueck) · (False, stderr-Zeile) laut bei unbrauchbarer Datei oder
    anderem Programm-Eintrag — der Lauf laeuft weiter, `[BAU-FREIGABE]`
    auf stderr; die Test-Station meldet den eigentlichen Testlauf.
    """
    if not workspace_root:
        return False, None
    pfad = os.path.join(str(workspace_root), "ks-projekt.json")
    try:
        with open(pfad, encoding="utf-8") as fh:
            daten = json.load(fh)
    except FileNotFoundError:
        return False, None        # kein Fremd-Werkstueck — argv byte-gleich zum Bestand
    except (OSError, ValueError) as exc:
        return False, ("[BAU-FREIGABE] %s nicht lesbar (%s: %s) — keine "
                       "Fremd-Befehlsregeln; die Test-Station meldet die "
                       "Datei.\n" % (pfad, type(exc).__name__, exc))
    test = daten.get("test") if isinstance(daten, dict) else None
    erster = (test[0] if isinstance(test, list) and test
              and isinstance(test[0], str) else None)
    if erster in _FREMD_NPM_PROGRAMME:
        return True, None
    return False, ("[BAU-FREIGABE] erster Eintrag von %s ist %r, nicht auf der "
                   "Zulassungsliste (npm, npm.cmd) — keine Fremd-Befehlsregeln "
                   "im Lauf; die Test-Station meldet den Testlauf.\n"
                   % (pfad, erster))


def _claude_argv(exe, model, effort=None, rolle=None, prompt_text=None,
                 timeout=None, workspace_root=None, control_root=None,
                 bau_modus=False, werkzeuge=None, freigaben=None,
                 profil=None, setting_sources=None, code_review=False,
                 bild=False, lese_ordner=None):
    """Claude Code headless: -p/--print = nicht-interaktiv, Antwort ausgeben + Exit.

    `claude --help`: "use -p/--print for non-interactive output". Modell via --model
    (Alias oder voller Name). Der Prompt steht NICHT im argv -> er kommt via stdin
    (mehrzeilig-sicher, analog opencode). Effort: die Claude-CLI kennt sehr wohl
    `--effort <level>` (--help geprueft) -> wird durchgereicht wenn gesetzt (analog
    opencode model#variant). Kein stiller Effort-Drop mehr (P0: keine stillen Limits).

    ⚠ KEIN Diagnose-Flag (W-NEU-ADAPTER-ZUSTAND-1, A5 — laut vermerkt, nicht still
    gelassen): fuer `opencode` ist gemessen, welcher Schalter den Fehler-Kanal
    oeffnet (`--print-logs --log-level debug`, MESSUNG_logkanal.md). Fuer `claude`
    liegt KEIN aequivalenter Beleg vor, und es wird keiner erfunden.
    Konsequenz: bei `claude`-Laeufen hat der SIGNAL-Riegel weniger zu lesen — er
    sieht nur, was das CLI von sich aus auf stdout/stderr schreibt. Wiederholungs-
    und Stille-Riegel tragen dort allein. Sobald ein Kanal fuer `claude` GEMESSEN
    ist, gehoert das Flag hierher.

    ⚠ KEIN Rollen-Schalter (SYS-NEUTRAL-REST A4, laut vermerkt statt erfunden):
    fuer `opencode` ist `--agent <name>` gemessen. Fuer `claude` headless liegt
    KEIN aequivalenter, gemessener Schalter vor, der eine Rollendatei aus dem
    Projekt laedt — Claudes Rollen kommen aus `.claude/agents/` im Repo und
    werden nur ueber den eingebauten Subagent-Weg gezogen. Seit W1c (#1502)
    setzt cmd_run die Rolle bei claude als reines Mitschrift-Feld und gibt sie
    nicht weiter (wie bei agy); der ValueError hier bleibt zweiter Riegel,
    statt still zu schlucken (Modellkarten-Regel: kann nicht -> laut melden).

    `bau_modus` (W-CLAUDE-SCHREIB-1 / SYS-CLAUDE-SCHREIB-01): NUR hier
    verhaltenswirksam. Bei `bau_modus=True` wird dem headless Lauf die
    Schreib-Erlaubnis angehaengt (`--permission-mode acceptEdits` +
    `--allowedTools Write Edit` plus die benannte Befehls-Liste
    `CLAUDE_BAU_BEFEHLS_REGELN` hinter demselben `--allowedTools`,
    W-KONT-BAUER-BEFEHLE-1) — das ist der Bau-Weg, auf dem das Modell
    selbst Dateien ins Zielverzeichnis schreibt und gelistete Befehle (Tests,
    statische Pruefung, lesendes git) ohne Rueckfrage ausfuehrt. Der Schalter
    (`--erlaube-datei-schreiben`) wird ausschliesslich von `build.py`
    `run_adapter` gesetzt; jeder Pruef-Pfad laeuft mit dem Default `False`
    und bleibt schreiblos (fail-closed, kein stilles Limit).

    `werkzeuge` / `freigaben` (W-NUTZ-VERGLEICH-1, optional): Werkzeug-Satz
    des Laufs. `werkzeuge` (Liste eingebauter Werkzeug-Namen) -> `--tools
    <a,b,c>` = NUR diese eingebauten Werkzeuge sind vorhanden; `freigaben`
    (Liste von Rechte-Regeln wie `Bash(python x.py search *)`) ->
    `--allowedTools <r1> <r2> ...` = diese Aufrufe laufen ohne Rueckfrage.
    Gemessen 2026-09-26 (claude 2.1.282, Probe 6 in
    plan/_runtime/W-NUTZ-VERGLEICH-1_probe/): im nicht vertrauten Arbeits-
    ordner wirken Projekt-`allow`-Regeln nicht, diese CLI-Schalter schon.
    Beide None (Vorgabe) -> argv gleich dem Grund-argv (seit W-LADELAST-3
    inklusive des Dienst-Liste-Paars, siehe unten). Zusammen mit
    `bau_modus` (das selbst `--allowedTools Write Edit` + Befehls-Liste
    setzt) wird abgelehnt
    statt still zusammengefuehrt.

    Dienst-Liste (W-LADELAST-3, BAUPLAN_SYS-LADELAST-01 Fassung 2026-10-04):
    Jeder Claude-Lauf ueber den Adapter bekommt `--strict-mcp-config
    --mcp-config <_REPO_ROOT>/.mcp.json` — er sieht NUR die Dienste der
    Projekt-Datei des Steuerbaums (context7), nie die Konto-Dienste. Der
    Pfad wird bei JEDEM Aufruf zur Laufzeit aus `_REPO_ROOT` gebildet (keine
    Import-Konstante, kein Parameter-Vorgabewert) — dieselbe Quelle wie die
    cmd_run-Wache. Diese Funktion prueft die Datei NICHT selbst; fehlt sie,
    bricht cmd_run lauter VOR dem Start ab (fail-closed, Exit EX_RUN_ERROR,
    `meta.abbruch_grund` beginnt mit `mcp_liste:`).
    """
    if (werkzeuge is not None or freigaben is not None) and bau_modus:
        raise ValueError(
            "--claude-werkzeuge/--claude-freigabe und --erlaube-datei-schreiben "
            "schliessen sich aus (Bau-Weg setzt eigene --allowedTools) — "
            "nichts gesendet.")
    if werkzeuge is not None and not all(
            isinstance(w, str) and w.strip() and "," not in w for w in werkzeuge):
        raise ValueError("--claude-werkzeuge: leerer oder kommahaltiger "
                         "Werkzeug-Name in %r" % (werkzeuge,))
    if freigaben is not None and not all(
            isinstance(f, str) and f.strip() for f in freigaben):
        raise ValueError("--claude-freigabe: leere Regel in %r" % (freigaben,))
    if rolle is not None:
        raise ValueError(
            "cli=claude kennt keinen gemessenen Rollen-Schalter — "
            "--rolle ist nur fuer cli=opencode zulaessig (SYS-NEUTRAL-REST A4)")
    # SYS-HERKUNFT-01 E3 (Teil 1): `--output-format stream-json` -> claude gibt sein
    # Protokoll als JSONL (ein Objekt je Zeile: system | assistant | result). Der
    # Chunk-Leser (`_spawn`, claude-Zweig, gated `cli=="claude"`) typt jede Zeile
    # ueber den E1-Herkunftsvertrag (`LaufEreignis`) statt sie zu erraten — dieselbe
    # Fail-closed-/Herzschlag-Mechanik wie fuer opencode (E2), kein zweiter
    # Parallelweg. `--verbose` ist bei `--print`+`--output-format stream-json`
    # PFLICHT: claude 2.1.193 lehnt die Kombination sonst hart ab
    # ("When using --print, --output-format=stream-json requires --verbose") und
    # der Lauf endet mit returncode 1 / leerer Antwort. `--verbose` aendert bei
    # stream-json nur, DASS der volle Stream (system/assistant/result) ausgegeben
    # wird — die Objekt-Form bleibt, der Parser (`_claude_ereignis_aus_zeile`) ist
    # unberuehrt. Die 09-01-Fixture
    # `plan/_runtime/cli_struct_20260901_claude_*_stream_stdout.jsonl` war ein
    # ausgeloggter Leerlauf (is_error/auth_failed) und belegt den Flag-Riegel nicht.
    # W-LADELAST-3: das Paar steht DIREKT hinter --verbose (gemessene Form,
    # Messreihe §23 Variante b); alles Weitere (bau_modus/effort/--tools/
    # --allowedTools/--add-dir) folgt danach — jeder folgende Schalter beendet
    # die mehrwertige --mcp-config-Liste, der Prompt kommt via stdin. Der Pfad
    # wird zur Laufzeit aus _REPO_ROOT gebildet (Bau-Auflage) — ob die Datei
    # existiert, prueft NICHT diese Funktion, sondern die cmd_run-Wache.
    argv = [exe, "-p", "--model", model,
            "--output-format", "stream-json", "--verbose",
            "--strict-mcp-config", "--mcp-config",
             str(_REPO_ROOT / ".mcp.json")]
    # #3236 E9.1: explizite Quellenwahl; CLI-Hilfe 2026-12-19.
    # user schliesst Projekt-/Local-Einstellungen aus, nicht Benutzer-Hooks.
    if setting_sources is not None:
        if not isinstance(setting_sources, str) or not all(
                q in ("user", "project", "local") for q in setting_sources.split(",")):
            raise ValueError("--setting-sources: erwartet user, project oder local (kommagetrennt)")
        argv += ["--setting-sources", setting_sources]
    if code_review:
        # #3236 E9.0 Runde 2: zusammengesetzte lesende Bash-Aufrufe.
        # Kein --fix/--comment; gleicher Rechte-Satz wie im gemessenen Lauf.
        if bau_modus or profil is not None or werkzeuge is not None or freigaben is not None:
            raise ValueError("code-review: widersprechender Werkzeug-Satz")
        argv += ["--forward-subagent-text", "--permission-mode", "dontAsk",
                 "--allowedTools", "Bash", "Read", "Grep", "Glob", "Agent", "Skill",
                 "--disallowedTools", "Edit", "Write", "NotebookEdit", "Bash(gh:*)",
                 "Bash(git push:*)", "Bash(git commit:*)", "Bash(git checkout:*)",
                 "Bash(git reset:*)", "Bash(rm:*)",
                 # Quelle https://code.claude.com/docs/en/permissions:
                 # Textmuster ohne Sicherheitsgrenze.
                 "Bash(taskkill*/IM *)", "Bash(taskkill*/im *)",
                 "Bash(taskkill*/FI *)", "Bash(taskkill*/fi *)",
                 "Bash(taskkill*-IM *)", "Bash(taskkill*-im *)",
                 "Bash(taskkill*-FI *)", "Bash(taskkill*-fi *)",
                 "Bash(pkill *)", "Bash(killall *)", "Bash(Stop-Process -Name *)"]
    if profil is not None:
        if bau_modus or werkzeuge is not None or freigaben is not None:
            raise ValueError("werkzeuge_ablehnung: claude: widersprechender Werkzeug-Satz")
        eintrag = PROFILE[profil]["claude"]
        argv[argv.index("--mcp-config") + 1] = str((_REPO_ROOT / eintrag["mcp_config"]).resolve())
        argv += eintrag["argv"]
        # #2395: Freigabe- und Sperrliste des Profils (leer = Pfad wie #2171).
        if eintrag.get("erlaubt"):
            argv += ["--allowedTools", *eintrag["erlaubt"]]
        if eintrag.get("sperren"):
            argv += ["--disallowedTools", *eintrag["sperren"]]
    if bild:
        # #5795: die Sitzungs-Mitschrift des Programms legte die Bilddaten sonst
        # auf die Platte (`claude --help`: Schalter wirkt nur mit --print).
        argv.append("--no-session-persistence")
    if bau_modus:
        # W-CLAUDE-SCHREIB-1: Schreib-Erlaubnis NUR auf dem Bau-Weg.
        # W-KONT-BAUER-BEFEHLE-1: dahinter, im SELBEN --allowedTools, die
        # benannte Befehls-Liste (Wert/Quelle/Konsequenz an der Konstante).
        argv += ["--permission-mode", "acceptEdits",
                 "--allowedTools", "Write", "Edit"]
        argv += list(CLAUDE_BAU_BEFEHLS_REGELN)
        # SYS-FREMD-REPARATUR-01 W1 (Abschnitt C): im Fremd-Werkstueck (Datei
        # mit Erst-Eintrag npm/npm.cmd) haengen die 14 npm-Regeln an demselben
        # --allowedTools und die 6 Sperren an --disallowedTools direkt danach;
        # ein folgender Schalter beendet jede Liste, der Prompt kommt per
        # stdin. Oder laut ohne Regeln: `[BAU-FREIGABE]`-Zeile auf stderr.
        gilt, zeile = _claude_fremd_stellung(workspace_root)
        if zeile:
            sys.stderr.write(zeile)
        if gilt:
            argv += list(CLAUDE_BAU_FREMD_REGELN)
            argv += ["--disallowedTools"] + list(CLAUDE_BAU_FREMD_SPERREN)
    if effort:
        argv += ["--effort", effort]
    if werkzeuge is not None:
        argv += ["--tools", ",".join(w.strip() for w in werkzeuge)]
    if freigaben:
        argv += ["--allowedTools"] + [f.strip() for f in freigaben]
    if lese_ordner is not None:
        pfad = str(lese_ordner).replace("\\", "/")
        if len(pfad) > 1 and pfad[1] == ":":
            pfad = pfad[0].lower() + pfad[2:]
        if "--allowedTools" not in argv:
            argv += ["--allowedTools"]
        i = next((i for i in range(argv.index("--allowedTools") + 1, len(argv))
                  if argv[i].startswith("--")), len(argv))
        argv.insert(i, "Read(//" + pfad.strip("/") + "/**)")
    argv += _add_dir_argv("claude", control_root)
    return argv


def _agy_haken_module():
    """Waechter und Pruef-Kerne unter scripts/hooks: ihre Listen sind die einzige Quelle."""
    ordner = str(Path(__file__).resolve().parent / "hooks")
    if ordner not in sys.path:
        sys.path.append(ordner)
    import agy_gate_adapter
    from checks import git_stash, mainfolder, secret
    return agy_gate_adapter, git_stash, mainfolder, secret


def _agy_lese_regex():
    """Positivliste des Pruefer-Modus als eine Go-RE2-Regex (kein Lookahead/Lookbehind)."""
    gate = _agy_haken_module()[0]
    alt = lambda werte: "|".join(map(re.escape, werte))
    zeichen = r"[A-Za-z0-9_./\\-]"
    wort = r"[A-Za-z0-9_.]" + zeichen + "*"
    git = alt(gate.GIT_SCHALTER) + "|-[0-9]+"
    rg = "(?:%s)" % alt(gate.RG_SCHALTER)
    findstr = "(?i:%s)" % alt(gate.FINDSTR_SCHALTER)
    # rg/findstr: Suchmuster (erstes freies Wort), danach mindestens eine Datei. Das
    # Muster darf bei rg mit / oder \ beginnen; bei findstr ist / ein Schalter.
    formen = (
        "(?i:git) +(?:%s)(?: +(?:%s|%s))*" % (alt(gate.GIT_UNTERBEFEHLE), git, wort),
        r"(?i:rg)(?: +%s)* +[A-Za-z0-9_./\\]%s*(?: +%s)* +%s(?: +(?:%s|%s))*"
        % (rg, zeichen, rg, wort, rg, wort),
        r"(?i:findstr)(?: +%s)* +[A-Za-z0-9_.\\]%s*(?: +%s)* +%s(?: +(?:%s|%s))*"
        % (findstr, zeichen, findstr, wort, findstr, wort),
        "(?i:dir)(?: +(?:(?i:%s)|%s))*" % (alt(gate.DIR_SCHALTER), wort),
        "(?i:type)(?: +%s)+" % wort)
    return "^ *(?:%s) *$" % "|".join(formen)


def _agy_sperre(muster):
    """`deny`-Regel als Voll-Treffer: agy 1.6.7 verlangt, dass die Regex die GANZE
    Befehlszeile trifft, deshalb `.*` an beiden Enden, auch ueber Zeilen (`(?s)`)."""
    return "command(regex:(?is).*(?:%s).*)" % muster


def _agy_pfad_muster(teile):
    """Pfadteile -> Regex mit beiden Trennern; Git-Bash schreibt C: auch als /c."""
    glieder = [re.escape(t) for t in teile]
    if glieder[0].endswith(":"):
        glieder[0] = "(?:%s|/%s)" % (glieder[0], glieder[0][0])
    return r"[\\/]+".join(glieder)


def _agy_inline_settings(profil):
    """Feste Regeln fuer `agy --settings` (Tickets #3126 E1b, #6530).

    Zweite Sperr-Schicht: diese Regeln wendet `agy` selbst an, auch wenn der Haken
    ausfaellt oder haengt. Orts-abhaengige Sperren haengt `_agy_ort_sperren` an.

    Profil `lese` (Pruefer, Recon, Routing): `agentMode: ""` macht `allow` zur echten
    Positivliste; Shell nur in den Formen des Waechter-Pruefer-Modus. Schreiben, URL,
    MCP, `..` als Pfadteil und Geheimnis-Namen sind gesperrt.

    Profil `bau`: `read_file(*)` + `write_file(*)` + `command(*)` - Bau auf pi-Stufe
    (Hans-Wort 2026-12-07). Schutz gegen Versehen, nicht gegen Absicht.

    Rest bei ausgefallenem Haken: Web-Suche · Lesen von Schluessel-Dateien ausserhalb des
    Arbeitsordners, die nicht in `deny_policy.json` stehen · Schluessel-Dateien, die erst im
    Lauf entstehen · Hauptordner fremder Projekte, zu denen weder Arbeitsordner noch
    Steuerbaum gehoeren · beim Pruefer `rg` auf einen Ordner mit Punkt im Namen · beim
    Pruefer `rg` auf einen Ordner nur aus Grossbuchstaben oder auf `./.` · Schluessel-Dateien
    in eingebetteten Git-Repos · beim Bauer alle Schreibbefehle ausserhalb der aufgezaehlten
    Liste, die Liste deckt den Waechter nicht vollstaendig ab, etwa `cp -t <Hauptordner>`,
    Ziele mit Leerzeichen sowie `git revert`, `git rebase` und `commit`, `add`, `merge`,
    `pull` im Hauptordner (Git-Transport gibt auch der Waechter frei) · beim Bauer
    verschleierte Shell-Befehle (Skriptdatei, zusammengesetzter Pfad) und `git reset --hard`,
    `git clean` im eigenen Ordner.

    Profil `treue` (#6477 E3): `agentMode: ""`, `allow` haengt `_agy_argv` fuer genau die
    zwei Papiere an; Shell, Schreiben, URL und MCP sind gesperrt.

    Jedes andere Profil -> ValueError.
    """
    if profil == "treue":
        return {"agentMode": "", "permissions": {
            "allow": [], "deny": ["command(*)", "write_file(*)", "read_url(*)", "mcp(*)"]}}
    if profil == "lese":
        return {"agentMode": "", "permissions": {
            "allow": ["read_file(*)", "command(regex:%s)" % _agy_lese_regex()],
            "deny": ["write_file(*)", "read_url(*)", "mcp(*)",
                     _agy_sperre(r"(?:^|[ /\\])\.\.(?:[ /\\]|$)"),
                     _agy_sperre(r"(?:^|[ /\\])(?:\.env[^ /\\]*|[^ /\\]*\.(?:key|pem)\.*)"
                                 r"(?:[ /\\]|$)"),
                     # rg auf `.`, auf `x/` oder auf einen Namen ohne Punkt mit Kleinbuchstabe
                     # oder Ziffer (Ordner-Lauf); Suchmuster und Schalter zaehlen nicht.
                     _agy_sperre(r"^ *rg(?: +-[^ ]*)* +[^ -][^ ]*(?: +[^ ]+)*? +(?:\.|"
                                 r"[^ -][^ ]*[/\\]|(?:[^ -][^ ]*[/\\])?"
                                 r"(?-i:[a-z0-9]|[^ ./\\-][^ ./\\]*[a-z0-9])[^ ./\\]*)"
                                 r"(?: .*)?$")]}}
    if profil == "bau":
        return {"permissions": {"allow": ["read_file(*)", "write_file(*)", "command(*)"],
                                "deny": []}}
    raise ValueError("cli=agy: Erlaubnis-Profil %r ist nicht gebaut (nur 'lese', 'bau', "
                     "'treue')" % profil)


def _agy_git_hauptordner(ort):
    """Ordner ueber dem gemeinsamen `.git` (Hauptordner eines Worktrees), sonst None.
    None auch, wenn das der Ort selbst oder ein Eltern-Ordner ist (normaler Klon)."""
    try:
        res = subprocess.run(
            ["git", "-C", ort, "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            check=True, env=clean_child_env(extra={"LC_ALL": "C"}), **verborgen_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        grund = getattr(exc, "stderr", None) or type(exc).__name__
        # Kein Git installiert oder kein Git-Ordner: still.
        if not isinstance(exc, FileNotFoundError) and "not a git repository" not in grund:
            sys.stderr.write("WARNUNG: agy-Hauptordner-Frage an Git gescheitert (%s).\n"
                             % grund.strip())
        return None
    haupt = Path(os.path.realpath(res.stdout.strip())).parent
    selbst = Path(os.path.realpath(ort))
    return str(haupt) if haupt.is_dir() and haupt not in (selbst, *selbst.parents) else None


def _agy_bau_sperren(orte, geheime_namen):
    """Bau-Sperren: vorhandene Hauptordner, schreibendes `git stash`, Geheimnis-Lesen."""
    _, git_stash, mainfolder, _ = _agy_haken_module()
    namen = [(n,) for n in mainfolder.MAIN_SEGMENTE] + list(mainfolder.GRUNDKOPIE_PAARE)
    haupt = set()
    for ort in orte:  # aufgeloeste und unaufgeloeste Schreibweise
        for eltern in (*Path(os.path.abspath(ort)).parents, *Path(ort).resolve().parents):
            for teile in namen:
                kandidat = eltern.joinpath(*teile)
                if kandidat.is_dir() and mainfolder.is_main_path(str(kandidat)):
                    haupt |= {str(kandidat), os.path.realpath(kandidat)}
    haupt |= set(filter(None, map(_agy_git_hauptordner, dict.fromkeys(orte))))
    # Hauptordner als Regex: absolut je Schreibweise, dazu relative Wege `../…/<Name>`.
    ziele = [_agy_pfad_muster(o.replace("\\", "/").split("/")) for o in sorted(haupt)]
    ziele.append(r"""(?:\.\.[\\/]+)+(?:[^\s"';&|<>\\/.]+[\\/]+)*(?:%s)"""
                 % "|".join(sorted({re.escape(t[-1]) for t in namen})))
    ziel = "(?:%s)" % "|".join(ziele)
    pfad = ziel + r"""(?:[\\/\s"';&|)<>]|$)"""
    teil = r"[^;&|\r\n]*"  # Luecke innerhalb EINES Befehlsteils
    anfang = r"""(?:^|[\s;&|("'{/\\])"""
    verben = r"restore|checkout|switch|reset|clean|apply"
    befehl = (r"(?:(?:rm|rmdir|rd|del|erase|mv|move|move-item|ren|rename|rename-item|xcopy|"
              r"robocopy|tee|tee-object|touch|truncate|ln|mkdir|md|new-item|ni|remove-item|ri|"
              r"set-content|sc|add-content|clear-content|out-file|dd|patch|rsync|unzip|"
              r"expand-archive|tar|curl|invoke-webrequest|iwr|wget|unlink|install)"
              r"(?:\.exe)?(?:\s|$)|sed\s+(?:-[^\s;&|]+\s+)*-[a-z]*i|"
              r"git(?:\.exe)?\s(?:%s\s)?(?:%s)(?:\s|$))" % (teil, verben))
    kopie = r"(?:cp|copy|copy-item)(?:\.exe)?\s"
    umleitung = r""">{1,2}\s*["']?"""
    schreiben = (
        anfang + befehl + teil + pfad,
        anfang + r"git(?:\.exe)?\s" + teil + pfad + r"(?:%s\s)?(?:%s|rm|mv)(?:\s|$)"
        % (teil, verben),
        # cp/copy: nur der Hauptordner als Ziel am Ende des Befehlsteils.
        anfang + kopie + r"(?:%s[\s=:])?" % teil + r"""["']?""" + ziel
        + r"""(?:[\\/][^\s"';&|<>]*)?["']?(?:\s+(?:-[^\s;&|]*|\d?>[^\s;|]*))*\s*(?:$|[;&|\r\n)])""",
        umleitung + pfad,
        # Nach cd in den Hauptordner zaehlt jeder spaetere Schreibbefehl.
        anfang + r"""(?:cd|chdir|sl|pushd|push-location|set-location)(?:\s+(?:/d|-[a-z]+))?\s+["']?""" + ziel
        + r"""(?:[\\/"'][^\s;&|]*)?[\s;&|](?:(?:.*[\s;&|("'{])?(?:%s|%s)|.*%s[^\s&>/\\"'])"""
        % (befehl, kopie, umleitung))
    # `.env.example` & Co. bleiben frei: RE2 kennt kein Lookahead, also echte Endungen.
    # Suchbefehle: das erste freie Wort (Suchmuster) zaehlt nicht als Datei.
    suche = (r"""(?:\s+(?:/[a-z]|-[^\s;&|<>]+))*\s+"""
             r"""(?:"[^"]*"|'[^']*'|[^\s"';&|<>/-][^\s"';&|<>]*|/[^\s"';&|<>]{2,})""")
    geheim = (r"""(?:^|[\s;&|("'{])(?:(?:type|cat|gc|get-content|cp|copy|copy-item|more|less|"""
              r"""head|tail)(?:\.exe)?|(?:rg|grep|findstr|sed|awk|select-string|sls)(?:\.exe)?"""
              + suche + r""")(?:\s|\s[^;&|\r\n]*[\s/\\"'=<])(?:\.env(?:\.(?:local|development|dev|"""
              r"""production|prod|staging|stage|testing|test|ci|secrets|secret|backup|bak|old|"""
              r"""orig|override|live|qa|uat|preview|docker)(?:\.local)?)?|[^\s/\\"']*\.(?:key|pem)"""
              # dazu die Namen der vorhandenen Geheimnis-Dateien (.key/.pem stehen oben).
              + "".join("|" + re.escape(n) for n in sorted(geheime_namen)
                        if not n.lower().endswith((".key", ".pem")))
              + r""")(?:$|[\s"';&|)<>])""")
    stash = (r"""\bgit(?:\.exe)?(?: +-[^ ;&|]+(?: +(?:"[^"]*"|'[^']*'|[^ ;&|"'-][^ ;&|]*))?)*"""
             r""" +stash(?:\s*(?:$|[;&|)"'<>\r\n])|\s+(?:-|\d?[<>]|(?:%s)\b))"""
             % "|".join(sorted(git_stash.STASH_WRITE_SUBCOMMANDS)))
    return (["write_file(%s)" % ordner for ordner in sorted(haupt)]
            + [_agy_sperre(m) for m in (stash, "|".join(schreiben), geheim)])


def _agy_dateinamen(ordner):
    """Alle Dateinamen im Ordner: `git ls-files` (auch ignorierte, `.env`), sonst os.walk."""
    try:
        res = subprocess.run(
            ["git", "-C", ordner, "ls-files", "-co", "-z"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=30, check=False,
            env=clean_child_env(extra=_agy_git_haertung_env()), **verborgen_kwargs())
        if res.returncode == 0:
            return res.stdout.split("\0")
    except (OSError, subprocess.SubprocessError):
        pass  # kein Git bzw. Git haengt: der Weg unten sieht mindestens dieselben Dateien
    namen = []
    fehler = lambda exc: sys.stderr.write("WARNUNG: agy-Geheimnissuche: %s nicht lesbar (%s).\n"
                                          % (exc.filename, type(exc).__name__))
    for wurzel, unterordner, dateien in os.walk(ordner, onerror=fehler):
        unterordner[:] = [u for u in unterordner if u not in (".git", "node_modules")]
        namen += [os.path.join(wurzel, d) for d in dateien]
    return namen


def _agy_geheimnis_sperren(*ordner):
    """Feste Schluessel-Orte der `deny_policy.json` (`command` immer, `read_file` nur wenn
    vorhanden) und `read_file` auf vorhandene Geheimnis-Dateien in den Ordnern. Eine
    Datei-Sperre auf einen fehlenden Pfad laesst agy jeden Shell-Befehl abbrechen.
    Gelesen werden nur Namen, nie Inhalte. Liefert (Sperren, Namen der Ordner-Funde)."""
    gate, _, _, secret = _agy_haken_module()
    policy = json.loads(secret._POLICY_PATH.read_text(encoding="utf-8"))
    feste = [p for res in policy["resources"] if res.get("category") == "secret-location"
             for p in res.get("opencode_read_deny", [])]
    # Nur die Policy-Orte deuten `*` als ein Pfadsegment; andere Aufrufer des
    # Pfad-Helfers behalten die woertliche Bedeutung aller Zeichen.
    befehle = [_agy_sperre(_agy_pfad_muster(p.removeprefix("~/").split("/"))
                           .replace(r"\*", r"[^\\/]*")) for p in feste]
    orte = [os.path.normpath(str(echtes_home()) + p[1:] if p.startswith("~/") else p)
            for p in feste]
    orte = [fund for ort in orte
            for fund in (glob.glob(glob.escape(ort.split("*", 1)[0]) + "*" + ort.split("*", 1)[1],
                                   include_hidden=True) if "*" in ort else [ort])]
    funde = []
    for wurzel in (str(o) for o in ordner if o):
        funde += [os.path.normpath(os.path.join(wurzel, name)) for name in _agy_dateinamen(wurzel)
                  if name and (secret._is_secret(name, cwd=wurzel)
                               or name.lower().endswith(gate.GEHEIM_ENDUNGEN))]
    funde = [fund for fund in funde if os.path.exists(fund)]
    sperren = befehle + ["read_file(%s)" % ort for ort in orte + funde if os.path.exists(ort)]
    return sperren, {os.path.basename(fund) for fund in funde}


def _agy_ort_sperren(profil, arbeitsordner, steuerbaum, werkstueck=None):
    geheimnis, namen = _agy_geheimnis_sperren(arbeitsordner, werkstueck)
    bau = _agy_bau_sperren((arbeitsordner, steuerbaum), namen) if profil == "bau" else []
    return bau + geheimnis


def _agy_befehl_erlaubt(argv):
    """True, wenn der `--settings`-Satz im argv eine `command`-Erlaubnis traegt."""
    if "--settings" not in argv:
        return False
    satz = json.loads(argv[argv.index("--settings") + 1])
    return any(r.startswith("command(") for r in satz["permissions"]["allow"])


def _agy_waechter_protokoll(protokoll):
    """(Ausfall-Zeilen, Ladebeleg) aus der Protokolldatei eines Laufs (Wortlaut: agy 1.6.7).
    `loaded <n> named hooks` zaehlt die Haken der Home-Datei mit: nur ein groesseres n
    belegt, dass der Projekt-Haken geladen ist."""
    ausfaelle, hoechste = [], 0
    datei = echtes_home() / ".gemini" / "config" / "hooks.json"
    try:
        heim = len(json.loads(datei.read_text(encoding="utf-8-sig")))
    except FileNotFoundError:
        heim = 0
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write("WARNUNG: %s nicht lesbar (%s) - kein Ladebeleg moeglich.\n"
                         % (datei, type(exc).__name__))
        heim = float("inf")
    try:
        with open(protokoll, encoding="utf-8", errors="replace") as fh:
            for zeile in fh:
                if 'pre-tool hook "jsonhook__' in zeile and "failed" in zeile:
                    ausfaelle.append(zeile.strip())
                treffer = re.search(r"loaded (\d+) named hooks", zeile)
                if treffer:
                    hoechste = max(hoechste, int(treffer.group(1)))
    except OSError as exc:
        sys.stderr.write("WARNUNG: agy-Protokoll %s nicht lesbar (%s).\n"
                         % (protokoll, type(exc).__name__))
    return ausfaelle, hoechste > heim


AGY_HAKEN_SKRIPT = Path(__file__).resolve().parent / "hooks" / "agy_gate_adapter.py"
AGY_HAKEN_INTERPRETER = ("python", "python3", "py")


def _agy_haken_befehl_echt(befehl, haken_ordner):
    """True nur fuer die wortgleiche Form `<interpreter> <pfad>`: fester Interpreter,
    genau ein weiteres Wort, das (relativ zum Haken-Ordner, dem Prozess-cwd des Hakens)
    auf das echte `scripts/hooks/agy_gate_adapter.py` dieses Adapters zeigt. Keine
    weiteren Argumente (`-c`, `-B`, ...): ein Argument-Name allein reicht nicht (#3126 R2)."""
    try:
        teile = [t.strip("\"") for t in shlex.split(str(befehl or ""), posix=False)]
    except ValueError:
        return False
    if len(teile) != 2 or teile[0].lower() not in AGY_HAKEN_INTERPRETER:
        return False
    ziel = Path(teile[1])
    if not ziel.is_absolute():
        ziel = Path(haken_ordner) / ziel
    try:
        return ziel.is_file() and os.path.samefile(ziel, AGY_HAKEN_SKRIPT)
    except OSError:
        return False


def _agy_treue_haken_anlegen(jobordner):
    """#6477 E2: Haken im Treue-Jobordner fuer JEDES Werkzeug; Nachweis vor dem Start."""
    ordner = Path(jobordner) / ".agents"
    ordner.mkdir(exist_ok=True)
    skript = AGY_HAKEN_SKRIPT.as_posix()
    if " " in skript:
        skript = '"%s"' % skript
    # E11: 45 s, weil der Rechner bis 28 s keine Programme startete (#6530) und agy
    # ab 1.6 bei Zeitueberschreitung durchlaesst; ein haengender Haken kostet bis 45 s.
    haken = {"type": "command", "command": "python " + skript, "timeout": 45}
    (ordner / "hooks.json").write_text(json.dumps(
        {"ks-treue": {"PreToolUse": [{"matcher": "*", "hooks": [haken]}]}}), encoding="utf-8")
    ok, grund = _agy_haken_aktiv(jobordner)
    if not ok:
        raise ValueError("cli=agy Treue ohne nachweisbaren Haken nicht gestartet: %s" % grund)


def _agy_haken_aktiv(arbeitsordner):
    """(True, None), wenn `<arbeitsordner>/.agents/hooks.json` einen PreToolUse-Haken
    fuer `run_command` traegt, dessen Befehl wortgleich das echte `agy_gate_adapter.py`
    startet (`_agy_haken_befehl_echt`); sonst (False, Grund). Ohne diesen Haken bekommt
    ein Lauf keine `command`-Erlaubnis."""
    datei = Path(arbeitsordner) / ".agents" / "hooks.json"
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return False, "agy-Haken-Datei %s fehlt/unlesbar (%s)" % (datei, type(exc).__name__)
    gruppen = daten.values() if isinstance(daten, dict) else []
    for gruppe in gruppen:
        eintraege = gruppe.get("PreToolUse") if isinstance(gruppe, dict) else None
        for eintrag in eintraege if isinstance(eintraege, list) else []:
            if not isinstance(eintrag, dict) or not {"run_command", "*"}.intersection(
                    str(eintrag.get("matcher", "")).split("|")):
                continue
            for haken in eintrag.get("hooks") or []:
                if not isinstance(haken, dict) or haken.get("type", "command") != "command":
                    continue
                if _agy_haken_befehl_echt(haken.get("command"), datei.parent):
                    return True, None
    return False, ("agy-Haken-Datei %s traegt keinen PreToolUse-Haken fuer run_command "
                   "der Form '<python> <pfad zu %s>'" % (datei, AGY_HAKEN_SKRIPT))


def _agy_read_file_erlaubt(settings_path=None):
    """Prueft die einzige Schranke, die `agy` im Kopfmodus fuer Datei-Lesen nutzt.

    Quelle Home-Datei; die zweite Quelle (Inline-Satz aus `--settings`, #3126 E1b)
    wertet `_agy_argv` vor diesem Aufruf aus.
    """
    pfad = Path(settings_path) if settings_path else AGY_SETTINGS_PATH
    if not pfad.is_file():
        return False, (
            "cli=agy: langer Auftrag braucht read_file-Erlaubnis (B4/B11), aber "
            "%s fehlt — `permissions.allow` in `~/.gemini/antigravity-cli/settings.json` "
            "pruefen." % pfad)
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, (
            "cli=agy: settings.json fuer read_file-Erlaubnis nicht auswertbar: %s" % exc)
    erlaubnis = daten.get("permissions", {}).get("allow", [])
    if not isinstance(erlaubnis, list):
        return False, "cli=agy: permissions.allow ist keine Liste — read_file-Erlaubnis nicht pruefbar."
    if not any(isinstance(eintrag, str) and eintrag.startswith("read_file(")
               for eintrag in erlaubnis):
        return False, (
            "cli=agy: langer Auftrag braucht eine read_file-Regel in permissions.allow "
            "(B4/B11), z.B. read_file(*).")
    return True, None


def _agy_bau_erlaubnis(satz):
    """Prueft den Inline-Satz des Bau-Profils (#3126, agy baut wie pi).

    Bauen braucht Lese- UND Schreibregel (W-KONT-4 K1/K3); `--mode accept-edits`
    ersetzt sie nicht, `--dangerously-skip-permissions` wird nie gesetzt. Es wird nur
    der uebergebene Inline-Satz geprueft - die Home-Datei wird nicht gelesen.
    Fail-closed: fehlt eine Regel oder ist der Satz nicht auswertbar (kein Objekt,
    `permissions` kein Objekt, `permissions.allow` keine Liste), wird NICHT gesendet
    (SYS-ADAPTER-ZEITPUNKT-01).

    H1 (#3126): Das ist eine Konsistenzprobe des Satzes, den `_agy_inline_settings`
    selbst gebaut hat - kein Schutz gegen Absicht und kein Wächter gegen Dritte,
    die den Satz vor diesem Aufruf veraendert haben.

    Der Auto-Update-Riegel `AGY_CLI_DISABLE_AUTO_UPDATE=true` ist Prozess-ENV
    (kein argv-Flag) und wird vom Dispatcher am Kindprozess gesetzt.
    """
    if not isinstance(satz, dict):
        return False, "cli=agy (Bau): Inline-Satz ist kein Objekt - Satz nicht pruefbar."
    permissions = satz.get("permissions")
    if not isinstance(permissions, dict):
        return False, "cli=agy (Bau): permissions ist kein Objekt - Satz nicht pruefbar."
    erlaubnis = permissions.get("allow", [])
    if not isinstance(erlaubnis, list):
        return False, "cli=agy (Bau): permissions.allow ist keine Liste - Satz nicht pruefbar."
    regeln = {e.split("(", 1)[0] for e in erlaubnis if isinstance(e, str) and "(" in e}
    fehlend = [aktion for aktion in ("read_file", "write_file") if aktion not in regeln]
    if fehlend:
        return False, (
            "cli=agy (Bau): im Inline-Satz fehlt %s - bauen braucht Lese- UND "
            "Schreibregeln (W-KONT-4 K1/K3), z.B. read_file(*) + write_file(*)."
            % " und ".join(fehlend))
    return True, None


def _agy_argv(exe, model, effort=None, rolle=None, prompt_text=None,
              timeout=None, workspace_root=None, control_root=None,
              bau_modus=False, angelegte_dateien=None, werkstueck=None,
              treue_papiere=None):
    """Antigravity headless: streamende JSONL-Ausgabe, Auftrag ueber `-p` statt stdin.

    Belegt in W-AGY-1: `agy` liest stdin nicht (B1), `--effort` kennt nur
    low|medium|high (B8), und Rollen-/Regeldateien wirken im Kopfmodus nicht (B9).
    Deshalb gibt es keinen Rollen-Schalter; der Auftrag muss vollstaendig im
    Prompt stehen.

    SYS-HERKUNFT-01 E3 (Teil 2): STATT `--output-format json` (End-JSON, in E3
    abgeloest) laeuft agy jetzt mit `--output-format stream-json` -> ein JSONL-
    Objekt je Zeile (top-level `event`: init | step_update | result). Der
    Chunk-Leser (`_spawn`, agy-Zweig, gated `cli=="agy"`) typt jede Zeile ueber
    den E1-Herkunftsvertrag (`_agy_ereignis_aus_zeile`) — dieselbe Fail-closed-/
    Herzschlag-Mechanik wie opencode (E2) und claude (E3 Teil 1), KEIN zweiter
    Parallelweg und KEIN End-JSON-Auspacker mehr. Die Auftrags-Uebergabe bleibt
    UNVERAENDERT `-p` (agy liest stdin nicht, B1); nur der Ausgabe-Vertrag wechselt.
    Belegt an den Mess-Fixturen `plan/_runtime/cli_struct_20260901_agy_stream_*`.

    `bau_modus` (W-KONT-4-INTEG): NUR hier verhaltenswirksam. Ohne bau_modus
    (Text-/Pruefpfad, Pruefer-Amt) gilt inline das Profil `lese` — kein
    Permission-Flag (kein gemessener Schreib-Schalter, K3). MIT bau_modus traegt der
    Lauf die Erlaubnis inline (`--settings`, Profil `bau`: read_file(*), write_file(*),
    command(*) - pi-Stufe, Hans-Wort 2026-12-07; Schutz gegen Versehen, nicht gegen
    Absicht, dazu die `deny`-Regeln aus `_agy_ort_sperren`); die Home-Datei wird nicht
    gelesen, ein Haken ist keine Pflicht. Der
    Satz wird fail-closed geprueft (`_agy_bau_erlaubnis`). Der
    Auto-Update-Riegel reist als Prozess-ENV (`AGY_CLI_DISABLE_AUTO_UPDATE`)
    und wird vom Dispatcher am Kind gesetzt, nicht hier im argv.
    """
    if rolle is not None:
        raise ValueError(
            "cli=agy kennt keinen wirksamen Rollen-Schalter im Kopfmodus (B9) — "
            "--rolle ist nur fuer cli=opencode zulaessig")
    model_name = model[len("agy/"):] if model.startswith("agy/") else model
    if not model_name:
        raise ValueError("cli=agy: Modellname ist nach dem agy/-Praefix leer")
    if effort and effort not in {"low", "medium", "high"} and not (
            model_name.endswith(AGY_STUFEN_SUFFIXE) and
            effort == model_name.rpartition("-")[2]):
        raise ValueError(
            "cli=agy: --effort %r unzulaessig; gueltig sind low|medium|high" % effort)
    if prompt_text is None:
        raise ValueError("cli=agy braucht den Auftrag als prompt_text fuer -p (B1)")

    # #3126 E1b: Pruefer-Lauf traegt die Erlaubnis inline (`--settings`), der Bau-Lauf
    # ebenfalls (Profil `bau`, immer mit command(*)). Im Pruefer-Lauf gilt die
    # command-Regex nur, wenn im agy-Arbeitsordner der Haken liegt (der Dispatcher setzt
    # dazu KS_AGY_PRUEFER=1 an der Kindumgebung); sonst laut ohne Befehle.
    if treue_papiere is not None:
        _agy_treue_haken_anlegen(workspace_root)
        satz = _agy_inline_settings("treue")
        satz["permissions"]["allow"] = ["read_file(%s)" % p for p in treue_papiere]
    elif bau_modus:
        satz = _agy_inline_settings("bau")
        ok, grund = _agy_bau_erlaubnis(satz)
        if not ok:
            raise ValueError(grund)
    else:
        satz = _agy_inline_settings("lese")
        ok, grund = _agy_haken_aktiv(workspace_root or os.getcwd())
        if ok:
            ok, grund = _agy_git_attr_source_ok()
        if ok:
            ok, grund = _agy_git_lokal_sauber(workspace_root or os.getcwd())
        if not ok:
            satz["permissions"]["allow"] = [
                r for r in satz["permissions"]["allow"] if not r.startswith("command(")]
            satz["permissions"]["deny"].append("command(*)")
            sys.stderr.write("WARNUNG: %s - agy-Pruefer-Lauf OHNE command-Erlaubnis.\n" % grund)
    satz["permissions"]["deny"] += _agy_ort_sperren(
        "bau" if bau_modus else "lese", workspace_root or os.getcwd(),
        control_root or _REPO_ROOT, werkstueck)
    erlaubt = satz["permissions"]["allow"]
    befehle = any(r.startswith("command(") for r in erlaubt)

    auftrag = prompt_text
    # #6477: Treue nie auslagern, der Waechter wiese die Auftragsdatei ab (AGY_ZEILE_MAX gilt).
    if treue_papiere is None and len(prompt_text) > AGY_ARGV_MAX_ZEICHEN:
        # Zwei Quellen fuer die read_file-Erlaubnis: Inline-Satz, sonst Home-Datei.
        if "read_file(*)" not in erlaubt:
            ok, grund = _agy_read_file_erlaubt()
            if not ok:
                raise ValueError(grund)
        AGY_PROMPT_DIR.mkdir(parents=True, exist_ok=True)
        prompt_datei = AGY_PROMPT_DIR / ("auftrag_%s.txt" % uuid.uuid4().hex)
        with prompt_datei.open("x", encoding="utf-8") as fh:
            fh.write(prompt_text)
        abs_pfad = str(prompt_datei.resolve())
        if angelegte_dateien is not None:
            # Only this adapter's actual write, recorded BEFORE model dispatch.
            # Metadata lets build detect subsequent changes to the prompt too.
            st = prompt_datei.lstat()
            angelegte_dateien[abs_pfad] = [st.st_mtime_ns, st.st_ctime_ns,
                                         st.st_size, st.st_mode, st.st_ino]
        auftrag = (
            "Lies mit read_file die Datei %s vollstaendig (notfalls in mehreren "
            "Zeilenbereichen).%s Fuehre den Auftrag darin aus."
            % (abs_pfad, "" if befehle else " KEIN Terminal, KEIN run_command."))

    argv = [exe, "--model", model_name, "--output-format", "stream-json"]
    # #6477 E9: Treue ohne Steuerbaum - dessen Haken wuerde mitgeladen und belegte
    # den fehlenden eigenen Haken ("loaded <n>" zaehlt nur).
    if treue_papiere is None:
        argv += _add_dir_argv("agy", control_root)
    # #3126 E3a: Traegt der Modellname die Stufe (`gemini-4-neon-medium`), gilt sie;
    # agy lehnt `--model …-low --effort high` ab (Beleg 3126_pruefer_messung,
    # e3a_ergebnis.md). Dann kein `--effort`, laut vermerkt statt still verworfen.
    if effort and model_name.endswith(AGY_STUFEN_SUFFIXE):
        sys.stderr.write(
            "HINWEIS: cli=agy: Modellname %s traegt die Stufe; --effort %s entfaellt (E3a).\n"
            % (model_name, effort))
    elif effort:
        argv += ["--effort", effort]
    argv += ["--settings", json.dumps(satz)]
    # Zeitgrenze IMMER ausdruecklich: `%ss` bei gesetzter Adapter-Uhr, `0s` sonst.
    # `0s` = agy wartet bis zum Lauf-Ende (`agy --help` 1.4.6: „0 waits until the
    # turn completes (default 0s)") — keine CLI-Eigenfrist, kein stiller Standard.
    # Quelle: W-HOLDOUT-LEBENSZEICHEN-1 E1 (Messung + Hans 2026-10-23).
    argv += ["--print-timeout", "%ss" % int(timeout or 0)]
    argv += ["-p", auftrag]
    laenge = len(subprocess.list2cmdline(argv))
    if laenge > AGY_ZEILE_MAX:
        raise ValueError(
            "cli=agy: Befehlszeile %d Zeichen > %d (%d deny-Regeln) - Lauf nicht gestartet; "
            "meist sehr viele Geheimnis-Dateien im Arbeitsordner."
            % (laenge, AGY_ZEILE_MAX, len(satz["permissions"]["deny"])))
    return argv


PI_CMD_ARGV_MAX = 8191
"""Laengste Kommandozeile, die `cmd.exe` ungeschnitten weiterreicht (Zeichen).

Wert: 8191 Zeichen · Quelle: Windows-Grenze fuer `cmd.exe`, im Plan fuer den
Pi-Rueckfall genannt (BAUPLAN_SYS-PI-01_W-PI-1b.md:218). Konsequenz: der
`pi.cmd`-Shim ist ein Batch-Skript; laeuft die Zeile in die Grenze, schneidet
cmd still ab. Der Adapter sperrt den Lauf deshalb VOR dem Senden laut
(`_pi_cmd_grenze`), statt einen halben Auftrag zu starten. Der direkte
node+cli.js-Weg ist nicht betroffen (dort gilt keine cmd-Grenze).
"""

PI_ZEILE_MAX = 1048576
"""Obergrenze EINER Pi-/agy-JSONL-Zeile (Bytes), eigens fuer `cli=pi` und `cli=agy`.
(agy: ganze Antwort samt Usage in EINER `result`-Zeile; Audit R1 #1508 B4.
Darueber meldet agy den generischen Grund `zeile_zu_lang`, nur pi hat einen eigenen.)

Wert: 1 MiB (1048576 B) · Quelle: ⚠ BAUCH, eigene Rechnung gegen die E1-Messung
(groesstes gemessenes Ereignis 54269 B, Hans-Entscheid 2026-09-01) und E0:
Pi liefert die GANZE Assistenten-Antwort in EINER `message_end`-Zeile, waehrend
opencode/claude Deltas streamen. Eine volle 32k-Token-Antwort (~128 KB Text,
JSON-Escaping ~10 %) bleibt damit 7-fach unter dem Deckel.
Konsequenz: eine laengere Zeile wird nicht mehr als `unknown` verworfen, sondern
als eigener Grund `pi_antwort_zu_lang` gemeldet (run_error, Byte-Zahl im Beleg);
Ausnahme W-PRF-Z1 E5: `agent_end` kopiert das gesamte Gespraech samt Systemtext
(t1825_20261127T222446Z_a1e8e6, t2678_20261126T225722Z_e84736: Typ agent_end,
1052672 B am Messpunkt), nicht die Antwort. Sein Payload wird oberhalb desselben
Deckels stromweise verworfen, nur das Struktur-Lebenszeichen bleibt.
#5812 (Pi 1.4.0, read-Ausgabe 1052672 B): dasselbe gilt fuer
`tool_execution_update`, `tool_execution_end`, `turn_end` sowie `message_start`
und `message_end` mit `message.role=toolResult` als erstem message-Feld.
Erkennung nur am Zeilenanfang mit `type` zuerst, bei message-Typen danach
`message`; andere Feldreihenfolgen bleiben laut. Folge: bei einer verworfenen
`tool_execution_end`-Zeile fehlt der Erfolgs-Beleg im Leseprotokoll; offene
fremde Reads werden dennoch als fremd gelesen gewertet (bei unbekannter
Kopfreihenfolge alle offenen fremden Reads). Am Lauf-Ende meldet eine einzige
Sammelzeile Anzahl, Typ, PI_ZEILE_MAX und fehlenden Lese-Beleg auf stderr,
hinter den Fehlermeldungen von cmd_run (auch bei erfolgreichem Lauf). Antworten
kommen ausschliesslich aus assistant-`message_end`; deren Deckel bleibt
unveraendert. Der Restpuffer haelt hoechstens 1 MiB je Zeile. Wert/Quelle/Konsequenz bleiben
hier benannt — kein stilles Limit.
"""


def _pi_start(exe):
    """Resolver supplies node + cli.js on Windows, a single executable elsewhere."""
    return list(exe) if isinstance(exe, (tuple, list)) else [exe]


# Strict reader for the two rights blocks of a role header. Deliberately NO
# YAML package: requirements-adapter.txt pins only json5, and a new undeclared
# dependency would break the documented adapter-only install (Audit R1/D2).
_PI_KOPF_TOP = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):[ \t]*(.*)$")
_PI_KOPF_SUB = re.compile(r"^([ \t]+)([^:\s][^:]*):[ \t]*(.*)$")
_PI_RECHTE = ("write", "edit", "bash")


def _pi_kopf_rechte(kopf, name):
    """Only `tools:`/`permission:` as flat `schluessel: wert` pairs.

    Everything else is rejected fail-closed: Pi's `--tools` is an all-or-nothing
    allowlist and cannot express per-command rules such as
    `bash: {"git *": allow, "*": deny}`. Accepting such a header would hand the
    role full bash — more than its spec grants (Audit R1/D4, Opus-Hinweis 3).
    """
    bloecke = {}
    aktuell = None
    for zeile in kopf.splitlines():
        if not zeile.strip() or zeile.lstrip().startswith("#"):
            continue
        top = _PI_KOPF_TOP.match(zeile)
        if top:
            schluessel, wert = top.group(1), top.group(2).strip()
            aktuell = schluessel if schluessel in ("tools", "permission") else None
            if aktuell is None:
                continue
            if wert:
                raise ValueError(
                    "Pi-Rolle %s: %r muss ein Block sein (nicht %r) — Pi kann nur "
                    "eine vollstaendige Werkzeugliste, keine Einzelregeln."
                    % (name, schluessel, wert))
            bloecke[aktuell] = {}
            continue
        if aktuell is None:
            continue
        unter = _PI_KOPF_SUB.match(zeile)
        if unter is None:
            raise ValueError("Pi-Rolle %s: unlesbare Zeile im %r-Block: %r"
                             % (name, aktuell, zeile.strip()))
        einzug = len(unter.group(1).expandtabs(2))
        feld, wert = unter.group(2).strip(), unter.group(3).strip()
        if einzug > 2:
            raise ValueError(
                "Pi-Rolle %s: verschachtelte Regel %r in %r ist mit Pi nicht "
                "abbildbar (Muster-Regeln wie 'bash: {\"git *\": allow, \"*\": deny}') "
                "— fail-closed abgewiesen, statt volles %s zu geben."
                % (name, feld, aktuell, feld))
        if not wert or wert[0] in "{[|>":
            raise ValueError(
                "Pi-Rolle %s: %r hat keinen skalaren Wert — Block, Liste oder "
                "Muster-Regel (z. B. bash: {\"git *\": allow, \"*\": deny}) ist "
                "mit Pi nicht abbildbar (--tools ist alles-oder-nichts)."
                % (name, feld))
        if aktuell == "tools":
            if wert not in ("true", "false"):
                raise ValueError("Pi-Rolle %s: Werkzeug %r braucht true/false, nicht %r"
                                 % (name, feld, wert))
            bloecke[aktuell][feld] = (wert == "true")
        else:
            bloecke[aktuell][feld] = wert.strip("\"'")
    return bloecke


def _pi_werkzeuge(bloecke, name, bau_modus):
    """Least privilege, fail-closed, from the parsed rights blocks.

    Writing needs (a) explicit `true` for write, edit AND bash, (b) no `deny`
    and no `ask` on any of them (a non-interactive run cannot answer `ask`, so
    it counts as `deny`), and (c) the build path (`--erlaube-datei-schreiben`).
    """
    tools = bloecke.get("tools")
    if not isinstance(tools, dict) or not tools:
        raise ValueError("Pi-Rolle ohne belegte Werkzeug-Rechte: %s" % name)
    rechte = bloecke.get("permission")
    if not isinstance(rechte, dict):
        raise ValueError("Pi-Rolle ohne auswertbare permission: %s" % name)
    for feld in _PI_RECHTE:
        wert = rechte.get(feld)
        if wert not in (None, "allow", "ask", "deny"):
            raise ValueError("Pi-Rolle %s: unbekannter Rechte-Wert %r fuer %r — "
                             "Pi-Mapping kennt nur allow/ask/deny." % (name, wert, feld))
    gewuenscht = all(tools.get(t) is True for t in _PI_RECHTE)
    erlaubt = all(rechte.get(t) in (None, "allow") for t in _PI_RECHTE)
    if gewuenscht and erlaubt and bau_modus:
        return "read,bash,edit,write"
    if gewuenscht and erlaubt:
        sys.stderr.write(
            "[pi] Rolle %s darf laut Spec schreiben, laeuft aber ohne "
            "--erlaube-datei-schreiben -> nur read,grep,find,ls.\n" % name)
    # Read-only roles may explicitly grant shell access independently of file
    # writing (ks-pruefer: bash true/allow, write/edit false). This is NOT a
    # filesystem sandbox; the role still forbids changing repository files.
    if (tools.get("write") is False and tools.get("edit") is False
            and tools.get("bash") is True and rechte.get("bash") == "allow"):
        return "read,grep,find,ls,bash"
    return "read,grep,find,ls"


def _pi_rollenprofil(rolle, workspace_root=None, bau_modus=False):
    """Neutral role body and least-privilege tools from the canonical header."""
    name, fehler = _resolve_rolle(rolle, cwd=workspace_root)
    if name is None:
        raise ValueError(fehler)
    pfad = Path(workspace_root or os.getcwd()) / ".opencode" / ROLLEN_DIR / (name + ".md")
    text = pfad.read_text(encoding="utf-8")
    teile = re.split(r"(?m)^---\s*$", text, maxsplit=2)
    if len(teile) != 3 or teile[0].strip():
        raise ValueError("Pi-Rolle braucht einen YAML-Kopf: %s" % name)
    # Read ONLY the rights blocks. Existing OpenCode descriptions may contain
    # bare ': ' (e.g. ks-recon-existenz:2); they are prose, not rights.
    bloecke = _pi_kopf_rechte(teile[1], name)
    if "tools" not in bloecke:
        raise ValueError("Pi-Rolle ohne belegte Werkzeug-Rechte: %s" % name)
    if "permission" not in bloecke:
        raise ValueError("Pi-Rolle ohne auswertbare permission: %s" % name)
    # E0 M3: --tools REPLACES all builtins; no MCP/extensions may add tools.
    werkzeuge = _pi_werkzeuge(bloecke, name, bau_modus)
    body = teile[2].strip()
    if not body:
        raise ValueError("Pi-Rollenkoerper ist leer: %s" % name)
    return body, werkzeuge


# Role bodies travel as a FILE (BAUPLAN :182): `--append-system-prompt <text|path>`
# — Pi 1.4.0 reads the file contents when the value is an existing path
# (dist/core/resource-loader.js `resolvePromptInput`). Keeps the body out of the
# process listing and out of cmd.exe's 8191-character line.
_PI_TEMP_DATEIEN = []


def _pi_rollendatei(body):
    """Write the role body to a temp file OUTSIDE the workspace and return its path."""
    fd, pfad = tempfile.mkstemp(prefix="ks-pi-rolle-", suffix=".md")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body)
    except OSError:
        try:
            os.unlink(pfad)
        except OSError:
            pass
        raise
    _PI_TEMP_DATEIEN.append(pfad)
    return pfad


def _pi_temp_aufraeumen():
    """Remove role temp files after the run (also on abnormal process end)."""
    while _PI_TEMP_DATEIEN:
        pfad = _PI_TEMP_DATEIEN.pop()
        try:
            os.unlink(pfad)
        except OSError:
            pass


atexit.register(_pi_temp_aufraeumen)


def _pi_cmd_grenze(exe, argv):
    """Loud guard for the pi.cmd shim; None when the direct node path runs."""
    if isinstance(exe, (tuple, list)):
        return None
    if os.name != "nt" or not str(exe).lower().endswith((".cmd", ".bat")):
        return None
    laenge = sum(len(a) + 3 for a in [str(exe)] + [str(a) for a in argv])
    if laenge >= PI_CMD_ARGV_MAX:
        return ("cli=pi: Kommandozeile ~%d Zeichen >= cmd.exe-Grenze %d — der "
                "pi.cmd-Rueckfall wird gesperrt (kein stilles Abschneiden). "
                "node + dist/bundle/cli.js direkt starten." % (laenge, PI_CMD_ARGV_MAX))
    return None


# Werkzeug-neutraler Helfer-Startsatz, einzige Quelle auch fuer Brief-Geruest
# und Self-Check. Messbeleg: #2093 E1 — vorn im Auftrag wirkt der Satz auch
# mit Rolle und bei OpenCode/Claude; der Pi-System-Anhang bleibt unveraendert.
# Konstantenname bleibt fuer W-RK-6; Umlaut-Umschreibung gewollt.
PI_HELFER_STARTSATZ = (
    "Helfer-Lauf: Bevor du antwortest, lies regeln/_wegweiser/gilt-immer.md und den "
    "Wegweiser deiner Lage in regeln/_wegweiser/ (Kern-Abschnitt Gedaechtnis) und "
    "daraus die Regel-Datei."
)


# #2585 E5: Worker-Laeufe (`--lauf-rolle worker`) haben keine Werkzeuge und sollen keine Regeldatei
# lesen; der Lese-Startsatz fuer Helfer bleibt ihnen erspart. Alle anderen Rollen unveraendert.
STARTSATZ_LOSE_LAUF_ROLLE = "worker"


def auftrag_mit_startsatz(text, pruef_art, lauf_rolle=None):
    """Gesendeten Auftrag bilden; dieselbe Fassung gilt fuer die Urteil-Ernte."""
    if (pruef_art in BEGRENZTES_LESEN_PRUEF_ARTEN or lauf_rolle == STARTSATZ_LOSE_LAUF_ROLLE
            or text.startswith(PI_HELFER_STARTSATZ)):
        return text
    return PI_HELFER_STARTSATZ + "\n\n" + text


# Ticket #867 (Hans 2026-11-16): Command Code laeuft ueber pi als Provider-Erweiterung.
# Quelle: pi-Einstellungen `packages` und `pi list` (npm:pi-commandcode-provider 0.8.4),
# `pi --help` (-e nimmt Datei, builtin:<name> oder Paketquelle); Abrufstand 2026-11-16.
# Nur geladen, wenn das Modell mit `commandcode/` beginnt (Audit #867: eine spaeter
# geladene Fremd-Erweiterung stuende sonst in jedem pi-Lauf hinter dem Waechter;
# ohne sie scheitert commandcode/ mit `Unknown provider`). --no-extensions bleibt.
# Quelltext-Befund pi-commandcode-provider 0.8.4: keine Tool-/Input-Hooks
# (kein tool_call/tool_result); registriert Provider + Befehle (index.ts:301,
# src/runtime.ts:164) und Hooks before_agent_start (index.ts:251,293: nur
# Hinweis-Meldungen), session_start (:262), message_end (:415: normalisiert die
# Assistenten-Nachricht), session_shutdown (:485).
# #4894: Uebergangs-Bruecke `.pi/extensions/ks_commandcode_session.js` — Command Code
# verlangt ab 23.12.2026 00:00 UTC den Header `CommandCode-Session-Id` (sonst 400
# `session_id_required`), pi-commandcode-provider 0.8.4 sendet ihn nicht (Upstream-
# Issue patlux/pi-commandcode-provider#252, PR #253 ungemergt). Die Bruecke laedt nur
# fuer `commandcode/`-Modelle und faellt nach dem Upstream-Release des Providers weg.
PI_COMMANDCODE_ERWEITERUNG = "npm:pi-commandcode-provider"


def _pi_argv(exe, model, effort, rolle=None, prompt_text=None,
             timeout=None, workspace_root=None, control_root=None, bau_modus=False,
             treue=False, ohne_startsatz=False, orte_laden=True, rollen_workspace=None):
    """Pi 1.4.0, E0 M1/M3/M4 + F3a: stdin only; no session, contexts, MCP or
    auto-discovered extensions — the existing ks_gate guard extension
    (.pi/extensions/ks_gate.js at control_root or repo) is loaded explicitly,
    followed by the optional ks_orte.js notice only in write mode (never treue).

    Seven thinking levels from E0 M1; omitted effort leaves Pi's own default.
    No new length or time limit: stdin + existing adapter timeout (0 = off).
    """
    if "/" not in model or not all(model.split("/", 1)):
        raise ValueError("cli=pi braucht provider/modell als Modellname")
    if effort is not None and effort not in PI_DENKSTUFEN:
        raise ValueError("cli=pi: ungueltige Denkstufe %r (%s)" % (effort, "|".join(PI_DENKSTUFEN)))
    argv = _pi_start(exe) + ["--print", "--mode", "json", "--no-session",
        "--no-context-files", "--no-extensions", "--no-mcp",
        "--provider", model.split("/", 1)[0], "--model", model]
    # F3a (W-PI-FREI-1): neben der abgestellten automatischen Erweiterungs-Suche
    # (--no-extensions) laedt sie die bestehende Wächter-Erweiterung, bei
    # commandcode/ zusaetzlich Provider und Session-Bruecke (#4894, unten) —
    # dieselbe Pfad-Quelle wie der Kern darunter (control_root, sonst Repo).
    # Fremde Projekt-Erweiterungen bleiben aus. Wirkung des Wächters: Schreiben
    # in Hauptordner/Fremd-Sets, Stash und Lese-Sperre — kein Persona-Schutz und
    # keine Shell-Geheimnis-Sperre. Fehlender Wächter: laut errors, kein Lauf.
    rueck = Path(control_root) if control_root else _REPO_ROOT
    waechter = rueck / ".pi" / "extensions" / "ks_gate.js"
    if not waechter.is_file():
        raise ValueError("Pi-Waechter-Erweiterung fehlt oder ist unlesbar: %s" % waechter)
    argv += ["--extension", str(waechter)]
    if bau_modus and not treue and orte_laden:
        # W-F #5431: nur Schreib-Laeufe; --no-extensions unterbindet auch den Orts-Hinweis. Explizit
        # NACH dem Waechter laden; fehlt er, fehlt nur der Hinweis (kein Gate).
        orte = rueck / ".pi" / "extensions" / "ks_orte.js"
        if orte.is_file():
            argv += ["--extension", str(orte)]
        else:
            sys.stderr.write("Pi-Orts-Hinweis fehlt: %s - Lauf ohne Hinweis.\n" % orte)
    if model.startswith("commandcode/"):
        argv += ["--extension", PI_COMMANDCODE_ERWEITERUNG]
        # #4894: Bruecke aus derselben Pfad-Quelle wie der Waechter; fehlt sie,
        # bricht der Lauf laut ab (kein stiller Verzicht auf den Pflicht-Header).
        bruecke = rueck / ".pi" / "extensions" / "ks_commandcode_session.js"
        if not bruecke.is_file():
            raise ValueError("Pi-CommandCode-Session-Bruecke fehlt oder ist unlesbar: %s" % bruecke)
        argv += ["--extension", str(bruecke)]
    # --no-context-files switches Pi's native AGENTS.md discovery off, so the one
    # explicit append of control_root's AGENTS.md below is the only load (no double).
    kern = Path(control_root) / "AGENTS.md" if control_root else _REPO_ROOT / "AGENTS.md"
    if not kern.is_file():
        raise ValueError("Pi-Kern fehlt: %s" % kern)
    argv += ["--append-system-prompt", str(kern)]
    if effort is not None:
        argv += ["--thinking", effort]
    if treue:
        # Papier-Leseprofil (Treue und GO): genau `read`, nie Schreib-/Shell-/Such-
        # Werkzeug. Der Arbeitsordner traegt nur die OpenCode-Rollenkopie; der
        # Pi-taugliche Rollenkoerper kommt aus der kanonischen Rolle des Steuerbaums.
        if bau_modus:
            raise ValueError("cli=pi: Treue-Leseprofil und Schreib-Modus schliessen sich aus")
        if rolle is not None:
            body, _unused = _pi_rollenprofil(rolle, control_root or _REPO_ROOT)
            argv += ["--append-system-prompt", _pi_rollendatei(body)]
        argv += ["--tools", "read"]
    elif rolle is not None:
        body, werkzeuge = _pi_rollenprofil(
            rolle, rollen_workspace or workspace_root, bau_modus=bau_modus)
        argv += ["--append-system-prompt", _pi_rollendatei(body), "--tools", werkzeuge]
    else:
        if not ohne_startsatz:  # #2585 E5: Worker-Lauf (--lauf-rolle worker) ohne Lese-Startsatz
            argv += ["--append-system-prompt", _pi_rollendatei(PI_HELFER_STARTSATZ)]
        # Opus-Hinweis 1 / D1: without --erlaube-datei-schreiben a Pi run is a
        # read/text run, even outside the build path. build.py sets that switch
        # only on the build path (fail-closed promise).
        argv += ["--tools", "read,bash,edit,write" if bau_modus else "read,grep,find,ls"]
    return argv


# E0 M1 (Pi 1.4.0): unsupported levels are rejected before sending, never mapped.
PI_DENKSTUFEN = ("off", "minimal", "low", "medium", "high", "xhigh", "max")


CLIS = {
    "pi": {"bins": ("pi", "pi.cmd"), "argv": _pi_argv},
    "opencode": {
        "bins": ("opencode", "opencode.cmd", "opencode.exe", "opencode.bat"),
        "argv": _opencode_argv,
    },
    "claude": {
        "bins": ("claude", "claude.cmd", "claude.exe", "claude.bat"),
        "argv": _claude_argv,
    },
    "agy": {
        "bins": ("agy", "agy.exe", "agy.cmd", "agy.bat"),
        "argv": _agy_argv,
    },
}


# #2171: E0/Weg A belegt nur claude. Kein Eintrag heisst nicht rufbar.
# Pfad erst beim Aufruf absolut bilden (auch bei fremdem Arbeitsverzeichnis).
# #2395: `nur-web` und `nur-notion-lesen` nach demselben Muster. `erlaubt` ->
# `--allowedTools`, `sperren` -> `--disallowedTools` (beide optional, leer =
# Pfad wie #2171). `soll_dienste` = Paare (name, status); None als Status =
# Status wird nicht verlangt (leere Liste: strikt leer).
# Notion: nur die drei Lese-Namen (gemessen: search/fetch m7, query-data-sources
# m3). Die Sperrliste (Messung m3 + create-pages, 77 bekannte Namen minus die
# drei Lese-Namen) bringt `init` auf die Soll-Menge; der NACHWEIS ist der exakte
# Vergleich der Probe: ein unbekanntes/umbenanntes Notion-Werkzeug bricht laut ab.
_NOTION_PRAEFIX = "mcp__notion__notion-"
_NOTION_LESEN = ("search", "fetch", "query-data-sources")
_NOTION_GESPERRT = (
    "calendar-cancel-events calendar-create-events calendar-list-calendar-resources "
    "calendar-list-calendars calendar-list-contacts calendar-list-coworkers-events "
    "calendar-list-events calendar-update-events complete-mcp-setup "
    "convert-page-to-skill convert-to-meetings-database create-attachment "
    "create-comment create-database create-file-upload create-folder "
    "create-meeting-note create-pages create-suggested-edit create-view "
    "delete-comment delete-databases delete-pages download-attachment "
    "download-skill duplicate-page get-async-task get-comments get-enabled-skills "
    "get-file-download-urls get-groups get-self get-session-status get-setup-guide "
    "get-sidebar-tabs get-suggested-edit get-teams get-tool-access get-users "
    "get-version-changes link-meeting-note-to-calendar-event list-favorite-pages "
    "list-page-backlinks list-private-pages list-recent-pages list-session-events "
    "list-shared-pages memory-search move-pages query-meeting-notes "
    "query-multiple-data-sources query-sessions read-session-event "
    "resolve-suggested-edit restore-pages restore-version search-agents "
    "search-sessions send-message-to-session set-comment-reaction "
    "set-discussion-resolved spawn-session stop-session update-comment "
    "update-data-source update-folder update-page update-page-favorites "
    "update-sidebar-tabs update-skill-settings update-view upload-skill "
    "view-version wait-session").split()
_KIND_ENV = {"ENABLE_CLAUDEAI_MCP_SERVERS": "false"}
PROFILE = {
    "ohne-werkzeuge": {
        "claude": {
            "argv": ["--input-format", "stream-json", "--tools", ""],
            "mcp_config": "scripts/mcp_leer.json",
            "env": dict(_KIND_ENV),
            "soll_werkzeuge": [],
            "soll_dienste": [],
        },
    },
    "nur-web": {
        "claude": {
            "argv": ["--input-format", "stream-json",
                     "--tools", "WebSearch,WebFetch"],
            "mcp_config": "scripts/mcp_leer.json",
            "env": dict(_KIND_ENV),
            "erlaubt": [],
            "sperren": ["mcp__*"],
            "soll_werkzeuge": ["WebFetch", "WebSearch"],
            "soll_dienste": [],
        },
    },
    "nur-notion-lesen": {
        "claude": {
            "argv": ["--input-format", "stream-json", "--tools", ""],
            "mcp_config": "scripts/mcp_notion.json",
            "env": dict(_KIND_ENV),
            "erlaubt": [_NOTION_PRAEFIX + n for n in _NOTION_LESEN],
            "sperren": [_NOTION_PRAEFIX + n for n in _NOTION_GESPERRT],
            "soll_werkzeuge": [_NOTION_PRAEFIX + n for n in _NOTION_LESEN],
            "soll_dienste": [("notion", "connected")],
        },
    },
}
# Schalter-Feld in `args` -> (Profil-Name, Schalter-Text). Reihenfolge = Meldung.
PROFIL_SCHALTER = (
    ("ohne_werkzeuge", "ohne-werkzeuge", "--ohne-werkzeuge"),
    ("nur_web", "nur-web", "--nur-web"),
    ("nur_notion_lesen", "nur-notion-lesen", "--nur-notion-lesen"),
)
# Wert und Wortlaut nach E0/Weg A; keine Aufruferdaten in diesem ersten Zug.
WERKZEUG_PROBE_TEXT = "Antworte nur mit OK."


# --------------------------------------------------------------------------- #
# Rollen-Auflösung (SYS-NEUTRAL-REST A4) — lebt NUR hier.
# --------------------------------------------------------------------------- #
# Die Rollendatei .opencode/agent/<name>.md IST die Rolle: Kopfzeilen tragen
# Zweck/Betriebsart/Rechte, der Koerper ist der Auftrag. Aufgeloest wird an
# EINER Stelle (Ein-Werkzeug-Prinzip); build.py reicht den Namen nur durch.
ROLLEN_DIR = "agent"          # unter .opencode/
ROLLEN_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_REPO_ROOT = Path(__file__).resolve().parent.parent   # CWD-unabhaengig verankert
AGY_PROMPT_DIR = wurzeln.runtime_pfad(_REPO_ROOT, "temp_reports", "agy")

# W-NEUTRAL-M6-2: das Schild fuer rollenlose Maschinen-Dispatches. Ohne --agent
# startet der Adapter OpenCode headless schild-LOS — OpenCode fuellt seinen
# Default-Agenten `build` ein, denselben Namen, den Hans' echte Chats tragen;
# der Session-Viewer kann beide nicht unterscheiden (Beleglage M6-1: 3.095 von
# 3.109 sichtbaren OC-Zeilen agent=build). Ab jetzt bekommt jeder rollenlose
# OpenCode-Lauf dieses Schild beim Versand (argv --agent + DB-Spalte `agent`);
# echte Hans-Chats laufen nie durch den Adapter und tragen es nie. Der Name
# durchlaeuft denselben fail-closed _resolve_rolle-Nachweis wie jeder genannte
# Rollen-Name (fehlt die Datei am Arbeitsort: Exit 2 statt stiller Start).
# Rollendatei: .opencode/agent/ks-maschine.md (Minimal-Rolle, 1 Satz).
OC_MASCHINEN_ROLLE = "ks-maschine"

def _resolve_rolle(name, cwd=None, repo_root=None):
    """Rollen-Namen pruefen und die Rollendatei DORT nachweisen, wo OpenCode sucht.

    Returns (name, hinweis_oder_None) bei Erfolg, (None, fehlertext) sonst —
    fail-closed: ein nicht nachweisbarer Name wird NICHT an das CLI
    weitergegeben. Sonst faellt OpenCode still auf seine Standard-Rolle zurueck
    (gemessen: bei `mode: subagent` erscheint nur eine Warnung, der Lauf geht mit
    der Standard-Rolle weiter) — genau diese stille Verwechslung wird hier
    verhindert.

    MASSGEBLICH IST DAS ARBEITSVERZEICHNIS, nicht diese Datei (Gegencheck-Fund 1,
    openai/gpt-5.6-sol): OpenCode loest `.opencode/agent/` gegen sein CWD auf.
    Eine erste Fassung prueft gegen die Repo-Wurzel und WARNTE nur bei Abweichung
    — damit war der zugesagte fail-closed-Schutz genau in dem Fall weg, in dem er
    zaehlt (Aufruf aus einem Unterordner: Nachweis gruen, OpenCode findet nichts,
    stiller Rueckfall). Jetzt wird gegen das CWD geprueft; die Repo-Wurzel dient
    nur noch der Diagnose ("dort liegt die Rolle, hier wurde gesucht").

    Der Name muss einem engen Muster genuegen (kein Pfad, keine
    Verzeichnis-Spruenge, Kleinschreibung). Zusaetzlich wird geprueft, dass die
    aufgeloeste Datei WIRKLICH im Rollen-Ordner liegt (Gegencheck-Fund 3:
    `is_file()` folgt Verknuepfungen — eine Verknuepfung im Rollen-Ordner koennte
    sonst fremden Inhalt als Rolle einspielen).
    """
    hier = Path(cwd) if cwd else Path.cwd()
    root = Path(repo_root) if repo_root else _REPO_ROOT
    if not name or not ROLLEN_NAME_RE.match(name):
        return None, ("Rollen-Name %r unzulaessig — erlaubt sind Kleinbuchstaben, "
                      "Ziffern, '.', '-', '_' (kein Pfad, nicht leer)." % name)
    ordner = hier / ".opencode" / ROLLEN_DIR
    datei = ordner / ("%s.md" % name)
    if not datei.is_file():
        vorhanden = sorted(p.stem for p in ordner.glob("*.md")) if ordner.is_dir() else []
        zusatz = (" Bekannt: %s" % ", ".join(vorhanden)) if vorhanden else \
                 " Der Rollen-Ordner ist leer oder fehlt."
        # Diagnose-Hilfe: liegt die Rolle an der Repo-Wurzel, ist die Ursache das
        # Arbeitsverzeichnis — das sagen, statt den Aufrufer raten zu lassen.
        if (root / ".opencode" / ROLLEN_DIR / ("%s.md" % name)).is_file():
            zusatz += (" URSACHE: Arbeitsverzeichnis. OpenCode sucht Rollen im "
                       "ARBEITSVERZEICHNIS (%s); die Rolle liegt aber an der "
                       "Repo-Wurzel (%s). Von dort aus aufrufen." % (hier, root))
        return None, ("Rolle %r nicht gefunden: %s fehlt.%s" % (name, datei, zusatz))
    # Verknuepfungs-Ausbruch: aufgeloestes Ziel muss im Rollen-Ordner liegen.
    try:
        echt = datei.resolve()
        drin = echt.parent == ordner.resolve()
    except OSError as exc:
        return None, ("Rolle %r nicht pruefbar: %s" % (name, exc))
    if not drin:
        return None, ("Rolle %r zeigt aus dem Rollen-Ordner heraus (%s -> %s) — "
                      "abgewiesen: eine Rolle muss in %s liegen."
                      % (name, datei, echt, ordner))
    return name, None


def _audit_opencode_rolle(control_root, rolle, *, maschinen_default=False):
    """#6053: gemessene Lauf-Konfig, keine Rollenkopie ins Werkstueck."""
    root = Path(control_root)
    config = json.loads((root / "opencode.json").read_text(encoding="utf-8"))
    permission = config["permission"]
    if not isinstance(permission, dict) or not permission:
        raise ValueError("Audit-Steuerbaum ohne permission-Block")
    text = (root / ".opencode" / ROLLEN_DIR / (rolle + ".md")).read_text(encoding="utf-8")
    teile = re.split(r"(?m)^---\s*$", text, maxsplit=2)
    if len(teile) != 3 or teile[0].strip() or not teile[2].strip():
        raise ValueError("Audit-Rolle braucht Kopf und Rollentext: %s" % rolle)
    kopf = {m.group(1): m.group(2).strip().strip("\"'")
            for m in (_PI_KOPF_TOP.match(z) for z in teile[1].splitlines()) if m}
    unbekannt = set(kopf) - {"description", "mode", "temperature", "tools", "permission"}
    if unbekannt:
        raise ValueError("Audit-Rolle mit unbekannten Kopf-Feldern: %s" % ", ".join(sorted(unbekannt)))
    bloecke = _pi_kopf_rechte(teile[1], rolle)
    konfig_agent = config.get("agent", {})
    if not isinstance(konfig_agent, dict):
        # ValueError ist der bestehende Vertrag fuer ungueltige Audit-Konfig.
        raise ValueError("Audit-Steuerbaum mit ungueltigem agent-Block")  # noqa: TRY004
    konfig_rolle = konfig_agent.get(rolle, {})
    if not isinstance(konfig_rolle, dict):
        raise ValueError(f"Audit-Steuerbaum mit ungueltigem agent-Eintrag: {rolle}")  # noqa: TRY004
    konfig_rechte = konfig_rolle.get("permission", {})
    if not isinstance(konfig_rechte, dict):
        raise ValueError(f"Audit-Steuerrolle mit ungueltigem permission-Block: {rolle}")  # noqa: TRY004
    if any(w not in ("allow", "ask", "deny") for w in konfig_rechte.values()):
        raise ValueError(f"Audit-Steuerrolle mit unbekanntem permission-Wert: {rolle}")
    fehlende = [block for block in ("permission", "tools") if block not in bloecke
                and not (block == "permission" and "permission" in konfig_rolle)]
    if fehlende and not maschinen_default:
        raise ValueError("Audit-Rolle %s: Block %s fehlt" % (rolle, fehlende[0]))
    # Das Maschinen-Schild ohne eigene Rechte erbt allein die Steuer-Konfig.
    # Ein vorhandener permission-Block gilt auch, wenn der tools-Block fehlt
    # (#6301: ks-maschine sperrt die Websuche ohne tools-Block, damit Pi die
    # Rolle weiter laut abweist).
    tools = dict(bloecke.get("tools") or {})
    if "permission" in bloecke:
        rechte = dict(bloecke["permission"])
    else:
        rechte = {}
    if not kopf["description"] or kopf["mode"] not in ("all", "primary", "subagent"):
        raise ValueError("Audit-Rolle ohne Beschreibung/gueltigen mode")
    if any(w not in ("allow", "ask", "deny") for w in rechte.values()):
        raise ValueError("Audit-Rolle mit unbekanntem permission-Wert")
    # #6066: Projekt-Konfig ist im Fremd-Audit aus; agent-Rechte selbst
    # uebernehmen. Keine Quelle darf ein deny der anderen wieder oeffnen.
    for tool, wert in konfig_rechte.items():
        if rechte.get(tool) != "deny":
            rechte[tool] = wert
    for tool, erlaubt in tools.items():
        if not erlaubt:
            rechte[tool] = "deny"
    # OpenCode fasst auch write/patch unter edit zusammen. Ein tools:false
    # darf deshalb nicht durch ein breites permission:edit:allow geoeffnet werden.
    if any(tools.get(t) is False for t in ("write", "edit", "patch", "apply_patch")):
        rechte["edit"] = "deny"
    agent = {"description": kopf["description"], "mode": kopf["mode"],
             "prompt": teile[2].strip()}
    if "permission" in bloecke or "permission" in konfig_rolle:
        agent["permission"] = rechte
    if "temperature" in kopf:
        temperatur = json.loads(kopf["temperature"])
        if type(temperatur) not in (int, float):
            raise ValueError("Audit-Rolle mit ungueltiger temperature")
        json.dumps(temperatur, allow_nan=False)  # Nur JSON-Zahlen, kein NaN/Infinity.
        agent["temperature"] = temperatur
    # Projekt-Konfig ist im Fremd-Audit aus: die stehenden Regeln daher
    # ausdruecklich aus dem Steuerbaum laden, nie relativ zum Werkstueck.
    instructions = []
    for eintrag in ["AGENTS.md", *config.get("instructions", [])]:
        pfad = (root / eintrag).resolve()
        if not pfad.is_file():
            raise ValueError("Audit-Regeldatei fehlt: %s" % pfad)
        instructions.append(str(pfad))
    return permission, agent, instructions


def _which_nativ(name):
    """`which`, unter POSIX ohne Windows-Starter ueber WSL-Interop (Treffer unter `/mnt/`).
    Maßstab ist die Linux-Fassung des Programms (W5 L7); unter Windows unveraendert `which`."""
    found = which(name)
    if os.name == "nt" or not found or not found.startswith("/mnt/"):
        return found
    pfad = os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep)
                           if p and not p.startswith("/mnt/"))
    return which(name, path=pfad) if pfad else None


def _resolve_bin(cli):
    """Binary auf PATH finden (Windows: .cmd/.exe/.bat). None wenn nicht da."""
    for name in CLIS[cli]["bins"]:
        found = _which_nativ(name)
        if found:
            if os.name == "nt" and cli == "pi":
                native = Path(found).parent / "node_modules" / "@earendil-works" / "pi-coding-agent" / "dist" / "bundle" / "cli.js"
                node = which("node")
                if native.is_file() and node:
                    return (node, str(native))
                # E0 M4 measured both paths; never silently switch to cmd parsing.
                shim = which("pi.cmd")
                if shim:
                    sys.stderr.write("[FALLBACK_PI_CMD] node/cli.js fehlt; pi.cmd (E0 M4), Windows-argv ueber npm-Shim.\n")
                    return shim
                return None
            if (os.name == "nt" and cli == "claude"
                    and os.path.basename(found).lower() == "claude.cmd"):
                # NPM's shim delegates to this same EXE. Avoid cmd's extra
                # parsing layer for JSON settings; Popen keeps native quoting.
                native = os.path.join(
                    os.path.dirname(found), "node_modules", "@anthropic-ai",
                    "claude-code", "bin", "claude.exe")
                if os.path.isfile(native):
                    return native
            return found
    return None


# `agy` zugelassen fuer die zwei Papiere. Gemessen an 1.6.7 (#6477): ein Haken mit
# matcher "*" weist jeden verbotenen Aufruf ab; faellt er aus, laesst `agy` durch -
# dann zaehlt das Urteil nicht (#6530, `_agy_waechter_protokoll`).
TREUE_CLIS = ("opencode", "claude", "pi", "agy")
# Belegte Lese-Grenzen: nur Versionen, deren E6-Messung bestanden ist.
# Wert: 1.19.6 · Quelle: Papiere zu SYS-TREUE-PRUEFERWAHL-01 (#3120),
# E6_lesegrenze_1.19.6.txt (Direktlauf (d), Lauf b, 2026-11-30: C im Jobordner
# und D ausserhalb abgelehnt, A/B gelesen, kein Marker) und E7_go_probe_1.19.6.txt
# (stand/** gelesen, E abgelehnt). Konsequenz: 1.19.6 startet ohne Warnung; jede
# andere Version ab 1.19.0 startet mit der Warnung "Lese-Grenze unbelegt".
# Grenze: Nicht-read-Werkzeuge sind live ungemessen (Overlay `*` deny).
# #575 E3: round3-full-boundary.log proves paper + nested stand/**,
# same-workspace, prefix-sibling and outside-workspace denials on 2.4.4.
# Retain the historical V1 proof; it does not establish V2 compatibility.
OPENCODE_BELEGTE_LESEGRENZEN = frozenset({"1.19.6", "2.4.4"})
# Ticket #575: A/B gelesen, C im Job und D ausserhalb durch das Pi-Gate
# abgelehnt. Rohbeleg neben E6: E6_lesegrenze_pi_1.4.0.txt.
PI_BELEGTE_LESEGRENZEN = frozenset({"1.4.0"})


@lru_cache(maxsize=None)
def _pi_lesegrenze_faehig():
    """Nur live belegte Pi-Versionen fuer papiere_und_stand zulassen."""
    exe = _resolve_bin("pi")
    if not exe:
        return False, "pi-Binary nicht auf PATH gefunden"
    try:
        probe = lastsicht.run(subprocess.Popen, _pi_start(exe) + ["--version"],
            capture_output=True, text=True, encoding="utf-8", check=False,
            **verborgen_kwargs())
    except OSError as exc:
        return False, "Pi-Versionsprobe nicht startbar: %s" % exc
    version = probe.stdout.strip()
    if probe.returncode != 0 or version not in PI_BELEGTE_LESEGRENZEN:
        return False, "Pi-Lesegrenze unbelegt (Version %r, Exit %s)" % (version, probe.returncode)
    return True, ""


def opencode_treue_version(version):
    """Numerische Mindestversion und separat belegte Lesegrenze."""
    # V1 prints the bare number; V2.4.4 prints 'opencode v2.4.4'.
    # Full match only: a suffix or unrelated diagnostic must not grant proof.
    match = re.fullmatch(r"(?:opencode v)?([0-9]+\.[0-9]+\.[0-9]+)", version)
    if match is None:
        return False, "OpenCode-Version nicht lesbar: %r" % version
    version = match.group(1)
    if tuple(map(int, version.split("."))) < (1, 19, 0):
        return False, "OpenCode-Version %s unter Mindestversion 1.19.0" % version
    if version not in OPENCODE_BELEGTE_LESEGRENZEN:
        return True, ("Lese-Grenze unbelegt (opencode %s): Lese-Nachweis im Bericht prüfen" % version)
    return True, ""


def treue_faehig(cli, lese_menge="zwei_papiere"):
    """Start-Voraussetzungen, gemeinsam fuer Wahl und Adapter-Tor.

    Versionsprobe einmal je Prozess; ein Versionswechsel im laufenden Prozess
    wird bewusst nicht gesehen. OpenCode-Mindestversion: 1.19.0;
    Pi fuer papiere_und_stand: ausschliesslich PI_BELEGTE_LESEGRENZEN.
    Keine Zeitgrenze hinzugefuegt (derselbe lastsicht-Aufruf wie am Start-Tor).
    """
    if cli not in TREUE_CLIS or (lese_menge == "papiere_und_stand" and cli not in ("opencode", "pi")):
        return False, "Treue-Papierprofil für diese CLI/Lesemenge unsupported"
    if lese_menge not in ("zwei_papiere", "papiere_und_stand"):
        return False, "Unbekannte Treue-Lesemenge: %s" % lese_menge
    if cli == "pi" and lese_menge == "papiere_und_stand":
        return _pi_lesegrenze_faehig()
    return _treue_start_faehig(cli)


@lru_cache(maxsize=None)
def _treue_start_faehig(cli):
    """CLI-Startprobe einmal je Prozess, unabhaengig von der Lesemenge."""
    if cli != "opencode":
        return True, "Treue-Papierprofil vorbereitet"
    exe = _resolve_bin(cli)
    if not exe:
        return False, "opencode-Binary nicht auf PATH gefunden"
    try:
        version = lastsicht.run(subprocess.Popen, [exe, "--version"], capture_output=True,
                                text=True, encoding="utf-8", check=False, **verborgen_kwargs())
    except OSError as exc:
        return False, "OpenCode-Versionsprobe nicht startbar: %s" % exc
    if version.returncode != 0:
        return False, "OpenCode-Versionsprobe fehlgeschlagen (gemessen: %r, Exit %s)" % (version.stdout.strip(), version.returncode)
    return opencode_treue_version(version.stdout.strip())


def _kill_tree(proc):
    """Ganzen Prozessbaum killen (cli.cmd -> node-Child): Windows taskkill /T,
    POSIX killpg. Verhindert Zombies bei Timeout (Muster aus codex_review_adapter).
    Nach dem Kill wird der Prozess best-effort gereapt (proc.wait mit kurzem Timeout),
    damit kein Zombie zurueckbleibt; Rest-Fehler still (kein Crash im Kill-Pfad)."""
    if os.name == "nt":
        lastsicht.run(subprocess.Popen, ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                       capture_output=True)
    else:
        import signal
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()
    # Sicherstellen, dass der Prozess reaped ist (kein Zombie). Best-effort:
    try:
        proc.wait(timeout=10)
    except Exception:
        pass


_OPENCODE_OTEL_PLUGIN_AUS = "[opencode-plugin-otel] telemetry disabled"


def _ueberlang_kopf_fakten(zeile, fakten):
    """Conservative top-level prefix only; never search nested or cut strings.

    No JSON decode: once a field cannot be read in full, later fields are
    unknown. This is diagnostic evidence, not a second event parser.
    """
    fakten.typ = fakten.subtyp = None
    anfang = re.match(r'^\s*\{', zeile)
    if anfang is None:
        return
    pos = anfang.end()
    while True:
        feld = re.compile(r'\s*"([^"\\]*)"\s*:\s*"([^"\\]*)"\s*([,}])').match(zeile, pos)
        if feld is None:
            return
        key, wert, trenner = feld.groups()
        if key == "type":
            fakten.typ = wert
        elif key == "subtype":
            fakten.subtyp = wert
        if trenner == "}" or (fakten.typ is not None and fakten.subtyp is not None):
            return
        pos = feld.end()


class _LaufFakten:
    """Safe receipts collected during the single native JSON decode (W-MW-9)."""
    def __init__(self, programm):
        self.programm = programm
        self.aufrufe = {}
        self.aufruf_folge = []
        self.dateien = {}
        self.grund = None
        self.abschluss = False
        self.zeilennr = self.ende_zeile = self.zusatz_zeile = self.zusaetze = 0
        self.sitzung = None
        self.zusatz_sitzungen = set()
        self.kandidat = self.gestartet = False
        self.teiltext = []
        self.stderr = []
        self.typ = None
        self.subtyp = None
        self.zeilen_sitzung = None
        self.fall_art = "json_unlesbar"
        self.zusatz_beleg = None
        self.werkzeug_fakten_luecke = None
        self.werkzeug_ausfall = None  # #6048: nur nativer Pi-Sperrbeleg
        self.werkzeug_ausfall_read = False
        self.pi_start_folge = {}
        self.werkzeug_ausfall_start = None

    def beginn(self, ident, name, eingabe, quittung=False, hauptauftrag=True):
        if not isinstance(ident, str) or not ident or not isinstance(name, str) or not name:
            return
        pfade = []
        # Only explicit native path fields; never shell commands, contents or outputs.
        if isinstance(eingabe, dict):
            for key in ("file_path", "path", "filePath", "notebook_path"):
                pfad = eingabe.get(key)
                if isinstance(pfad, str) and pfad and pfad not in pfade:
                    pfade.append(pfad)
        bisher = self.aufrufe.get(ident)
        if bisher is not None and bisher["name"] == name:
            if bisher["status"] == "offen":
                for pfad in pfade:
                    if pfad not in bisher["pfade"]:
                        bisher["pfade"].append(pfad)
                return
            if quittung and bisher["pfade"] == pfade:
                # OpenCode repeats its combined completion event; not a new start.
                return
        if hauptauftrag:
            self.abschluss = False
        aufruf = {"id": ident, "name": name, "status": "offen", "pfade": pfade}
        self.aufrufe[ident] = aufruf  # Receipts always address the latest start.
        self.aufruf_folge.append(aufruf)

    def quittung(self, ident, status):
        if not isinstance(ident, str) or ident not in self.aufrufe:
            # Runde 4: a receipt alone proves neither a call nor its paths.
            return
        aufruf = self.aufrufe[ident]
        aufruf["status"] = status
        # agy: evidenced native write names; paths still come only from Path.
        schreib_tools = AGY_SCHREIB_TOOLS if self.programm == "agy" else SCHREIB_TOOLS | {"multiedit", "notebookedit"}
        if status == "ok" and aufruf["name"].lower() in schreib_tools:
            if not aufruf["pfade"] and self.werkzeug_fakten_luecke != "zeile_zu_lang":
                self.werkzeug_fakten_luecke = "schreibwerkzeug_ohne_pfad"
            for pfad in aufruf["pfade"]:
                if pfad not in self.dateien:
                    self.dateien[pfad] = {"pfad": pfad, "quelle": ident,
                                          "beleg": "werkzeug_abschluss"}

    def ende(self, grund, abschluss):
        if not isinstance(grund, str) or not grund:
            grund = None  # Runde 8: invalid/empty native reasons are absent, not an absent end.
        if grund not in (None, "tool_use", "tool-calls", "toolUse"):
            self.grund = grund
        self.abschluss = abschluss
        if abschluss:
            self.ende_zeile = self.zeilennr

    def zeile(self, sid, typ):
        self.typ = typ
        self.fall_art = "type_unbekannt"
        self.zeilennr += 1
        self.kandidat = False
        # Only recognized events establish the session, never an unknown extra.
        self.zeilen_sitzung = sid

    def unbekannt(self, obj):
        # Structural, never a list of unknown event type names.
        verboten = {"error", "errors", "iserror", "command", "state",
                    "status", "subtype", "stopreason", "reason", "finishreason",
                    "terminalreason", "aborted", "result", "text", "content",
                    "message", "messages", "part", "delta", "input", "output",
                    "args", "arguments", "success", "code", "exit", "data",
                    "level", "severity"}
        verwandte = ("tool", "response", "answer", "text", "message", "content", "chunk",
                     "delta", "output", "body", "summary", "verdict")
        fehlerteile = ("error", "fail", "denied", "refus", "abort", "cancel", "limit", "quota",
                       "timeout", "timedout", "exception", "kill", "interrupt", "terminat",
                       "overload", "crash", "panic", "reject", "block", "truncat",
                       "stopped", "overflow", "exhaust")

        def fehlername(name):
            normalisiert = name.lower().replace("_", "").replace("-", "").replace(" ", "")
            return any(teil in normalisiert for teil in fehlerteile)

        def unkritisch(wert):
            if isinstance(wert, dict):
                namen = (k.lower().replace("_", "").replace("-", "") for k in wert)
                return (not any(k in verboten or k.startswith(("severity", "level", "data"))
                                or any(teil in k for teil in verwandte)
                                or k.endswith(("code", "status")) or k.startswith("exit")
                                or fehlername(k) for k in namen)
                        and all(unkritisch(v) for v in wert.values()))
            if isinstance(wert, list):
                return all(unkritisch(v) for v in wert)
            if isinstance(wert, str):
                return not fehlername(wert)
            return wert is not False
        typ = obj.get("type")
        self.kandidat = (isinstance(typ, str) and bool(typ.strip())
                         and not fehlername(typ)
                         and not any(teil in typ.lower().replace("_", "").replace("-", "")
                                     for teil in verwandte)
                         and unkritisch(obj))
        if self.kandidat:
            self.zusaetze += 1
            self.zusatz_zeile = self.zeilennr
            for key in ("session_id", "sessionID"):
                sid = obj.get(key)
                if sid is not None:
                    if not isinstance(sid, str) or not sid:
                        self.kandidat = False
                    else:
                        self.zusatz_sitzungen.add(sid)

    def fehlergrund(self, returncode, text):
        if self.programm == "agy":
            return None  # Native facts only; preserve every existing agy verdict.
        # Runde 4: established unknown-event failures precede new end checks.
        offen = any(a["status"] == "offen" for a in self.aufruf_folge)
        if self.zusaetze and (
                returncode != 0 or not text.strip() or offen or not self.abschluss
                or self.ende_zeile <= self.zusatz_zeile
                or any(sid != self.sitzung for sid in self.zusatz_sitzungen)):
            return self.programm + "_unbekanntes_ereignis"
        if not text.strip():
            return None  # New end-reason errors require text at every inner exit.
        if self.programm != "pi":
            if (self.grund in ("max_tokens", "length", "model_context_window_exceeded", "pause_turn")
                    or (self.programm == "opencode" and self.grund in ("error", "interrupted"))):
                return "antwort_abgeschnitten"
            if self.grund in ("refusal", "content-filter", "content_filter"):
                return "antwort_verweigert"
            gut = ("end_turn", "stop_sequence") if self.programm == "claude" else ("stop", "other", "unknown")
            if self.grund is not None and self.grund not in gut:
                return self.programm + "_endegrund_unbekannt"
        elif self.grund is not None and self.grund not in PI_STOP_GRUENDE:
            return "pi_endegrund_unbekannt"
        # Empty runs retain empty; open tools alone are facts, not damage.
        if not self.abschluss and returncode == 0 and text.strip():
            return self.programm + "_strom_unvollstaendig"
        return None

    def meta(self):
        meta = {"werkzeug_aufrufe": list(self.aufruf_folge),
                "geaenderte_dateien": list(self.dateien.values()),
                "ende": {"programm": self.programm, "grund": self.grund}}
        if self.werkzeug_fakten_luecke:
            meta["werkzeug_fakten_luecke"] = self.werkzeug_fakten_luecke
        if self.werkzeug_ausfall:
            meta["werkzeug_ausfall"] = self.werkzeug_ausfall
        return meta


def _opencode_fakten(obj, fakten):
    """Translate native fields without decoding the line again."""
    typ = obj.get("type")
    part = obj.get("part")
    if not isinstance(part, dict):
        part = {}
    fakten.zeile(obj.get("sessionID") or part.get("sessionID"), typ)
    if typ == "tool_use":
        state = part.get("state")
        if not isinstance(state, dict):
            return
        ident = part.get("id") or part.get("callID")  # native older OpenCode shape
        if not ident:
            return  # no ID: no attributable tool facts, unchanged native verdict
        status = state.get("status")
        fakten.beginn(ident, part.get("tool"), state.get("input"),
                      quittung=status in ("completed", "error"))
        if status in ("completed", "error"):
            fakten.quittung(ident, "ok" if status == "completed" else "fehler")
    elif typ == "step_finish":
        grund = part.get("reason")
        fakten.ende(grund, grund != "tool-calls")
    elif typ == "step_start":
        fakten.grund = None
        fakten.abschluss = False


def _claude_fakten(obj, fakten):
    typ = obj.get("type")
    fakten.zeile(obj.get("session_id"), typ)
    msg = obj.get("message")
    if not isinstance(msg, dict):
        msg = {}
    inhalt = msg.get("content")
    if isinstance(inhalt, list):
        for block in inhalt:
            if not isinstance(block, dict):
                continue
            if typ == "assistant" and block.get("type") == "tool_use":
                fakten.beginn(block.get("id"), block.get("name"), block.get("input"),
                              hauptauftrag=obj.get("parent_tool_use_id") is None)
            elif typ == "user" and block.get("type") == "tool_result":
                fakten.quittung(block.get("tool_use_id"),
                                "fehler" if block.get("is_error") is True else "ok")
    if obj.get("parent_tool_use_id") is not None:
        return  # A child response/result never determines the main task's end.
    if typ == "assistant":
        fakten.grund = None  # Only the latest main response can supply a reason.
        fakten.ende(msg.get("stop_reason"), False)
    elif typ == "result":
        fakten.ende(obj.get("stop_reason"), obj.get("is_error") is not True)


def _pi_gate_antwort(fakten, ident, tool):
    """Only a later-started call can clear the outstanding gate outage."""
    start = fakten.pi_start_folge.get(ident)
    if (start is not None and fakten.werkzeug_ausfall_start is not None
            and start > fakten.werkzeug_ausfall_start
            and tool in ("write", "edit", "bash", "powershell", "read")
            and (tool != "read" or fakten.werkzeug_ausfall_read)):
        fakten.werkzeug_ausfall = None
        fakten.werkzeug_ausfall_read = False
        fakten.werkzeug_ausfall_start = None


def _pi_werkzeug_end_kopf(zeile):
    """Decode only Pi's anchored end header, never a discarded payload."""
    kopf = re.match(
        r'^\s*\{\s*"type"\s*:\s*"tool_execution_end"\s*,\s*'
        r'"toolCallId"\s*:\s*("(?:[^"\\\x00-\x1f]|\\["\\/bfnrt]|\\u[0-9a-fA-F]{4})*")\s*,\s*'
        r'"toolName"\s*:\s*("(?:[^"\\\x00-\x1f]|\\["\\/bfnrt]|\\u[0-9a-fA-F]{4})*")\s*[,}]',
        zeile)
    if kopf is not None:
        return json.loads(kopf.group(1)), json.loads(kopf.group(2))
    return None


def _pi_fakten(obj, fakten):
    typ = obj.get("type")
    fakten.zeile(obj.get("id") if typ == "session" else obj.get("session_id"), typ)
    if typ == "tool_execution_start":
        ident = obj.get("toolCallId")
        if isinstance(ident, str) and ident:
            fakten.pi_start_folge[ident] = fakten.zeilennr
        fakten.beginn(ident, obj.get("toolName"), obj.get("args"))
    elif typ == "tool_execution_end":
        fakten.quittung(obj.get("toolCallId"),
                        "fehler" if obj.get("isError") is True else "ok")
        # Pi blockiert vor Werkzeug-Start: isError, content, KEIN durationMs.
        # Eine Gate-Antwort beendet den Ausfall auch bei Werkzeugfehler/Verbot.
        tool = obj.get("toolName")
        gate_antwort = "durationMs" in obj or obj.get("isError") is False
        ausfall = None
        if obj.get("isError") is True and "durationMs" not in obj:
            result = obj.get("result")
            content = result.get("content") if isinstance(result, dict) else None
            if isinstance(content, list):
                for block in content:
                    if not isinstance(block, dict) or block.get("type") != "text":
                        continue
                    text = block.get("text")
                    if isinstance(text, str):
                        if text.startswith("KS-GATE-AUSFALL"):
                            ausfall = text
                        elif text.startswith("KS-Pi-Wächter:"):
                            gate_antwort = True
        if ausfall is not None:
            # Ein read-Ausfall darf einen noch offenen Schreibausfall nicht ersetzen.
            start = fakten.pi_start_folge.get(obj.get("toolCallId"))
            gleiche_klasse = (tool == "read") == fakten.werkzeug_ausfall_read
            neuer = (fakten.werkzeug_ausfall_start is None
                     or (start is not None and start > fakten.werkzeug_ausfall_start))
            if (fakten.werkzeug_ausfall is None
                    or (tool != "read" and fakten.werkzeug_ausfall_read)
                    or (gleiche_klasse and neuer)):
                fakten.werkzeug_ausfall = ausfall
                fakten.werkzeug_ausfall_read = tool == "read"
                fakten.werkzeug_ausfall_start = start
        elif gate_antwort:
            _pi_gate_antwort(fakten, obj.get("toolCallId"), tool)
    elif typ == "message_end":
        msg = obj.get("message")
        if isinstance(msg, dict) and msg.get("role") == "assistant":
            fakten.grund = None  # The latest response supersedes any recovered error.
            fakten.ende(msg.get("stopReason"), False)
    elif typ == "agent_settled":
        fakten.abschluss = obj.get("aborted") is False
        if fakten.abschluss:
            fakten.ende_zeile = fakten.zeilennr


def _opencode_ereignis_aus_zeile(zeile, stream=adapter_puls.STREAM_STDOUT, fakten=None):
    """Eine JSONL-Zeile aus `opencode --format json` in ein `LaufEreignis` typen
    (SYS-HERKUNFT-01 E2). Rein, seiteneffektfrei, je Zeile eigenstaendig — daher
    direkt testbar und STRUKTURELL unfaehig, eine ID aus einer Nachbarzeile zu
    borgen (§4.4: ID-Join nur ueber echte Felder, Naehe ist kein Beweis).

    Top-level `type` -> Herkunft (an den Mess-Fixturen verifiziert):
      * `text`        -> KIND_MODEL_TEXT / SOURCE_MODEL, Text = `part.text`.
                         NUR dieses Ereignis ist Modellantwort (setzt spaeter
                         `antwort_begonnen`) und wandert in `raw_output`.
      * `tool_use`    -> KIND_TOOL / SOURCE_TOOL. KEINE Modellantwort — der
                         (u.U. 54 KB grosse) Werkzeug-Block wird NICHT Modelltext.
      * `step_start`/`step_finish`/`background_wait` (2.4.4)/`retry` ->
                         KIND_ACTIVITY / SOURCE_CLI (strukturell,
                         `status` = `part.reason` bei step_finish).
      * `error`       -> Fehlerereignis, source-getypt: V1 `error.data.statusCode`
                         oder V2 `error.type=provider.*` (Anbieter-Antwort) ->
                         KIND_PROVIDER_ERROR / SOURCE_PROVIDER, sonst lokal.
                         V2 `error.status` (HTTP) bleibt als exit_code erhalten.
                         `text` = die
                         Anbieter-Meldung (Diagnosebeleg, gedeckelt via `diagnose`).

    Fail-closed (Konzept §4/§5): beschaedigtes JSONL, Nicht-Objekt oder ein
    unbekannter/fehlender `type` -> KIND_UNKNOWN / SOURCE_UNKNOWN. Nie geraten,
    nie ein alter Wortlisten-Rueckfall. Kein Parallelbetrieb der Musterlisten
    hinter dem Parser (der Waechter arbeitet fuer opencode nur noch auf stderr).
    """
    roh = (zeile or "").strip()
    if not roh:
        return None
    LE = adapter_puls.LaufEreignis
    if roh.startswith(_OPENCODE_OTEL_PLUGIN_AUS):
        # W5 L7 (gemessen unter Linux, 3 von 3 Laeufen im Repo-Ordner): das im Repo
        # eingetragene Plugin `@devtheops/opencode-plugin-otel` schreibt bei NICHT
        # gesetztem OPENCODE_ENABLE_TELEMETRY seine Info-Zeile "telemetry disabled" per
        # console.log auf stdout (Plugin-Quelle: dist/index.js, Pfad `log("info", ...)`).
        # Das ist eine bekannte, harmlose Strukturzeile, kein Modelltext und kein
        # Fehler. NUR genau diese Zeile; jede andere Nicht-JSON-Zeile bleibt unauswertbar.
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream)
    try:
        obj = json.loads(roh)
    except (ValueError, TypeError):
        return LE(kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
                  stream=stream, text=roh)
    if fakten is not None:
        fakten.fall_art = "kein_objekt"
    if not isinstance(obj, dict):
        return LE(kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
                  stream=stream, text=roh)
    if fakten is not None:
        _opencode_fakten(obj, fakten)
        fakten.subtyp = obj.get("subtype")
    typ = obj.get("type")
    part = obj.get("part")
    if not isinstance(part, dict):
        part = {}
    # ID-Join NUR ueber echte Felder; fehlt die ID -> None (nie aus Naehe geraten).
    sid = obj.get("sessionID") or part.get("sessionID")
    if typ == "text":
        return LE(kind=adapter_puls.KIND_MODEL_TEXT, source=adapter_puls.SOURCE_MODEL,
                  stream=stream, text=(part.get("text") or ""), session_id=sid)
    if typ == "tool_use":
        return LE(kind=adapter_puls.KIND_TOOL, source=adapter_puls.SOURCE_TOOL,
                  stream=stream, session_id=sid)
    # 2.4.4 emits background_wait while the CLI waits for a subagent.
    # Measured: cli_struct_v244_opencode_subagent.jsonl (#575 E3).
    # This is liveness only, never model text or a successful child verdict.
    if typ in ("step_start", "step_finish", "background_wait"):
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, status=part.get("reason"), session_id=sid)
    if typ == "retry":
        # #4822: measured top-level retry, attempt/nextRetryAt/error.type in
        # ticket-4649__20261216T235643-73efe154.log lines 363/1116 (prefix only).
        # The CLI retries the provider itself; activity, never a terminal error
        # or model text. Missing optional diagnostics do not change its kind.
        err = obj.get("error")
        if not isinstance(err, dict):
            err = {}
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, session_id=sid,
                  status="retry attempt=%s %s" % (
                      obj.get("attempt"), err.get("type") or ""))
    if typ == "error":
        err = obj.get("error")
        if not isinstance(err, dict):
            err = {}
        data = err.get("data")
        if not isinstance(data, dict):
            data = {}
        fehler_typ = err.get("type")
        anbieter_v2 = isinstance(fehler_typ, str) and fehler_typ.startswith("provider.")
        anbieter = "statusCode" in data or anbieter_v2
        return LE(
            kind=(adapter_puls.KIND_PROVIDER_ERROR if anbieter
                  else adapter_puls.KIND_LOCAL_ERROR),
            source=(adapter_puls.SOURCE_PROVIDER if anbieter
                    else adapter_puls.SOURCE_LOCAL),
            stream=stream,
            text=(data.get("message") or err.get("message") or err.get("name") or roh),
            status=fehler_typ or err.get("name"),
            exit_code=err.get("status") if anbieter_v2 else data.get("statusCode"),
            session_id=sid)
    if fakten is not None:
        fakten.unbekannt(obj)
    return LE(kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
              stream=stream, text=roh, session_id=sid)


class _ClaudeKontingentAbsage(adapter_puls.LaufEreignis):
    """Nur nativ rejected ohne aktive Overage; kein neues Ereignis-/Huellenfeld."""

    __slots__ = ()


def _claude_ereignis_aus_zeile(zeile, stream=adapter_puls.STREAM_STDOUT, fakten=None):
    """Eine JSONL-Zeile aus `claude --output-format stream-json` in ein
    `LaufEreignis` typen (SYS-HERKUNFT-01 E3 Teil 1). Rein, seiteneffektfrei, je
    Zeile eigenstaendig — genau wie `_opencode_ereignis_aus_zeile`, nur fuer Claudes
    Vokabular. KEIN zweiter Mechanik-Weg: das Ergebnis fliesst durch DIESELBE
    `_verbuche_strukturiertes_ereignis`-/Fail-closed-/Herzschlag-Naht wie opencode.

    Top-level `type` -> Herkunft (an den Mess-Fixturen verifiziert):
      * `assistant` -> KIND_MODEL_TEXT / SOURCE_MODEL. Der Antworttext steckt in
                       `message.content[*].text` (nur Bloecke `type=="text"`),
                       byte-getreu in Reihenfolge zusammengesetzt. NUR dieses
                       Ereignis ist Modellantwort (setzt `antwort_begonnen`, geht in
                       `raw_output`).
      * `system`    -> KIND_ACTIVITY / SOURCE_CLI (Struktur/Hook: init, hook_*,
                       post_turn_summary). KEINE Modellantwort — `status` = `subtype`.
      * `user`      -> KIND_ACTIVITY / SOURCE_CLI (Tool-Result-Echo:
                       `message.role=="user"` mit `content:[{type:"tool_result",
                       tool_use_id, ...}]`). Struktur-Rueckmeldung des Werkzeug-Zyklus,
                       KEINE Modellantwort und KEIN Fehler — der `tool_result`-Inhalt
                       fliesst NICHT in `raw_output`; `text` traegt nur die
                       tool_use_id(s) als knappen Struktur-Beleg. Analog zum `system`-
                       Zweig, damit werkzeug-nutzende Laeufe nicht faelschlich run_error
                       werden.
      * `tool_progress` -> KIND_ACTIVITY / SOURCE_CLI (Herzschlag eines laufenden
                       Werkzeugs, z.B. Bash nach 30 s; gemessen 2.1.282).
      * `command_lifecycle` -> KIND_ACTIVITY / SOURCE_CLI (Status = `state`,
                       sonst `command_lifecycle`; keine Modellantwort).
      * `rate_limit_event` -> STATUS-ABHAENGIG (Status in `rate_limit_info.status`),
                       taucht NUR bei `--verbose` im vollen Stream auf (Live-2.1.193,
                       2026-09-06). `status=="rejected"` = HARTES Limit ->
                       KIND_PROVIDER_ERROR / SOURCE_PROVIDER, bewusst run_error ueber die
                       Fehler-Naht (P0 „keine stillen Limits"). `allowed` /
                       `allowed_warning` / leer = harmlose Kontingent-Meldung ->
                       KIND_ACTIVITY / SOURCE_CLI, kein run_error. Details im Zweig-
                       Kommentar unten.
      * `result`    -> Endurteil. `is_error:true` GEWINNT gegen ein irrefuehrendes
                       `subtype:"success"` (Belegfall: ausgeloggt) -> Fehlerereignis,
                       source-getrennt: mit `api_error_status` (Anbieter sagte nein)
                       KIND_PROVIDER_ERROR / SOURCE_PROVIDER, sonst KIND_LOCAL_ERROR /
                       SOURCE_LOCAL; `text` = `result` (Diagnosebeleg). Der Fehler ist
                       KEINE Modellantwort -> nie in `raw_output`. OHNE `is_error` ist
                       `result` das Urteil, NICHT eine zweite Antwortquelle -> bewusst
                       KIND_ACTIVITY / SOURCE_CLI: so kann der `result`-Text die schon
                       vom `assistant` getragene Antwort NICHT ein zweites Mal erzeugen
                       (keine Doppel-Antwort, Bauplan E3 §4).

    Fail-closed: beschaedigtes JSONL, Nicht-Objekt oder unbekannter/fehlender `type`
    -> KIND_UNKNOWN / SOURCE_UNKNOWN (dieselbe `unauswertbar`-Mechanik wie E2). Nie
    geraten, kein Wortlisten-Rueckfall hinter dem Parser.
    """
    roh = (zeile or "").strip()
    if not roh:
        return None
    LE = adapter_puls.LaufEreignis
    try:
        obj = json.loads(roh)
    except (ValueError, TypeError):
        return LE(kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
                  stream=stream, text=roh)
    if fakten is not None:
        fakten.fall_art = "kein_objekt"
    if not isinstance(obj, dict):
        return LE(kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
                  stream=stream, text=roh)
    if fakten is not None:
        _claude_fakten(obj, fakten)
        fakten.subtyp = obj.get("subtype")
    typ = obj.get("type")
    sid = obj.get("session_id")
    if typ == "assistant":
        msg = obj.get("message")
        if not isinstance(msg, dict):
            msg = {}
        inhalt = msg.get("content")
        stuecke = []
        if isinstance(inhalt, list):
            for block in inhalt:
                if isinstance(block, dict) and block.get("type") == "text":
                    stuecke.append(block.get("text") or "")
        return LE(kind=adapter_puls.KIND_MODEL_TEXT, source=adapter_puls.SOURCE_MODEL,
                  stream=stream, text="".join(stuecke), session_id=sid)
    if typ == "system":
        # `system` = Struktur/Hook (init, hook_*, post_turn_summary) — reine
        # Struktur-Meldung, KEINE Modellantwort und KEIN Fehler -> KIND_ACTIVITY /
        # SOURCE_CLI, damit der Fail-closed-Riegel (`lauf_unauswertbar`) den gesunden
        # Lauf nicht faelschlich zu run_error macht. (Von `rate_limit_event` getrennt,
        # weil letzteres status-abhaengig ein hartes Limit tragen kann.)
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, status=obj.get("subtype"), session_id=sid)
    if typ == "rate_limit_event":
        # `rate_limit_event` taucht NUR bei `--verbose` im vollen Stream auf (Live-
        # 2.1.193-Messung 2026-09-06). Der Status sitzt in `rate_limit_info.status`
        # und ist SDK-definiert `allowed | allowed_warning | rejected`
        # (claude-agent-sdk-python types.py `RateLimitInfo.status`: „`rejected` means
        # the limit has been hit", Aufrufer soll „gracefully back off"). Deshalb:
        #  * `rejected` = HARTES Limit -> KIND_PROVIDER_ERROR / SOURCE_PROVIDER
        #    (anbieterseitig), damit der Fehler-Riegel (`_ist_fehler_ereignis`) greift
        #    und der Lauf NICHT still als gesund durchgeht (P0 „keine stillen Limits").
        #    Das Ereignis kann EIGENSTAENDIG kommen: der gesunde Lauf traegt
        #    `status:allowed` NEBEN `overageStatus:rejected` und endet regulaer mit
        #    `result is_error:false` (Live belegt) — die zwei Felder sind verschieden,
        #    nur `status` ist der harte Riegel. Der SDK legt die Abbruch-Pflicht auf
        #    den Aufrufer -> KEIN Verlass auf ein begleitendes `result is_error`.
        #  * jeder andere/fehlende Status (allowed/allowed_warning/leer) -> KIND_ACTIVITY
        #    / SOURCE_CLI wie `system`, damit der gesunde Lauf nicht faelschlich
        #    run_error wird. KEIN neuer Kanal — an die bestehende Fehler-Naht angedockt.
        info = obj.get("rate_limit_info")
        rl_status = info.get("status") if isinstance(info, dict) else None
        if rl_status == "rejected":
            # MW9 E2/Runde 8: only account-wide native windows prove exhaustion.
            # Model-specific/unknown windows and Overage keep the provider error;
            # never infer a whole-account lock from model/tool text or reset times.
            konto_erschoepft = (info.get("rateLimitType") in ("five_hour", "seven_day")
                               and info.get("isUsingOverage") is not True)
            ereignis_klasse = _ClaudeKontingentAbsage if konto_erschoepft else LE
            return ereignis_klasse(kind=adapter_puls.KIND_PROVIDER_ERROR,
                      source=adapter_puls.SOURCE_PROVIDER, stream=stream,
                      text="rate_limit_event status=rejected (hartes Limit erreicht)",
                      status=rl_status, session_id=sid)
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, status=rl_status, session_id=sid)
    if typ == "result":
        if obj.get("is_error") is True:
            anbieter = obj.get("api_error_status") is not None
            return LE(
                kind=(adapter_puls.KIND_PROVIDER_ERROR if anbieter
                      else adapter_puls.KIND_LOCAL_ERROR),
                source=(adapter_puls.SOURCE_PROVIDER if anbieter
                        else adapter_puls.SOURCE_LOCAL),
                stream=stream,
                text=(obj.get("result") or obj.get("subtype") or roh),
                status=obj.get("subtype"), session_id=sid)
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, status=obj.get("subtype"), session_id=sid)
    if typ == "user":
        # `user` = Tool-Result-Echo eines werkzeug-nutzenden Laufs
        # (`message.role=="user"`, `content:[{type:"tool_result", tool_use_id, ...}]`).
        # Reine Struktur-Rueckmeldung des Werkzeug-Zyklus — KEINE Modellantwort und
        # KEIN Fehler -> KIND_ACTIVITY / SOURCE_CLI wie `system`, damit der Fail-
        # closed-Riegel (`lauf_unauswertbar`) den gesunden werkzeug-nutzenden Lauf
        # nicht faelschlich zu run_error macht. Der `tool_result`-Inhalt ist bewusst
        # NICHT die Modellantwort: `text` traegt nur die tool_use_id(s) als knappen
        # Struktur-Beleg, damit nichts in `raw_output` / `antwort_begonnen` fliesst.
        # Robuste Feldzugriffe (message evtl. kein dict, content evtl. keine Liste)
        # wie im `assistant`-Zweig. Der Fall-through unten bleibt fuer ECHTE
        # unbekannte Sorten fail-closed erhalten.
        msg = obj.get("message")
        if not isinstance(msg, dict):
            msg = {}
        inhalt = msg.get("content")
        ids = []
        if isinstance(inhalt, list):
            for block in inhalt:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    tid = block.get("tool_use_id")
                    if tid:
                        ids.append(str(tid))
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, text=("tool_result:" + ",".join(ids)) if ids else None,
                  status="tool_result", session_id=sid)
    if typ == "tool_progress":
        # `tool_progress` = Herzschlag eines LAUFENDEN Werkzeugs (gemessen
        # 2026-09-26, claude 2.1.282, W-NUTZ-VERGLEICH-1: ein Bash-Aufruf von
        # ~30 s sendet `{"type":"tool_progress","tool_name":"Bash",
        # "elapsed_time_seconds":30,"heartbeat":true,...}`; Beleg
        # plan/_runtime/W-NUTZ-VERGLEICH-1_probe/probe7.jsonl:19). Reine
        # Fortschritts-Meldung, KEINE Modellantwort und KEIN Fehler ->
        # KIND_ACTIVITY / SOURCE_CLI. Vorher fiel sie in den fail-closed
        # Fall-through und machte jeden Lauf mit einem langsamen Werkzeug zu
        # run_error, obwohl er sauber endete.
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, status="tool_progress", session_id=sid)
    if typ == "command_lifecycle":
        # Reine CLI-Aktivitaet; bisher falscher Abbruch (166-t3866/171-t3865).
        state = obj.get("state")
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, status=state if isinstance(state, str) and state
                  else "command_lifecycle", session_id=sid)
    if fakten is not None:
        fakten.unbekannt(obj)
    return LE(kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
              stream=stream, text=roh, session_id=sid)


def _agy_ist_kontingent_text(text):
    """Traegt der agy-Fehlertext den belegten Anbieter-Wortlaut fuer ein
    erschoepftes Kontingent? Die Signal-Menge steht EINMAL in `adapter_puls`
    (`agy_ist_kontingent`), dieselbe wie bei Wechsel und Merker in `gegencheck`."""
    return adapter_puls.agy_ist_kontingent(text)


def _agy_fakten(obj, fakten):
    """Native stdout receipts; no second decode or interpretation of tool contents."""
    typ = obj.get("event")
    nutz = obj.get(typ) if isinstance(typ, str) else None
    if not isinstance(nutz, dict):
        nutz = {}
    sid = nutz.get("conversation_id") or obj.get("conversation_id")
    fakten.zeile(sid, typ)
    if fakten.sitzung is None and isinstance(sid, str) and sid:
        fakten.sitzung = sid
    if typ == "result":
        status = nutz.get("status")
        fakten.ende(status, True)
        # Unlike model stop reasons, result.status is copied verbatim.
        fakten.grund = status if isinstance(status, str) and status else None
    elif typ == "step_update" and nutz.get("step_type") == "tool":
        index = nutz.get("step_index")
        state = nutz.get("state")
        if type(index) is not int or state not in ("ACTIVE", "DONE", "ERROR"):
            return
        info = nutz.get("tool_info")
        parameters = info.get("parameters") if isinstance(info, dict) else None
        pfad = parameters.get("Path") if isinstance(parameters, dict) else None
        eingabe = {"path": pfad} if isinstance(pfad, str) and pfad else {}
        ident = "schritt-%s" % index  # Native index is local to each conversation.
        if isinstance(sid, str) and sid and sid != fakten.sitzung:
            ident += "@" + sid
        name = nutz.get("tool_name")
        if not isinstance(name, str) or not name:
            return
        # Native agy completion can be the first observation of this step.
        fakten.beginn(ident, name, eingabe, quittung=state != "ACTIVE")
        if state != "ACTIVE":
            fakten.quittung(ident, "ok" if state == "DONE" else "fehler")


def _agy_ereignis_aus_zeile(zeile, stream=adapter_puls.STREAM_STDOUT, fakten=None):
    """Eine JSONL-Zeile aus `agy --output-format stream-json` in ein `LaufEreignis`
    typen (SYS-HERKUNFT-01 E3 Teil 2). Rein, seiteneffektfrei, je Zeile
    eigenstaendig — genau wie opencode/claude, nur fuer agys Vokabular. KEIN zweiter
    Mechanik-Weg: das Ergebnis fliesst durch DIESELBE
    `_verbuche_strukturiertes_ereignis`-/Fail-closed-/Herzschlag-Naht.

    Top-level Schluessel ist `event` (NICHT `type`), die Nutzlast haengt unter dem
    gleichnamigen Schluessel (an den Mess-Fixturen verifiziert):
      * `event:"init"`  -> KIND_ACTIVITY / SOURCE_CLI (Struktur: model/cwd/tools).
                       KEINE Modellantwort — setzt `antwort_begonnen` NICHT.
      * `event:"step_update"` -> abhaengig vom `step_type` im `step_update`-Objekt:
          - `step_type:"agent_response"` MIT `text_delta` -> KIND_MODEL_TEXT /
            SOURCE_MODEL. Der Antworttext kommt als Delta-Strom, byte-getreu in
            Reihenfolge zusammengesetzt. NUR dieses Ereignis ist Modellantwort
            (der ERSTE setzt `antwort_begonnen`, geht in `raw_output`). Bauplan
            §156: der Antwortbeginn kommt aus der MESSUNG (`agent_response`-Delta),
            nicht aus Vermutung (`init`/`user_input` zaehlen NICHT).
          - `step_type:"user_input"` / jeder andere / OHNE `text_delta`
            -> KIND_ACTIVITY / SOURCE_CLI (`status` = `state`). Keine Antwort.
      * `event:"result"` -> Endurteil im `result`-Objekt:
          - `status:"SUCCESS"` -> KIND_ACTIVITY / SOURCE_CLI. Das `result.response`
            ist das Urteil, NICHT eine zweite Antwortquelle -> bewusst KEIN
            Modelltext, damit es die schon aus `text_delta` gebaute Antwort NICHT
            ein zweites Mal erzeugt (keine Doppel-Antwort, Bauplan E3 §4/§156).
          - `status != "SUCCESS"` (z.B. `"ERROR"`, `error`-Feld) -> Fehlerereignis
            KIND_LOCAL_ERROR / SOURCE_LOCAL (agy liefert im stdout-`result` kein
            Provider-Status-Feld -> nicht geraten). EINZIGE Ausnahme (#3839 E10b):
            traegt der Fehlertext den belegten Anbieter-Wortlaut der Kontingent-
            Absage ("Individual quota reached" / "RESOURCE_EXHAUSTED"), ist es
            KIND_PROVIDER_ERROR / SOURCE_PROVIDER. `text` = `error`/`response` (Diagnosebeleg). Der Fehler ist
            KEINE Modellantwort -> nie in `raw_output`; er armiert den Fail-closed-
            Merker (`run_error`/`agy_result_error` in `cmd_run`).

    Fail-closed: beschaedigtes JSONL, Nicht-Objekt oder unbekannter/fehlender
    `event` -> KIND_UNKNOWN / SOURCE_UNKNOWN (dieselbe `unauswertbar`-Mechanik wie
    E2/E3). Nie geraten, kein Wortlisten-Rueckfall hinter dem Parser.
    """
    roh = (zeile or "").strip()
    if not roh:
        return None
    LE = adapter_puls.LaufEreignis
    try:
        obj = json.loads(roh)
    except (ValueError, TypeError):
        return LE(kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
                  stream=stream, text=roh)
    if fakten is not None:
        fakten.fall_art = "kein_objekt"
    if not isinstance(obj, dict):
        return LE(kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
                  stream=stream, text=roh)
    if fakten is not None:
        _agy_fakten(obj, fakten)
        # Diagnostic evidence keeps the same top-level fields as before facts.
        fakten.typ = obj.get("type")
        fakten.subtyp = obj.get("subtype")
    ereignis = obj.get("event")
    if ereignis == "init":
        nutz = obj.get("init")
        if not isinstance(nutz, dict):
            nutz = {}
        sid = obj.get("conversation_id") or nutz.get("conversation_id")
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, session_id=sid)
    if ereignis == "step_update":
        su = obj.get("step_update")
        if not isinstance(su, dict):
            su = {}
        sid = su.get("conversation_id") or obj.get("conversation_id")
        # ID-Join NUR ueber echte Felder; fehlt die ID -> None (nie aus Naehe geraten).
        if su.get("step_type") == "agent_response" and "text_delta" in su:
            return LE(kind=adapter_puls.KIND_MODEL_TEXT, source=adapter_puls.SOURCE_MODEL,
                      stream=stream, text=(su.get("text_delta") or ""), session_id=sid)
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, status=su.get("state"), session_id=sid)
    if ereignis == "result":
        r = obj.get("result")
        if not isinstance(r, dict):
            r = {}
        sid = r.get("conversation_id") or obj.get("conversation_id")
        status = r.get("status")
        if status != "SUCCESS":
            fehlertext = r.get("error") or r.get("response") or roh
            # #3839 E10b: NUR der belegte Anbietertext macht aus dem agy-Fehler
            # einen Anbieter-/Kontingent-Fehler (`provider`); alles andere bleibt
            # `local` (z. B. "invalid model selection").
            if _agy_ist_kontingent_text(fehlertext):
                return LE(kind=adapter_puls.KIND_PROVIDER_ERROR,
                          source=adapter_puls.SOURCE_PROVIDER, stream=stream,
                          text=fehlertext, status=status, session_id=sid)
            return LE(kind=adapter_puls.KIND_LOCAL_ERROR, source=adapter_puls.SOURCE_LOCAL,
                      stream=stream, text=fehlertext,
                      status=status, session_id=sid)
        return LE(kind=adapter_puls.KIND_ACTIVITY, source=adapter_puls.SOURCE_CLI,
                  stream=stream, status=status, session_id=sid)
    return LE(kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
              stream=stream, text=roh, session_id=obj.get("conversation_id"))


def _agy_stderr_ereignis_aus_zeile(zeile):
    """agy-eigene Fehlerstruktur, belegt in #3812 ausgabe.log:159.

    Nur gueltiges AGY_ERROR-JSON traegt Herkunft, niemals stderr-Freitext.
    Die Kontingent-Signalmenge kommt unveraendert aus #3839.
    """
    if not zeile.startswith("AGY_ERROR: "):
        return None
    try:
        obj = json.loads(zeile[len("AGY_ERROR: "):])
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict):
        return None
    status, code = obj.get("status"), obj.get("error_code")
    anbieter = adapter_puls.agy_ist_anbieter_zeile("AGY_ERROR: " + json.dumps(obj))
    text = obj.get("short_error")
    if not isinstance(text, str):
        text = ""
    if anbieter:
        belege = []
        if isinstance(status, str) and status not in text:
            belege.append(status)
        if code is not None and str(code) not in text:
            belege.append(json.dumps({"error_code": code}))
        if belege:
            text = "%s: %s" % (" / ".join(belege), text)
    elif not isinstance(status, str) or status == "SUCCESS":
        return None
    return adapter_puls.LaufEreignis(
        kind=(adapter_puls.KIND_PROVIDER_ERROR if anbieter
              else adapter_puls.KIND_LOCAL_ERROR),
        source=(adapter_puls.SOURCE_PROVIDER if anbieter else adapter_puls.SOURCE_LOCAL),
        stream=adapter_puls.STREAM_STDERR, text=text, status=status)


class _PiEreignis(adapter_puls.LaufEreignis):
    """Pi-native facts carried through the existing event-bookkeeping seam."""
    def __init__(self, *, assistant=False, thinking=None, settled=False, aborted=False, **kwargs):
        super().__init__(**kwargs)
        self.assistant = assistant
        self.thinking = thinking
        self.settled = settled
        self.aborted = aborted


# E0 Zusatz C, installed 1.4.0 json.md/message-types.md. Unknown stays unknown.
PI_STRUKTUR_TYPEN = frozenset((
    "agent_start", "turn_start", "turn_end", "agent_end", "agent_before_settle",
    "message_start", "message_update", "response", "queue_update", "entry_appended",
    "session_info_changed", "thinking_level_changed", "compaction_start", "compaction_end",
    "auto_retry_start", "auto_retry_end", "summarization_retry_scheduled",
    "summarization_retry_attempt_start", "summarization_retry_finished",
    "bash_execution_update"))
PI_STOP_GRUENDE = frozenset(("pending", "stop", "length", "toolUse", "error", "aborted", "deferred"))

# message_end-Rollen, die Pi dokumentiert, ohne Modellantwort zu sein
# (system/user/toolResult; die Pi-Doku nennt zusaetzlich bashExecution, custom,
# branchSummary, compactionSummary). Sie werden als gewoehnliche Aktivitaet
# gefuehrt — nie als Antwort, nie als Fehler. Alles, was NICHT in dieser
# Gesamtliste steht, bleibt fail-closed unbekannt.
PI_FREMDE_ROLLEN = frozenset((
    "system", "user", "toolResult", "bashExecution", "custom",
    "branchSummary", "compactionSummary"))


def _pi_ereignis_aus_zeile(zeile, stream=adapter_puls.STREAM_STDOUT, fakten=None):
    """E0 M4 + Zusatz C: text ONLY at assistant message_end, errors may retry."""
    roh = (zeile or "").strip()
    if not roh:
        return None
    def unbekannt():
        return _PiEreignis(kind=adapter_puls.KIND_UNKNOWN,
                          source=adapter_puls.SOURCE_UNKNOWN, stream=stream, text=roh)
    try:
        obj = json.loads(roh)
    except (ValueError, TypeError):
        return unbekannt()
    if fakten is not None:
        fakten.fall_art = "kein_objekt"
    if not isinstance(obj, dict):
        return unbekannt()
    if fakten is not None:
        _pi_fakten(obj, fakten)
        fakten.subtyp = obj.get("subtype")
    typ = obj.get("type")
    if not isinstance(typ, str):
        return unbekannt()
    kw = {"kind": adapter_puls.KIND_ACTIVITY, "source": adapter_puls.SOURCE_CLI,
          "stream": stream, "status": typ}
    if typ == "session":
        return _PiEreignis(session_id=obj.get("id"), **kw)
    if typ == "agent_settled":
        if not isinstance(obj.get("aborted"), bool):
            return unbekannt()
        return _PiEreignis(settled=True, aborted=obj["aborted"], **kw)
    if typ == "message_end":
        msg = obj.get("message")
        if not isinstance(msg, dict):
            return unbekannt()
        if msg.get("role") in PI_FREMDE_ROLLEN:
            return _PiEreignis(**kw)
        stop = msg.get("stopReason")
        if msg.get("thinkingLevel") is not None and msg["thinkingLevel"] not in PI_DENKSTUFEN:
            return unbekannt()
        if msg.get("role") != "assistant" or not isinstance(stop, str) or stop not in PI_STOP_GRUENDE or stop == "pending":
            return unbekannt()
        kw.update(assistant=True, thinking=msg.get("thinkingLevel"), status=stop)
        if stop == "error":
            if not isinstance(msg.get("errorMessage", ""), str):
                return unbekannt()
            return _PiEreignis(kind=adapter_puls.KIND_PROVIDER_ERROR,
                source=adapter_puls.SOURCE_PROVIDER, stream=stream, assistant=True,
                status=stop, thinking=msg.get("thinkingLevel"), text=msg.get("errorMessage", ""))
        if stop == "aborted":
            return _PiEreignis(aborted=True, **kw)
        inhalt = msg.get("content")
        if not isinstance(inhalt, list):
            return unbekannt()
        text = "".join(b["text"] for b in inhalt if isinstance(b, dict)
                       and b.get("type") == "text" and isinstance(b.get("text"), str))
        kw.update(kind=adapter_puls.KIND_MODEL_TEXT, source=adapter_puls.SOURCE_MODEL)
        return _PiEreignis(text=text, **kw)
    if typ in ("tool_execution_start", "tool_execution_update", "tool_execution_end"):
        kw.update(kind=adapter_puls.KIND_TOOL, source=adapter_puls.SOURCE_TOOL)
        return _PiEreignis(**kw)
    if typ == "extension_error":
        if not isinstance(obj.get("error"), str):
            return unbekannt()
        kw.update(kind=adapter_puls.KIND_LOCAL_ERROR, source=adapter_puls.SOURCE_LOCAL)
        return _PiEreignis(text=obj.get("error", roh), **kw)
    if typ in PI_STRUKTUR_TYPEN:
        # pending belongs to message_start only; unknown stop reasons never pass.
        msg = obj.get("message")
        if isinstance(msg, dict) and msg.get("role") == "assistant":
            if not isinstance(msg.get("stopReason"), str) or msg["stopReason"] not in PI_STOP_GRUENDE:
                return unbekannt()
        return _PiEreignis(**kw)
    if fakten is not None:
        fakten.unbekannt(obj)
    return unbekannt()


def _ereignis_aus_zeile(cli, zeile, stream=adapter_puls.STREAM_STDOUT, fakten=None):
    """Den richtigen Zeilentyper fuer die strukturierte CLI waehlen (EIN Weg, nicht
    mehrere parallele): `claude` -> `_claude_ereignis_aus_zeile`, `agy` ->
    `_agy_ereignis_aus_zeile`, sonst opencode. Das Ergebnis (ein `LaufEreignis`)
    durchlaeuft danach dieselbe Verbuchungs-Naht."""
    if fakten is not None:
        fakten.zeilen_sitzung = None
        fakten.typ = None
        fakten.subtyp = None
        fakten.kandidat = False
        fakten.fall_art = "json_unlesbar"
    if cli == "claude":
        return _claude_ereignis_aus_zeile(zeile, stream=stream, fakten=fakten)
    if cli == "agy":
        return _agy_ereignis_aus_zeile(zeile, stream=stream, fakten=fakten)
    if cli == "pi":
        return _pi_ereignis_aus_zeile(zeile, stream=stream, fakten=fakten)
    return _opencode_ereignis_aus_zeile(zeile, stream=stream, fakten=fakten)


def _ist_fehler_ereignis(ereignis):
    """Ist `ereignis` ein getyptes Fehlerereignis (Provider/Local)? Der Ausloeser
    fuer den sofortigen Stopp im opencode-Zweig (E2, Reissleine „sofort stoppbar")."""
    return ereignis is not None and ereignis.kind in (
        adapter_puls.KIND_PROVIDER_ERROR, adapter_puls.KIND_LOCAL_ERROR)


# --------------------------------------------------------------------------- #
# W-KONT-ADAPTER-1 (S1 + S2-L): die verworfene Zeile sichtbar machen und die
# ueberlange claude-Werkzeug-Rueckmeldung eng dulden (Karte EBENE B (b)).
# --------------------------------------------------------------------------- #
def _unauswertbar_fall_art(roh):
    """Fall-Art eines unauswertbaren Ereignisses aus der Rohzeile (S1). Drei
    Faelle: `json_unlesbar` (kein gueltiges JSON), `kein_objekt` (JSON, aber kein
    Objekt), `type_unbekannt` (Objekt mit unbekanntem/fehlendem `type`). Die zwei
    uebrigen Arten (`zeile_zu_lang`, `rest_am_stromende`) kennt nur der
    Aufruf-Ort und uebergibt sie als Hinweis."""
    try:
        obj = json.loads((roh or "").strip())
    except (ValueError, TypeError):
        return "json_unlesbar"
    if not isinstance(obj, dict):
        return "kein_objekt"
    return "type_unbekannt"


def _unauswertbar_beleg(roh, fall_art=None, fakten=None):
    """S1-Diagnose-Satz zum ERSTEN unauswertbaren Ereignis eines Laufs. Feste
    Reihenfolge: Fall-Art · `type`/`subtype`, soweit lesbar · Laenge in Bytes
    (UTF-8) · gekuerzter Anfang der Rohzeile. Einzeilig (Zeilenumbrueche im
    Anfang werden ersetzt). Der Satz geht unveraendert in die Envelope
    (der Ausgabe-Riegel ist seit E1b-B abgebaut)."""
    roh = roh or ""
    if fakten is not None:
        # Native fields have already been decoded; retain the established
        # bounded diagnostic prefix without a second JSON decode.
        if fall_art in ("zeile_zu_lang", "pi_antwort_zu_lang"):
            _ueberlang_kopf_fakten(roh, fakten)
        typ = fakten.typ
        subtyp = fakten.subtyp
        anfang = (roh[:UNAUSWERTBAR_ANFANG_MAX].replace("\r\n", "\\n")
                  .replace("\n", "\\n").replace("\r", "\\r"))[:UNAUSWERTBAR_ANFANG_MAX]
        return ("unauswertbare Zeile: art=%s type=%s subtype=%s bytes=%d anfang=%s"
                % (fall_art or fakten.fall_art, "-" if typ is None else str(typ),
                   "-" if subtyp is None else str(subtyp),
                   len(roh.encode("utf-8", "replace")), anfang))
    typ = "-"
    subtype = "-"
    try:
        obj = json.loads(roh.strip())
    except (ValueError, TypeError):
        obj = None
    if isinstance(obj, dict):
        if obj.get("type") is not None:
            typ = str(obj.get("type"))
        if obj.get("subtype") is not None:
            subtype = str(obj.get("subtype"))
    elif roh:
        # Abgeschnittener Anfang (z. B. die ueberlange Zeile): das Top-Level-
        # `type` steht bei claude gemessen an erster Stelle. Es wird NUR am
        # Zeilenanfang gelesen — nie irgendwo im Rest (der Inhalt koennte die
        # Zeichenkette tragen).
        m = re.match(r'^\s*\{\s*"type"\s*:\s*"([^"]*)"', roh)
        if m:
            typ = m.group(1)
    if fall_art is None:
        fall_art = _unauswertbar_fall_art(roh)
    anfang = roh[:UNAUSWERTBAR_ANFANG_MAX]
    anfang = (anfang.replace("\r\n", "\\n").replace("\n", "\\n")
              .replace("\r", "\\r"))[:UNAUSWERTBAR_ANFANG_MAX]
    laenge = len(roh.encode("utf-8", "replace"))
    return ("unauswertbare Zeile: art=%s type=%s subtype=%s bytes=%d anfang=%s"
            % (fall_art, typ, subtype, laenge, anfang))


_CLAUDE_USER_ANFANG = re.compile(r'^\s*\{\s*"type"\s*:\s*"user"\s*(?:[,}]|$)')
"""Enges Erkennungsmuster fuer S2-L Bedingung (1): das ERSTE Schluessel-Wert-Paar
des JSON-Objekts ist `"type":"user"` (so im Mitschnitt P3 gemessen; Leerraum
zwischen den Zeichen zulaessig). Bewusst KEINE Suche nach der Zeichenkette
irgendwo im Rest — der Inhalt einer anderen Zeile koennte sie als Text tragen."""


def _claude_anfang_ist_user(anfang):
    """True, wenn der gehaltene Anfang einer ueberlangen claude-Zeile sie streng
    als `type: user` ausweist (erstes Schluessel-Wert-Paar). Sonst False — dann
    greift keine Duldung und die Zeile bleibt `KIND_UNKNOWN` wie heute."""
    return bool(_CLAUDE_USER_ANFANG.match(anfang or ""))


def _claude_result_ohne_fehler(zeile):
    """S2-L Bedingung (2): die rohe claude-Zeile ist Top-Level `type=="result"`
    OHNE `is_error:true`. Reiner Lesevorgang; der Zeilentyper bleibt unberuehrt.
    Ein `result` mit `is_error:true` ist ein getypter Fehler und zaehlt hier nicht."""
    try:
        obj = json.loads((zeile or "").strip())
    except (ValueError, TypeError):
        return False
    return (isinstance(obj, dict) and obj.get("type") == "result"
            and obj.get("is_error") is not True)


_CLAUDE_ASSISTANT_ANFANG = re.compile(
    r'^\s*\{\s*"type"\s*:\s*"assistant"\s*(?:[,}]|$)')
"""Enges Erkennungsmuster (SYS-GRAPH-PFLEGE-02 E2): dasselbe Prinzip wie
`_CLAUDE_USER_ANFANG`, nur fuer `type: assistant` — das ERSTE Schluessel-Wert-
Paar des JSON-Objekts ist `"type":"assistant"` (Leerraum zwischen den Zeichen
zulaessig). Bewusst KEINE Suche nach der Zeichenkette irgendwo im Rest — der
Inhalt einer anderen Zeile koennte sie als Text tragen."""


def _claude_anfang_ist_assistant(anfang):
    """True, wenn der gehaltene Anfang einer ueberlangen claude-Zeile sie streng
    als `type: assistant` ausweist (erstes Schluessel-Wert-Paar). Sonst False —
    dann bleibt die Zeile `KIND_UNKNOWN` wie heute."""
    return bool(_CLAUDE_ASSISTANT_ANFANG.match(anfang or ""))


def _claude_result_text(zeile):
    """SYS-GRAPH-PFLEGE-02 E2: der Endtext einer sauberen claude-`result`-Zeile
    (Top-Level-Feld `result`). Reiner Lesevorgang — der Zeilentyper bleibt
    unberuehrt (das `result` ist weiterhin KEINE Modellantwort und erzeugt NICHTS
    im Verdikt-Kanal aus sich selbst). Liefert "" fuer alles andere."""
    try:
        obj = json.loads((zeile or "").strip())
    except (ValueError, TypeError):
        return ""
    if not isinstance(obj, dict):
        return ""
    text = obj.get("result")
    return text if isinstance(text, str) else ""


# --------------------------------------------------------------------------- #
# Ticket #1267 (SYS-GRAPH-PFLEGE-01): dieselbe enge Duldung fuer opencode — NUR
# fuer `tool_use`-Zeilen (Befunde 68-t1123/69-t1123: 135168-Byte-`tool_use` beim
# Schreiben eines grossen Plan-Papiers). `text`-Zeilen tragen Modellantwort, die
# opencode nirgends sonst ungekuerzt wiederholt (kein Analogon zum claude-
# `result`-Feld) -> sie bleiben ungeduldet, nichts wird geraten.
# --------------------------------------------------------------------------- #
_OPENCODE_TOOL_USE_ANFANG = re.compile(
    r'^\s*\{\s*"type"\s*:\s*"tool_use"\s*(?:[,}]|$)')
"""Enges Erkennungsmuster: das ERSTE Schluessel-Wert-Paar des JSON-Objekts ist
`"type":"tool_use"`. opencode schreibt jedes `--format json`-Ereignis als
`JSON.stringify({type, timestamp, sessionID, ...})` (opencode 1.19 `run`), also
steht `type` immer vorn; am Fixture `tests/fixtures/cli_struct_20260901_
case1_tool_stdout.jsonl` (UTF-16, enthaelt eine `tool_use`-Zeile) gemessen. Bewusst KEINE Suche nach der Zeichenkette irgendwo im Rest
— der Werkzeug-Inhalt einer anderen Zeile koennte sie als Text tragen."""


def _opencode_anfang_ist_tool_use(anfang):
    """True, wenn der gehaltene Anfang einer ueberlangen opencode-Zeile sie streng
    als `type: tool_use` ausweist (erstes Schluessel-Wert-Paar). `tool_use` ist
    nach `_opencode_ereignis_aus_zeile` KIND_TOOL ohne Modelltext — die Zeile zu
    verwerfen nimmt dem Verdikt-Kanal nichts. Sonst False — die Zeile bleibt
    `KIND_UNKNOWN` (`zeile_zu_lang`) wie bisher."""
    return bool(_OPENCODE_TOOL_USE_ANFANG.match(anfang or ""))


def _opencode_step_finish_stop(zeile):
    """Sauberes Ende eines opencode-Laufs (Analogon zu claude-`result` ohne
    `is_error`): Top-Level `type=="step_finish"` mit `part.reason=="stop"`.
    `reason` ist der normalisierte Finish-Grund des AI-SDK (stop | length |
    content-filter | tool-calls | other | unknown); NUR `stop` heisst „Modell hat
    seinen Zug beendet". `tool-calls` (es folgt ein weiterer Schritt) und `length`
    (abgeschnitten) zaehlen nicht. Reiner Lesevorgang; der Zeilentyper bleibt
    unberuehrt."""
    try:
        obj = json.loads((zeile or "").strip())
    except (ValueError, TypeError):
        return False
    if not isinstance(obj, dict) or obj.get("type") != "step_finish":
        return False
    part = obj.get("part")
    return isinstance(part, dict) and part.get("reason") == "stop"


# --------------------------------------------------------------------------- #
# W-LADELAST-5 ZR3 — mcporter-Huerde im Kind-Prozess (E3b, Huerde kein Entzug).
# --------------------------------------------------------------------------- #
MCPORTER_CONFIG_VAR = "MCPORTER_CONFIG"
MCPORTER_DAEMON_DIR_VAR = "MCPORTER_DAEMON_DIR"
MCPORTER_LEER_JSON = _REPO_ROOT / "scripts" / "mcporter" / "leer.json"
"""Leere mcporter-Konfiguration im Repo (ZR1). Ihr Ort wird ueber `_REPO_ROOT`
verankert (CWD-unabhaengig), damit JEDES Kind — egal aus welchem Ordner gestartet
— dieselbe leere Konfig sieht. Fehlt sie, bricht der Lauf laut ab (fail-closed,
kein stiller Lauf ohne Huerde). BEWUSST KEIN `XDG_DATA_HOME`: die Variable ist
allgemein, nicht mcporter-eigen — opencode legt seine eigenen Daten (Sitzung,
Anmeldung) unter dem XDG-Datenordner ab; eine Umleitung traefe den opencode-Lauf
selbst (Bauplan ZR3, Antwort 6)."""


class MCPorterHuerdeFehler(Exception):
    """Die mcporter-Huerde ist nicht aufstellbar (leere Konfig fehlt) -> der Lauf
    startet NICHT (fail-closed). Huerde gegen versehentlichen mcporter-Aufruf,
    kein Entzug (E3b); die Restgrenze des absoluten Pfades bleibt offen."""


def _mcporter_huerde_env():
    """Das Huerde-Env fuer ein Kind (W-LADELAST-5 ZR3): leerer Konfig-Pfad +
    leerer, lauf-eigener Daemon-Ordner. Der Ort wird beim Prozess-Ende
    aufgeraeumt (`atexit`), damit keine leeren Ordner liegen bleiben."""
    if not MCPORTER_LEER_JSON.is_file():
        raise MCPorterHuerdeFehler(
            "leere mcporter-Konfiguration fehlt (%s)" % MCPORTER_LEER_JSON)
    daemon_dir = tempfile.mkdtemp(prefix="ks_mcporter_daemon_")
    atexit.register(rmtree, daemon_dir, ignore_errors=True)
    return {MCPORTER_CONFIG_VAR: str(MCPORTER_LEER_JSON),
            MCPORTER_DAEMON_DIR_VAR: daemon_dir}


# --------------------------------------------------------------------------- #
# SYS-SELBSTLAUF-01 W-SELBSTLAUF-0 (Etappe 5) — Stille-Marke fuer den
# Claude-Melder-Hook, in JEDEM Fremd-CLI-Kindlauf (claude/opencode/agy).
# --------------------------------------------------------------------------- #
SELBSTLAUF_STILL_VAR = "KS_SELBSTLAUF_STILL"
"""Wert: "1" · Quelle: Bauplan SYS-SELBSTLAUF-01, Technik W-SELBSTLAUF-0
Etappe 5 (Kindlaeufe schweigen) · Konsequenz: der Claude-Melder-Hook
(scripts/hooks/selbstlauf_melder.py) meldet in Gegencheck-/Bau-/Pruefer-
Kindlaeufen nichts und haelt sie nicht mit der Set-Stellung an. Geht ueber
`clean_child_env(extra=…)` (nach der Allowlist); der Name traegt kein
Secret-Muster, die Denylist greift nicht (scripts/clean_child_env.py:100-105)."""
SELBSTLAUF_STILL_ENV = {SELBSTLAUF_STILL_VAR: "1"}


class PiWerkzeugSpur:
    """Werkzeug-Spur fuer die Pruefung von Zugriffen nach aussen: Pfade und
    Shell-Befehle. Ein Shell-Befehl wird vollstaendig gespeichert und kann
    selbst Text enthalten (etwa ein Suchwort oder eingebetteter Datei-Inhalt);
    Ergebnisse, Datei-Inhalte und Suchtexte der uebrigen Werkzeuge werden nie
    gespeichert. Die Spur bleibt in lokalen Laufdateien."""

    def __init__(self):
        self.spur = []

    def zeile(self, zeile):
        try:
            obj = json.loads(zeile)
        except (ValueError, TypeError):
            return
        if not isinstance(obj, dict) or obj.get("type") != "tool_execution_start":
            return
        tool = obj.get("toolName")
        args = obj.get("args")
        if tool in ("read", "grep", "find", "ls"):
            path = args.get("path", "." if tool != "read" else None) if isinstance(args, dict) else None
            self.spur.append({"werkzeug": tool, "pfad": path})
        elif tool == "bash":
            befehl = args.get("command") if isinstance(args, dict) else None
            self.spur.append({"werkzeug": "bash",
                              "befehl": befehl if isinstance(befehl, str) else None})
        elif tool in ("edit", "write"):
            path = args.get("path") if isinstance(args, dict) else None
            self.spur.append({"werkzeug": tool, "pfad": path})
        else:
            self.spur.append({"werkzeug": tool})


class PiVerbrauch:
    """Numerische pi-Usage; keine Antwort-, Werkzeug- oder Zusammenfassungstexte."""

    def __init__(self):
        self._felder = {"input": "eingabe", "cacheRead": "cache_lesen",
                        "cacheWrite": "cache_schreiben", "output": "ausgabe"}
        self.daten = dict.fromkeys(("anfragen", "eingabe", "cache_lesen", "cache_schreiben",
            "ausgabe", "laenge_stopps", "ueberlauf_fehler", "verdichtung_laeufe",
            "verdichtung_eingabe", "verdichtung_cache_lesen", "verdichtung_cache_schreiben",
            "verdichtung_ausgabe", "verdichtung_usage_fehlt", "wiederholungen",
            "usage_unvollstaendig", "fehler_ohne_usage", "abgewiesen_429",
            "verdichtung_wiederholungen", "pflicht_fehlt", "cache_fehlt"), 0)
        self.daten.update(spitze_kontext=None, spitze_prompt=None, ueberlauf_prompt_max=None,
                          stop_gruende={}, verdichtungen=[])
        self._offen = None

    @staticmethod
    def _zahl(wert):
        return type(wert) is int and wert >= 0

    def _usage(self, usage, verdichtung=False):
        for quelle, ziel in self._felder.items():
            wert = usage.get(quelle)
            if self._zahl(wert):
                self.daten[ziel] += wert
                if verdichtung:
                    self.daten["verdichtung_" + ziel] += wert
        if not all(self._zahl(usage.get(k)) for k in self._felder):
            self.daten["usage_unvollstaendig"] += 1
        # B2 (Audit R1 #1508): `pflicht_fehlt` zaehlt Antworten/Verdichtungen, in
        # denen `input` ODER `output` nicht gemeldet wurde — die Summen starten bei 0
        # und wuerden sonst eine fehlende Pflichtzahl als gemessene Null ausgeben.
        if not (self._zahl(usage.get("input")) and self._zahl(usage.get("output"))):
            self.daten["pflicht_fehlt"] += 1
        # Audit R2 #1508: `cache_fehlt` zaehlt Antworten/Verdichtungen, in denen
        # `cacheRead` ODER `cacheWrite` nicht gemeldet wurde — die Cache-Summen
        # starten bei 0 und waeren sonst eine gemessene Null.
        if not (self._zahl(usage.get("cacheRead")) and self._zahl(usage.get("cacheWrite"))):
            self.daten["cache_fehlt"] += 1

    def _spitze(self, name, wert):
        if self._zahl(wert):
            alt = self.daten[name]
            self.daten[name] = wert if alt is None else max(alt, wert)

    def zeile(self, zeile):
        try:
            obj = json.loads(zeile)
        except (ValueError, TypeError):
            return
        if not isinstance(obj, dict):
            return
        typ = obj.get("type")
        d = self.daten
        if typ == "message_end":
            msg = obj.get("message")
            if not isinstance(msg, dict) or msg.get("role") != "assistant":
                return
            usage = msg.get("usage")
            if not isinstance(usage, dict):
                # Stopp-Signale gelten auch ohne Token-Messung. Ein leeres
                # Usage-Objekt markiert die Luecke, ohne Zahlen zu erfinden.
                usage = {}
            d["anfragen"] += 1
            self._usage(usage)
            self._spitze("spitze_kontext", usage.get("totalTokens"))
            if all(self._zahl(usage.get(k)) for k in ("input", "cacheRead")):
                self._spitze("spitze_prompt", usage["input"] + usage["cacheRead"])
            grund = msg.get("stopReason")
            if isinstance(grund, str):
                d["stop_gruende"][grund] = d["stop_gruende"].get(grund, 0) + 1
            if grund == "length":
                d["laenge_stopps"] += 1
            if grund == "error":
                fehler = msg.get("errorMessage")
                if all(self._zahl(usage.get(k)) and usage[k] == 0 for k in self._felder):
                    # #3583 probe7b, 2026-12-25: HTTP 429 abgewiesen, keine Antwort,
                    # keine Token; keine Messluecke, getrennt von echten Fehlern.
                    if isinstance(fehler, str) and re.match(r"^\s*429\b", fehler):
                        d["abgewiesen_429"] += 1
                    else:
                        d["fehler_ohne_usage"] += 1
                if isinstance(fehler, str) and re.search(
                        r"exceeds the available context size", fehler, re.IGNORECASE):
                    d["ueberlauf_fehler"] += 1
                    m = re.search(r"request \((\d+) tokens\)", fehler)
                    if m:
                        self._spitze("ueberlauf_prompt_max", int(m[1]))
        elif typ == "compaction_start":
            self._offen = {"grund": obj.get("reason")}
            d["verdichtungen"].append(self._offen)
        elif typ == "compaction_end":
            eintrag = self._offen
            if eintrag is None:
                eintrag = {"grund": obj.get("reason")}
                d["verdichtungen"].append(eintrag)
            self._offen = None
            result = obj.get("result")
            eintrag.update(ergebnis="abgebrochen" if obj.get("aborted") else
                           "ok" if result is not None else "fehler",
                           wiederholt=bool(obj.get("willRetry")))
            if isinstance(result, dict):
                vorher = result.get("tokensBefore")
                if type(vorher) in (int, float):
                    eintrag["tokens_vorher"] = vorher
            usage = result.get("usage") if isinstance(result, dict) else None
            if isinstance(usage, dict):
                d["verdichtung_laeufe"] += 1
                self._usage(usage, verdichtung=True)
            else:
                d["verdichtung_usage_fehlt"] += 1
        elif typ == "auto_retry_start":
            d["wiederholungen"] += 1
        elif typ in ("summarization_retry_scheduled", "summarization_retry_attempt_start"):
            d["verdichtung_wiederholungen"] += 1

    def ergebnis(self):
        luecken = [("verdichtung_ohne_usage", "verdichtung_usage_fehlt"),
                   ("fehler_ohne_usage", "fehler_ohne_usage"),
                   ("usage_unvollstaendig", "usage_unvollstaendig"),
                   ("verdichtung_wiederholt", "verdichtung_wiederholungen")]
        return {**self.daten, "token_luecken": [name for name, feld in luecken
                                                if self.daten[feld] > 0],
                "token_vollstaendig": not any(self.daten[feld] for _, feld in luecken)}


class OpencodeVerbrauch:
    """Tokenzahlen je step_finish; nie Schritte zu einer Preisstufe summieren.

    Fehlende Werte sind keine gemessene Null.

    Semantik: e2_vorab_messung.md:232-238 (Plugin 1.5.1): input ohne Cache,
    output ohne reasoning. Reasoning wird zur Ausgabe addiert, da der
    bestehende SDK-Exporter keine numerische reasoning-Nutzungsart kennt.
    """

    def __init__(self):
        self.schritte = []
        self.unvollstaendig = False

    def zeile(self, zeile):
        try:
            obj = json.loads(zeile)
        except (ValueError, TypeError):
            return
        if not isinstance(obj, dict) or obj.get("type") != "step_finish":
            return
        part = obj.get("part")
        tokens = part.get("tokens") if isinstance(part, dict) else None
        tokens = tokens if isinstance(tokens, dict) else {}
        cache = tokens.get("cache")
        cache = cache if isinstance(cache, dict) else {}
        werte = {**{k: tokens.get(k) for k in ("input", "output", "reasoning")},
                 **{k: cache.get(k) for k in ("read", "write")}}
        if not all(type(v) is int and v >= 0 for v in werte.values()):
            self.unvollstaendig = True
            return
        self.schritte.append({
            "input_tokens": werte["input"] + werte["read"] + werte["write"],
            "output_tokens": werte["output"] + werte["reasoning"],
            "cache_read": werte["read"], "cache_creation": werte["write"]})

    def zahlen(self):
        """Export je Modellaufruf; bei Luecken weiterhin keine Teilabrechnung."""
        if self.unvollstaendig:
            sys.stderr.write("[trace] opencode-Verbrauch unvollstaendig: step_finish ohne vollstaendige Token-Zahlen; keine Generation\n")
            return [{"unvollstaendig": True}]
        return self.schritte


class AgyVerbrauch:
    """Numerische agy-Usage aus dem `result`-Ereignis (`result.usage`); nie Texte.

    Nur `result` zaehlt — die `step_update`-Zeilen tragen eigene Teil-`usage`,
    die hier bewusst NICHT addiert werden (sonst doppelt).
    """

    FELDER = ("input_tokens", "output_tokens", "thinking_tokens",
              "cache_read_tokens", "total_tokens")

    def __init__(self):
        self.usage = None
        self.usage_gesehen = False

    def zeile(self, zeile):
        try:
            obj = json.loads(zeile)
        except (ValueError, TypeError):
            return
        if not isinstance(obj, dict) or obj.get("event") != "result":
            return
        res = obj.get("result")
        usage = res.get("usage") if isinstance(res, dict) else None
        if isinstance(usage, dict):
            self.usage_gesehen = True
            self.usage = {k: usage[k] for k in self.FELDER
                          if type(usage.get(k)) is int and usage[k] >= 0}

    def ergebnis(self):
        return {"vorhanden": bool(self.usage), **(self.usage or {})}

    def zahlen(self):
        """Eingabe fuer `_verbrauch_in_spur`, oder `None` ohne `result.usage`.
        Meldete `result.usage` die Pflichtzahlen `input_tokens`/`output_tokens`
        nicht beide, kommt `{"unvollstaendig": True}` (keine Null als Messwert).

        Cache-Annahme (ungemessen): Gemini zaehlt Cache-Treffer im Prompt bereits
        mit (`cache_read_tokens` ist Teilmenge von `input_tokens`, Gemini-API
        `promptTokenCount` enthaelt `cachedContentTokenCount`); die agy-Fixtures
        zeigen nur `cache_read_tokens=0` und `total = input + output` und belegen
        die Teilmenge daher nicht. `input_tokens` bleibt deshalb unveraendert,
        `cache_read` steht nur als Detail.

        Entscheidung thinking_tokens: der Exporter kennt dafuer kein Zaehlfeld
        (`output_token_details` wird nur als Text gefuehrt, nie summiert). Gemini
        rechnet Denk-Tokens als Ausgabe ab. Sie kommen daher zu `output_tokens`,
        ausser `total_tokens` belegt, dass sie dort schon stecken
        (total == input + output) — dann wird nicht doppelt gezaehlt.
        """
        u = self.usage or {}
        if not self.usage_gesehen:
            return None
        if "input_tokens" not in u or "output_tokens" not in u:
            return {"unvollstaendig": True}
        ausgabe = u["output_tokens"]
        denk = u.get("thinking_tokens", 0)
        if denk and u.get("total_tokens") != u["input_tokens"] + ausgabe:
            ausgabe += denk
        z = {"input_tokens": u["input_tokens"], "output_tokens": ausgabe}
        if "cache_read_tokens" in u:
            z["cache_read"] = u["cache_read_tokens"]
        return z


def stand_ordner_liste(stand_ordner):
    """Einzelpfad bleibt erlaubt; mehrere Staende werden explizit aufgelistet."""
    if stand_ordner is None:
        return []
    pfade = stand_ordner if isinstance(stand_ordner, (list, tuple)) else [stand_ordner]
    return [Path(p).resolve() for p in pfade]


def stand_lesemenge_pruefen(stand_ordner, workspace):
    """Nur job/stand oder explizite job/faelle/<fall>/stand, nie die Eltern."""
    root = Path(workspace).resolve()
    for p in stand_ordner_liste(stand_ordner):
        einzel = p == root / "stand"
        fall = p.name == "stand" and p.parent.parent == root / "faelle"
        if not (einzel or fall) or not p.is_dir():
            raise ValueError("Stand muss der vorhandene Job-Unterordner stand sein (oder faelle/<fall>/stand)")


class PapierLeseProtokoll:
    """Lauflokale Eventkorrelation; hält nur genehmigte Pfade, nie Tool-Inhalte.

    OpenCode 1.19: tool_use/part.state; Claude: assistant tool_use + user
    tool_result; Pi: tool_execution_start/end; agy: step_update DONE/ERROR. Belegt meint erfolgreichen
    Zugriff, nicht vollstaendige Lektuere und nicht die Rechtewirkung auf ein
    Drittpapier. Verworfene Pi-Endzeilen belegen keinen genehmigten Erfolg,
    zaehlen aber offene fremde Reads konservativ als gelesen.
    """

    def __init__(self, cli, pfade, cwd, stand_ordner=None):
        self.cli = cli
        self.cwd = Path(cwd)
        self.erlaubt = {str(Path(p).resolve()) for p in pfade}
        self.stand_ordner = stand_ordner_liste(stand_ordner)
        self.offen = {}
        self.erfolge = {}
        self.fremd = set()
        self.fremd_offen = {}
        self.fremd_versucht = set()

    def _pfad(self, roh):
        if not isinstance(roh, str) or not roh:
            return None
        p = Path(roh)
        if not p.is_absolute():
            p = self.cwd / p
        p = str(p.resolve())
        if p in self.erlaubt or any(Path(p).is_relative_to(s) for s in self.stand_ordner):
            return p
        return None

    def verworfene_pi_werkzeug_zeile(self, zeile):
        """Only correlate the anchored Pi end header; never parse its payload.

        Unknown header order cannot exclude any pending foreign read. Approved
        reads never gain success evidence from a discarded end event.
        """
        kopf = _pi_werkzeug_end_kopf(zeile)
        if kopf is None:
            self.fremd.update(self.fremd_offen.values())
            self.fremd_offen.clear()
        elif kopf[1] == "read":
            call = kopf[0]
            if call in self.fremd_offen:
                self.fremd.add(self.fremd_offen.pop(call))
            self.offen.pop(call, None)

    def _agy_schritt(self, schritt):
        """agy 1.6.7: DONE = gelesen, ERROR = versucht (ACTIVE zaehlt nicht)."""
        if not isinstance(schritt, dict) or schritt.get("step_type") != "tool" \
                or schritt.get("tool_name") not in ("read_file", "view_file"):
            return
        info = schritt.get("tool_info")
        args = info.get("parameters") if isinstance(info, dict) else None
        roh = args.get("Path", args.get("AbsolutePath")) if isinstance(args, dict) else None
        if not isinstance(roh, str) or not roh:
            return
        pfad = self._pfad(roh)
        fremd = str((self.cwd / roh).resolve())
        if schritt.get("state") == "DONE":
            if pfad is None:
                self.fremd.add(fremd)
            else:
                self.erfolge[(schritt.get("conversation_id"), schritt.get("step_index"))] = pfad
        elif schritt.get("state") == "ERROR" and pfad is None:
            self.fremd_versucht.add(fremd)

    def zeile(self, zeile):
        try:
            obj = json.loads(zeile)
        except (ValueError, TypeError):
            return
        if not isinstance(obj, dict):
            return
        if self.cli == "agy" and obj.get("event") == "step_update":
            self._agy_schritt(obj.get("step_update"))
        elif self.cli == "opencode" and obj.get("type") == "tool_use":
            part = obj.get("part")
            if not isinstance(part, dict) or part.get("tool") != "read":
                return
            state = part.get("state")
            if not isinstance(state, dict) or not isinstance(state.get("input"), dict):
                return
            # Native V1: filePath/callID; native V2.4.4: path/id.
            # Proven by round3-full-boundary.log and E4 go-read.log.
            v2 = "id" in part and "callID" not in part
            roh = state["input"].get("path" if v2 else "filePath")
            pfad = self._pfad(roh)
            call = part.get("id" if v2 else "callID")
            sid = obj.get("sessionID")
            if pfad is not None and isinstance(call, str) and isinstance(sid, str):
                if state.get("status") == "completed":
                    self.erfolge[(sid, call)] = pfad
                elif state.get("status") == "error":
                    self.erfolge.pop((sid, call), None)
            elif isinstance(roh, str) and roh and isinstance(call, str) and isinstance(sid, str):
                p = Path(roh)
                fremd = str((p if p.is_absolute() else self.cwd / p).resolve())
                if state.get("status") == "completed":
                    self.fremd.add(fremd)
                elif state.get("status") == "error":
                    self.fremd_versucht.add(fremd)
        elif self.cli == "pi" and obj.get("type") in ("tool_execution_start", "tool_execution_end"):
            # E0: das End-Ereignis traegt kein args; Zuordnung nur ueber toolCallId.
            if obj.get("toolName") != "read":
                return
            call = obj.get("toolCallId")
            if not isinstance(call, str):
                return
            if obj["type"] == "tool_execution_start":
                args = obj.get("args")
                roh = args.get("path") if isinstance(args, dict) else None
                pfad = self._pfad(roh)
                if pfad is not None:
                    self.offen[call] = pfad
                elif isinstance(roh, str) and roh:
                    p = Path(roh)
                    self.fremd_offen[call] = str((p if p.is_absolute() else self.cwd / p).resolve())
            elif call in self.offen:
                pfad = self.offen.pop(call)
                if obj.get("isError") is not True:
                    self.erfolge[call] = pfad
            elif call in self.fremd_offen:
                pfad = self.fremd_offen.pop(call)
                if obj.get("isError") is True:
                    self.fremd_versucht.add(pfad)
                else:
                    self.fremd.add(pfad)
        elif self.cli == "claude" and obj.get("type") in ("assistant", "user"):
            message = obj.get("message")
            if not isinstance(message, dict) or not isinstance(message.get("content"), list):
                return
            sid = obj.get("session_id")
            if not isinstance(sid, str):
                return
            for part in message["content"]:
                if not isinstance(part, dict):
                    continue
                if obj["type"] == "assistant" and part.get("type") == "tool_use" and part.get("name") == "Read":
                    inp = part.get("input")
                    call = part.get("id")
                    if isinstance(inp, dict) and isinstance(call, str):
                        pfad = self._pfad(inp.get("file_path"))
                        if pfad is not None:
                            self.offen[(sid, call)] = pfad
                        elif isinstance(inp.get("file_path"), str) and inp["file_path"]:
                            p = Path(inp["file_path"])
                            self.fremd_offen[(sid, call)] = str(
                                (p if p.is_absolute() else self.cwd / p).resolve())
                elif obj["type"] == "user" and part.get("type") == "tool_result":
                    call = part.get("tool_use_id")
                    if isinstance(call, str) and (sid, call) in self.offen:
                        pfad = self.offen.pop((sid, call))
                        if "is_error" not in part or part["is_error"] is False:
                            self.erfolge[(sid, call)] = pfad
                    elif isinstance(call, str) and (sid, call) in self.fremd_offen:
                        pfad = self.fremd_offen.pop((sid, call))
                        if part.get("is_error") is True:
                            self.fremd_versucht.add(pfad)
                        elif "is_error" not in part or part["is_error"] is False:
                            self.fremd.add(pfad)

    def nachweis(self):
        pfade = sorted(set(self.erfolge.values()))
        status = "nicht_belegt"
        if self.erlaubt and (set(pfade) == self.erlaubt or (
                self.cli == "pi" and self.stand_ordner and self.erlaubt.issubset(pfade))):
            # Pi-GO liest zusaetzlich stand/**; diese genehmigten Erfolge
            # duerfen den Nachweis der bezeichneten Papiere nicht entwerten.
            status = "belegt"
        if (self.cli == "opencode" and self.erlaubt and self.stand_ordner
                and self.erlaubt.issubset(pfade)):
            # E4: OpenCode-GO may also read additional approved stand/** files.
            status = "belegt"
        nachweis = {"status": status, "erfolgreiche_pfade": pfade}
        if self.cli in ("pi", "opencode", "claude", "agy"):
            nachweis["fremd_gelesen"] = sorted(self.fremd)
            # Pi zaehlt traditionell auch offene Versuche; bei OpenCode/Claude
            # sind nur explizit abgelehnte Reads als fremd_versucht belegt.
            versucht = self.fremd_versucht
            if self.cli == "pi":
                versucht = (versucht | set(self.fremd_offen.values())) - self.fremd
            nachweis["fremd_versucht"] = sorted(versucht)
        return nachweis


def papier_rechte_opencode(pfade, stand_ordner=None, workspace_root=None):
    """2.4.4: read targets match paths relative to the noVCS workspace.

    E3 pattern-probe.log: only the workspace-relative pattern matched;
    absolute, drive-relative and **/basename rejected the same local fixture.
    """
    base = Path(workspace_root or os.getcwd()).resolve()
    read = {"*": "deny"}
    for p in pfade:
        p = Path(p).resolve()
        muster = Path(os.path.relpath(p, base)).as_posix()
        if any(c in muster for c in "*?[]"):
            raise ValueError("Papierpfad enthält Rechte-Musterzeichen: %s" % p)
        read[muster] = "allow"
    for p in stand_ordner_liste(stand_ordner):
        muster = Path(os.path.relpath(p, base)).as_posix()
        if any(c in muster for c in "*?[]") or p.name != "stand":
            raise ValueError("Stand-Lesemenge braucht einen musterfreien Unterordner stand")
        # Wert: nur stand/**; Quelle: W8b-E0; Nachbarordner bleiben gesperrt.
        read[muster + "/**"] = "allow"
    return {"*": "deny", "read": read}


class PapierSecretFehler(ValueError):
    """Der vollständige bezeichnete Stoff darf nicht ans Modell."""


def papier_stoff(pfad):
    """Der Namensriegel (Schlüssel-Orte) gilt auch für Referenzstoff."""
    from hooks.checks.secret import _is_secret
    p = Path(pfad).resolve()
    if _is_secret(str(p)):
        raise PapierSecretFehler("Gesperrter Papierpfad — nichts gelesen: %s" % p)
    daten = p.read_bytes()
    daten.decode("utf-8")  # nur Pruefung: kein UTF-8 => UnicodeDecodeError wie bisher
    return daten


def _claude_hooks_verankern(hooks, control_root, *, projekt_env=False):
    """Hook-Kommandos bleiben am Steuerbaum, nicht am geprueften Ordner."""
    for gruppen in hooks.values():
        for gruppe in gruppen:
            for hook in gruppe["hooks"]:
                if hook["type"] == "command":
                    hook["command"] = hook["command"].replace(
                        "$CLAUDE_PROJECT_DIR", Path(control_root).as_posix())
                    if projekt_env:
                        # Auch Haken-Huellen loesen ihre Skripte ueber diese
                        # Variable auf. Nur Audit; Treue bleibt byte-gleich.
                        hook["command"] = ("CLAUDE_PROJECT_DIR="
                            + shlex.quote(Path(control_root).as_posix())
                            + " " + hook["command"])
    return hooks


def _audit_claude_profil(control_root):
    """Sperren und alle PreToolUse-Haken, keine anderen Hook-Ereignisse."""
    try:
        config = json.loads((Path(control_root) / ".claude" / "settings.json").read_text(
            encoding="utf-8"))
        deny = config["permissions"]["deny"]
        pre_tool = config["hooks"]["PreToolUse"]
        if not isinstance(deny, list) or not all(isinstance(s, str) for s in deny):
            raise ValueError("permissions.deny muss eine Liste von Regeln sein")
        if not isinstance(pre_tool, list):
            raise ValueError("PreToolUse muss eine Hook-Liste sein")
        hooks = _claude_hooks_verankern(
            {"PreToolUse": pre_tool}, control_root, projekt_env=True)
        return ["--settings", json.dumps({"permissions": {"deny": deny}, "hooks": hooks})]
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
        raise ValueError("Audit-Claude-Einstellungen im Steuerbaum unlesbar: %s" % exc) from exc


def treue_claude_profil(pfade, workspace):
    """Vorbereitetes Profil, noch KEIN Wirkungsbeleg für Claude 2.1.289.

    Primärdocs permissions: same-source deny-Negationen, settings-reference:
    blockReadsOutsideWorkingDirectories. Native Wirkung bleibt separat zu messen.
    Bestehende KS-Hooks aus `.claude/settings.json` bleiben eingebunden; kein
    bypass/disableAllHooks. Ein Plugin braucht der Lauf nicht.
    """
    ws = Path(workspace).resolve()
    if any(Path(p).resolve().parent != ws for p in pfade):
        raise ValueError("Claude-Papierprofil braucht zwei Fachpapiere direkt im Jobordner")
    quelle = _REPO_ROOT / ".claude" / "settings.json"
    config = json.loads(quelle.read_text(encoding="utf-8"))
    hooks = _claude_hooks_verankern(config["hooks"], _REPO_ROOT)
    deny = ["Read(**)"]
    for p in pfade:
        name = Path(p).name
        if any(c in name for c in "*?[]!()"):
            raise ValueError("Claude-Papiername enthält Rechte-Musterzeichen")
        deny.append("Read(!%s)" % name)
    deny += ["Bash", "PowerShell", "Edit", "Write", "NotebookEdit", "Grep", "Glob",
             "WebFetch", "WebSearch", "Agent", "Skill", "mcp__*"]
    settings = {"permissions": {"defaultMode": "dontAsk",
                 "blockReadsOutsideWorkingDirectories": True,
                 "allow": ["Read(./%s)" % Path(p).name for p in pfade],
                 "deny": deny}, "hooks": hooks}
    return ["--tools", "Read", "--permission-mode", "dontAsk", "--settings",
            json.dumps(settings), "--allowedTools"] + settings["permissions"]["allow"]


def _settings_fuer_cmd_shim(exe, argv):
    """Unter Windows liest cmd.exe ein `|` im Inline-JSON (Hook-Matcher wie
    "Bash|PowerShell") als Pipe. Laeuft claude nur ueber eine .cmd/.bat-Schicht
    (keine native claude.exe daneben, siehe _resolve_bin), reist `--settings`
    deshalb als Datei ausserhalb des Arbeitsordners; sonst bleibt argv unveraendert.
    """
    if os.name != "nt" or isinstance(exe, (tuple, list)) \
            or not str(exe).lower().endswith((".cmd", ".bat")) or "--settings" not in argv:
        return argv
    i = argv.index("--settings") + 1
    fd, pfad = tempfile.mkstemp(prefix="ks-claude-settings-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(argv[i])
    _PI_TEMP_DATEIEN.append(pfad)
    return argv[:i] + [pfad] + argv[i + 1:]


def lese_kontrollantwort(roh):
    """Separates Selbstbericht-Feld; keine Änderung des Rohantwortkanals."""
    match = re.search(r"(?im)^\s*(?:#+\s*)?LESE-KONTROLLANTWORT\s*:?[ \t]*\n?", roh)
    if match is None:
        return ""
    text = roh[match.end():]
    ende = re.search(r"(?m)^\s*(?:#+\s|VERDIKT\b)", text)
    if ende is not None:
        text = text[:ende.start()]
    return text.strip()


def _profil_name(args):
    """Name des gewaehlten Werkzeug-Profils oder None (hoechstens eines, sonst
    sagt `_profil_pruefen` Nein)."""
    for feld, name, _schalter in PROFIL_SCHALTER:
        if getattr(args, feld, False):
            return name
    return None


def _bild_typ(daten):
    """Medientyp allein aus dem Dateikopf, nie aus der Endung; sonst None."""
    if daten.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if daten.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if daten.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if daten[:4] == b"RIFF" and daten[8:12] == b"WEBP":
        return "image/webp"
    return None


def _bild_lesen(pfade):
    """(Bildbloecke, Beleg) fuer `--bild`; Beleg = nur Name, Groesse, Pruefsumme.

    Keine eigene Groessen- oder Anzahl-Grenze: die setzt der Anbieter. Schluessel-
    Orte werden VOR dem Oeffnen abgewiesen (derselbe Riegel wie beim Papierstoff).
    """
    from hooks.checks.secret import _is_secret
    bloecke, beleg = [], []
    for pfad in pfade:
        p = Path(pfad).resolve()
        if _is_secret(str(p)):
            raise PapierSecretFehler("Gesperrter Bildpfad — nichts gelesen: %s" % p)
        daten = p.read_bytes()
        typ = _bild_typ(daten)
        if typ is None:
            raise ValueError("Kein JPEG, PNG, WebP oder GIF (Dateikopf): %s" % p)
        bloecke.append({"type": "image", "source": {
            "type": "base64", "media_type": typ,
            "data": base64.b64encode(daten).decode("ascii")}})
        beleg.append({"name": p.name, "bytes": len(daten),
                      "sha256": hashlib.sha256(daten).hexdigest()})
    return bloecke, beleg


def _profil_pruefen(args):
    """Bedienfehler vor Rollen-Aufloesung, Programmstart und Nachricht abweisen."""
    if getattr(args, "bild", None) and not (
            args.cli == "claude" and getattr(args, "ohne_werkzeuge", False)):
        return ("werkzeuge_ablehnung: %s: --bild nur mit --cli claude und "
                "--ohne-werkzeuge; nichts gesendet." % args.cli)
    gewaehlt = [(name, schalter) for feld, name, schalter in PROFIL_SCHALTER
                if getattr(args, feld, False)]
    if not gewaehlt:
        return None
    if len(gewaehlt) > 1:
        return ("werkzeuge_ablehnung: %s: %s und %s schliessen sich aus; "
                "nichts gesendet." % (args.cli, gewaehlt[0][1], gewaehlt[1][1]))
    profil, profil_schalter = gewaehlt[0]
    if args.cli not in PROFILE[profil]:
        ausweg = "--cli claude"
        if args.cli in ("opencode", "pi"):
            ausweg += ", oder Lauf mit Werkzeugen über eine Rollendatei mit `permission:`"
        return ("werkzeuge_ablehnung: %s: kein Nachweis der wirksamen "
                "Werkzeugliste für %s; im Adapter ist für %s kein Nachweis "
                "implementiert; PROFILE nur claude. Ausweg: %s; nichts gesendet."
                % (args.cli, args.cli, args.cli, ausweg))
    for feld, schalter in (
            ("claude_werkzeuge", "--claude-werkzeuge"),
            ("claude_freigabe", "--claude-freigabe"),
            ("erlaube_datei_schreiben", "--erlaube-datei-schreiben"),
            ("rolle", "--rolle")):
        wert = getattr(args, feld, None)
        if wert is not None and wert is not False:
            return ("werkzeuge_ablehnung: %s: %s und %s "
                    "schliessen sich aus; nichts gesendet."
                    % (args.cli, profil_schalter, schalter))
    # Treue ergaenzt selbst Lese-Werkzeuge; darf das leere Profil nicht erweitern.
    if getattr(args, "pruef_art", None) in BEGRENZTES_LESEN_PRUEF_ARTEN:
        return "werkzeuge_ablehnung: %s: Lese-Profil braucht Werkzeuge" % args.cli
    return None


def _werkzeug_probe_pruefen(init, soll_werkzeuge, soll_dienste):
    """Reine Pruefung: None = bestanden, sonst Grund; fehlend ist nicht leer."""
    if not isinstance(init, dict) or (init.get("type"), init.get("subtype")) != ("system", "init"):
        return "system/init fehlt"
    for feld, soll in (("tools", soll_werkzeuge), ("mcp_servers", soll_dienste)):
        if feld not in init or not isinstance(init[feld], list):
            return "%s: Liste fehlt oder ist ungueltig" % feld
        if feld == "tools":
            # Menge, nicht Reihenfolge; Doppelte und Nicht-Texte sind Abweichung.
            if (not all(isinstance(e, str) for e in init[feld]) or
                    sorted(init[feld]) != sorted(soll)):
                return "%s: gemeldete Liste weicht vom Profil ab" % feld
            continue
        # Dienste als Paare (name, status); Status nur, wo das Profil ihn verlangt.
        gemeldet = []
        for e in init[feld]:
            if isinstance(e, dict) and isinstance(e.get("name"), str):
                gemeldet.append((e["name"], e.get("status")))
            else:
                return "%s: gemeldete Liste weicht vom Profil ab" % feld
        erwartet = [(p[0], p[1]) if isinstance(p, tuple) else (p, None)
                    for p in soll]
        if sorted(g[0] for g in gemeldet) != sorted(x[0] for x in erwartet):
            return "%s: gemeldete Liste weicht vom Profil ab" % feld
        status = {name: st for name, st in erwartet}
        if any(status[n] is not None and status[n] != s for n, s in gemeldet):
            return "%s: gemeldete Liste weicht vom Profil ab" % feld
    return None


class _WerkzeugProbe:
    """Zwei Nachrichten in einem Prozess; Freigabe erst nach init UND result.

    Der Schreiber wartet auf Ereignisse, nicht auf eine neue Stoppuhr. Nur der
    stdout-Leser bewegt die Phase; jeder Fehler weckt den Schreiber zum Abbruch.
    """

    def __init__(self, profil, name="ohne-werkzeuge"):
        self.profil = profil
        self.name = name
        self.phase = "probe"
        self.init_ok = False
        self.fehler = None
        self.weiter = threading.Event()
        self.ende = threading.Event()
        self.spur = {"an": True, "tools": None, "mcp_servers": None}
        self.bilder = []  # #5795: Bildbloecke der echten Nachricht
        # #5795: getypter Anbieter-/Lokalfehler der Probe-Phase. Nur Beleg fuer
        # `meta` eines gescheiterten Laufs, gibt nichts frei.
        self.probe_fehler = None

    def abbrechen(self, grund):
        if self.fehler is None:
            self.fehler = "werkzeuge_abweichung: " + grund
        self.weiter.set()
        self.ende.set()

    def zeile(self, zeile):
        """True nur fuer den Antwort-Teil nach dem ersten result."""
        if self.fehler is not None:
            return False
        try:
            obj = json.loads(zeile)
        except ValueError:
            self.abbrechen("ungueltige JSON-Zeile")
            return False
        if not isinstance(obj, dict):
            self.abbrechen("Ereignis ist kein Objekt")
            return False
        if (obj.get("type"), obj.get("subtype")) == ("system", "init"):
            # Nur Namen speichern, niemals Ereignistexte oder Dienst-Details.
            for feld in ("tools", "mcp_servers"):
                liste = obj.get(feld)
                if isinstance(liste, list):
                    self.spur[feld] = [
                        e if isinstance(e, str) else e["name"]
                        for e in liste if isinstance(e, str) or
                        (isinstance(e, dict) and isinstance(e.get("name"), str))]
            grund = _werkzeug_probe_pruefen(
                obj, self.profil["soll_werkzeuge"], self.profil["soll_dienste"])
            if grund is not None:
                self.probe_fehler = None  # offene Liste: die Abweichung ist der Befund
                self.abbrechen(grund)
                return False
            self.init_ok = True
        if self.phase == "probe":
            ereignis = _claude_ereignis_aus_zeile(zeile)
            # die Kontingent-Absage bleibt; das folgende result ueberschreibt sie nicht
            if (_ist_fehler_ereignis(ereignis)
                    and not isinstance(self.probe_fehler, _ClaudeKontingentAbsage)):
                self.probe_fehler = ereignis
            if obj.get("type") == "result":
                if not self.init_ok:
                    self.abbrechen("kein system/init vor dem ersten result")
                elif obj.get("is_error") is not False:
                    self.abbrechen("Probe-result nicht erfolgreich")
                else:
                    self.probe_fehler = None  # Probe gelungen: erklaert keinen spaeteren Abbruch
                    self.phase = "echt"
                    self.weiter.set()
            return False
        if obj.get("type") == "result":
            self.phase = "fertig"
            self.ende.set()
        return True

    def schreibe(self, strom, prompt_text):
        def senden(text):
            msg = {"type": "user", "message": {"role": "user", "content": text}}
            daten = memoryview((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
            while daten:
                geschrieben = strom.write(daten)
                if not geschrieben:
                    raise OSError("stdin nimmt keine Daten mehr an")
                daten = daten[geschrieben:]
            strom.flush()

        senden(WERKZEUG_PROBE_TEXT)
        self.weiter.wait()
        if self.fehler is not None:
            return
        senden(self.bilder + [{"type": "text", "text": prompt_text}]
               if self.bilder else prompt_text)
        self.ende.wait()

    def strom_ende(self):
        if self.phase != "fertig" and self.fehler is None:
            self.abbrechen("Strom/Prozess endete vor vollstaendigem Probe-/Antwort-Ablauf")


def _spawn(argv, prompt_text, timeout, puls=None,
           puls_datei=None, puls_intervall=adapter_puls.PULS_INTERVALL,
           cwd=None, cli=None, extra_env=None, stdin_stufen=None):
    """Child in EIGENER Prozessgruppe, Prompt via stdin (feed + close/EOF), Env gescrubt.
    Ausgabe wird INKREMENTELL gelesen und an den `puls` durchgereicht.

    stdin=PIPE (nicht DEVNULL): der Prompt wird gefuettert und stdin danach
    geschlossen (EOF) — EOF-Verhalten UNVERAENDERT gegenueber der communicate-
    Fassung. Grund: opencode nimmt von einem mehrzeiligen Positional-Prompt nur
    die erste Zeile -> stdin erhaelt die exakte Formatierung
    (Einrueckung/Zeilenumbrueche). Das feed+close ist zugleich der
    Haengerschutz (live bestaetigt fuer opencode UND claude), weil stdin sofort
    EOF sieht. Das Fuettern laeuft in einem eigenen Thread, damit ein grosser
    Prompt nicht in einen vollen Pipe-Puffer blockiert, waehrend niemand liest.

    W-NEU-ADAPTER-ZUSTAND-1 (A2): statt `proc.communicate(...)` — das bis zum
    Lauf-ENDE nichts sieht und damit die Wurzel dieser Welle war — lesen zwei
    Reader-Threads die Stroeme ungepuffert mit und geben jeden Chunk an
    `puls.fuettere(strom, text)`. Die Haupt-Schleife fragt im Takt POLL_TAKT_S
    `puls.pruefe()` und schreibt die Puls-Datei im Takt `puls_intervall`.
    Greift ein Riegel -> DERSELBE `_kill_tree` wie beim Timeout (kein zweiter
    Kill-Weg), dann normale Rueckgabe; WELCHER Riegel gegriffen hat, liest der
    Aufrufer am `puls` ab (`puls.pruefe()`), nicht an der Rueckgabe — die
    Rueckgabe-Form bleibt exakt `(stdout, stderr, returncode)`.

    UNVERAENDERT (P0-Substanz): Prozessgruppe/`creationflags`, `clean_child_env()`
    (das Kind erbt KEINE Schluessel), `_kill_tree`.

    Stroeme laufen BINAER + ungepuffert (`bufsize=0`) und werden hier je Strom mit
    einem inkrementellen UTF-8-Dekoder in Text gewandelt (`errors="replace"`, wie
    vorher). Nur so liefert ein Lesevorgang, was gerade da ist; ein gepufferter
    Text-Strom haette den Adapter wieder bis zum Ende blind gemacht. Ein
    Mehrbyte-Zeichen, das ueber eine Chunk-Grenze faellt, bleibt dank des
    inkrementellen Dekoders heil.

    cwd: OPTIONAL (S1-1) das Arbeitsverzeichnis des Kindes. Vorgabe `None` =
    unveraendert erben. Dies ist der Weg, der fuer ALLE drei CLIs gleich wirkt —
    die CLI-eigenen Schalter (`--dir`/`--add-dir`) kommen zusaetzlich und
    bedeuten nicht dasselbe (siehe `_add_dir_argv`).

    Returns (stdout, stderr, returncode). `timeout` (>0) ist die aeusserste
    NOTBREMSE: sie killt den Baum und wirft `subprocess.TimeoutExpired` weiter —
    jetzt MIT den bis dahin gesammelten Stroemen in `.output`/`.stderr`, damit der
    Aufrufer auch auf diesem Pfad eine Envelope bauen kann statt sie zu
    verschlucken. `timeout=0`/`None` = keine Zeitgrenze (D1). OSError fliegt weiter.
    Seam fuer Tests (gemockt).
    """
    # W-LADELAST-5 ZR3: die mcporter-Huerde gilt fuer JEDES Kind (alle CLIs) —
    # hier VOR dem `clean_child_env`-Aufruf in `extra_env` gemischt, damit die
    # gepinnte `clean_child_env`-Zeile unveraendert bleibt. Fehlt die leere
    # Konfig, bricht der Lauf laut ab (`MCPorterHuerdeFehler`, in `cmd_run`
    # fail-closed gefangen). SYS-SELBSTLAUF-01 Etappe 5: die Stille-Marke gilt
    # ebenso fuer JEDES Fremd-CLI-Kind — der Claude-Melder-Hook (PostToolUse)
    # soll in Gegencheck-/Bau-Kindlaeufen schweigen und sie nicht mit der
    # Set-Stellung ansprechen. Letzter Merge: ein Aufrufer kann sie nicht
    # versehentlich abtragen.
    # GL-18: Mess-Variablen (Marke, Set, Exportordner) muessen die gefilterte
    # Umgebung ueberleben, sonst messen KS-Werkzeuge unter dem Modell-CLI doppelt.
    extra_env = {**(extra_env or {}), **_mcporter_huerde_env(),
                 **SELBSTLAUF_STILL_ENV, **lastsicht.kind_umgebung()}
    # Nicht die allgemeine Allowlist oeffnen: nur die vom Worker gesetzte
    # Nicht-Secret-Marke gezielt an Modell und dessen Helfer weiterreichen.
    if os.environ.get('KS_VERTEILER_WORKER'):
        extra_env['KS_VERTEILER_WORKER'] = os.environ['KS_VERTEILER_WORKER']
    # Ebenso gezielt (#6051): ohne den System-Ort sucht `wurzeln.papier_basis()`
    # im Bau-Lauf das Ticket-Papier am falschen Ort.
    if os.environ.get('KS_SYSTEM_ORT', '').strip():
        extra_env['KS_SYSTEM_ORT'] = os.environ['KS_SYSTEM_ORT']
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = (subprocess.CREATE_NEW_PROCESS_GROUP |
                                   getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    else:
        kwargs["start_new_session"] = True
    if cwd:
        # S1-1: WO das Kind steht. `cwd=None` (Vorgabe) heisst „erbt unser
        # Verzeichnis" — exakt das Verhalten vor dieser Welle. Der Schalter
        # wirkt nur, wenn der Aufrufer ausdruecklich ein Arbeitsverzeichnis
        # genannt hat; er faellt nie von selbst an.
        kwargs["cwd"] = cwd
    # W-TESTGATE-LASTSICHT-1 (M2/M3): genau eine Zaehlstelle fuer diesen OS-Start
    # (Startspanne = Popen-Aufruf bis Rueckkehr mit Handle; kein Ready-Beweis).
    # Die Popen-Fabrik wird zur Aufrufzeit aufgeloest — Vertrag und Test-Doubles
    # bleiben unveraendert.
    proc = lastsicht.starte(
        subprocess.Popen, argv,
        stdin=subprocess.PIPE,             # Prompt wird gefuettert + geschlossen (EOF)
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        bufsize=0,                         # ungepuffert -> inkrementell lesbar
        # Child erbt KEINE Schluessel (P0). `extra` wirkt NACH der Allowlist und
        # kann kein Geheimnis durchlassen (clean_child_env.py:100-105). Vier
        # Zusaetze: der Faden aus E1a-1 (nur gesetzt, wenn eine Spur offen war),
        # die E1a-2-Kind-Telemetrie (nur Claude-Zweig + Mitschrift an;
        # BEWUSST OHNE Schluessel-Header — der lokale Collector meldet sich
        # selbst bei Langfuse an, das Kind braucht keinen Schluessel), seit
        # W-KONT-4-INTEG `extra_env` (nur agy-Bau: AGY_CLI_DISABLE_AUTO_UPDATE)
        # und seit W-OC-TITEL-SOFORT-1 die OpenCode-Sub-Marke (KS_OC_SITZUNG_ART,
        # E6) — bewusst NICHT in `_KIND_TELEMETRIE` (eigener Slot; die Marke
        # gilt unabhaengig von der Mitschrift, und `cmd_run` leitet die
        # Mitschrift-Absicht seit F6 aus `_trace_an()` ab, nicht mehr aus dem
        # gefuellten Slot). Der Wert kommt aus `oc_sitzung_art`
        # (eine Quelle, Bauplan §B3/E6).
        env=clean_child_env(extra={**_KIND_TELEMETRIE, **_TRACEPARENT,
                                   **(extra_env or {}),
                                   **(oc_sitzung_art.OC_SUB_ENV
                                      if cli == "opencode" else {})} or None),
        **kwargs,
    )
    # DIE PID DES FREMD-CLI IN DEN PULS (W-NEU-ADAPTER-ZUSTAND-1b, Fix-Runde 4).
    #
    # `proc` ist hier das FREMD-CLI selbst — aus Sicht unseres Aufrufers
    # (gegencheck/panel_plan_dispatch, der wiederum uns gestartet hat) also der
    # ENKEL. Oben in diesem Aufruf steht `start_new_session=True` (POSIX): der
    # Enkel bekommt eine EIGENE Session und Prozessgruppe. Ein `killpg` des
    # Aufrufers auf UNSERE Gruppe erreicht ihn damit strukturell NIE — er liefe
    # nach einem Strg-C weiter und verbrannte Kontingent. Auf Windows deckt
    # `taskkill /T` ihn ab (Eltern-Kind-Kette), weshalb es dort nicht auffaellt.
    #
    # Der Aufrufer kann ihn nur adressieren, wenn er die PID kennt. Sie wandert
    # deshalb ueber den BESTEHENDEN Kanal — die Puls-Datei, die ohnehin im Takt
    # geschrieben und gelesen wird und mit dem Lauf stirbt. Kein zweiter Kanal,
    # additiv, kein Feld umgedeutet. Eine PID ist unkritisch:
    # sie ist eine Zahl aus unserem eigenen Prozess-Wissen, kein Rohtext
    # aus fremder Ausgabe.
    if puls is not None:
        puls.setze_fremd_pid(proc.pid)

    fakten = getattr(puls, "lauf_fakten", None)
    if fakten is None and cli in ("opencode", "claude", "pi", "agy"):
        fakten = _LaufFakten(cli)
        if puls is not None:
            puls.lauf_fakten = fakten
    if fakten is not None:
        fakten.gestartet = True
    puffer = {"stdout": [], "stderr": []}
    if fakten is not None:
        fakten.teiltext = puffer["stdout"]
        fakten.stderr = puffer["stderr"]
    # SYS-HERKUNFT-01 E2: Zustand des opencode-JSONL-Zweigs.
    #  * `_jsonl_rest`: unvollstaendige JSONL-Zeile ueber mehrere LESE_CHUNK-
    #    Portionen zusammengehalten (ein 54-KB-`tool_use`-Block kommt in ~14
    #    Chunks). Deckel = JSONL_RESTPUFFER_MAX (aus E1).
    #  * `_strukturierter_fehler`: gesetzt, sobald ein getyptes Fehlerereignis
    #    geparst ist -> der Lauf ist SOFORT stoppbar (Hauptschleife killt den
    #    Baum), statt bis zum Stille-Budget zu warten.
    _jsonl_rest = {"stdout": ""}
    # #3236 E9.3: Der Review-Beleg ist vollstaendig (Plan: keine gekappte
    # Fundliste), ohne Zeilengrenze. Der Puls-Parser behaelt seinen bestehenden
    # JSONL_RESTPUFFER_MAX; dessen Verwerfen darf den Beleg nicht veraendern.
    _review_rest = {"stdout": ""}
    _pi_zeilen_schwanz = {"aktiv": False}
    _bild_echo_schwanz = {"aktiv": False}
    _strukturierter_fehler = {"treffer": False}
    # W-KONT-ADAPTER-1 S2-L Weg (ii) + SYS-GRAPH-PFLEGE-02 E2: Zustand der
    # Duldung einer ueberlangen claude-Zeile vom Typ `user` ODER `assistant` (
    # dasselbe Muster, dieselben Bedingungen). `aktiv` = gerade laeuft der Schwanz
    # einer bereits geduldeten Zeile (nichts typen bis zum naechsten `\n`);
    # `aufgetreten`/`anzahl`/`erste_bytes` speisen die sichtbare stderr-Zeile und
    # die Ausgangs-Pruefung in `cmd_run`; `result_sauber` = NACH der Duldung kam
    # ein `result` ohne `is_error` (Bedingung 2). Der Deckel JSONL_RESTPUFFER_MAX
    # bleibt auch fuer den Schwanz (er wird nie gehalten).
    #  * `assistant` (E2): TRUE, sobald eine geduldete Zeile streng `type:
    #    assistant` war — sie trug MODELLTEXT, den der Zeilenstrom danach nicht
    #    mehr bringt. Bleibt bestehen (einmal Text verloren, gilt bis Lauf-Ende).
    #  * `ersatz` (E2): der `result`-Text des sauberen `result`, das nach einer
    #    geduldeten assistant-Zeile kam (Claude-Stream-Vertrag: die Endantwort
    #    steht dort ungekuerzt). Wird bei jeder neuen Duldung zusammen mit
    #    `result_sauber` zurueckgesetzt (K1-Konsistenz).
    _ueberlang = {"aktiv": False, "aufgetreten": False, "anzahl": 0,
                  "erste_bytes": 0, "result_sauber": False,
                  "beleg": None, "anderes_zuerst": False,
                  "assistant": False, "ersatz": ""}
    # SYS-HERKUNFT-01: der strukturierte JSONL-Zweig gilt fuer opencode (E2),
    # claude (E3 Teil 1) UND agy (E3 Teil 2) — EIN Weg, nur der Zeilentyper
    # unterscheidet das Vokabular (`_ereignis_aus_zeile`).
    _strukturiert_stdout = cli in ("opencode", "claude", "agy", "pi")

    def _verbuche_strukturiertes_ereignis(ereignis, unauswertbar_art=None):
        """Ein getyptes Ereignis aus dem strukturierten Strom einordnen (E2/E3, CLI-
        neutral). NUR Modelltext geht in `raw_output`; alles andere an den Waechter
        (`notiere_ereignis` verbucht nur Modellantworten, Werkzeug/Struktur/Fehler
        bleiben aussen vor). Ein getyptes Fehlerereignis armiert zusaetzlich den
        Sofort-Stopp; ein UNBEKANNTES/unparsebares Ereignis armiert den (nicht
        stoppenden) Unauswertbar-Merker auf dem Puls (End-Status fail-closed in
        `cmd_run`). Fuer opencode ist ein getyptes `error`-Ereignis der Fehler, fuer
        claude ein `result` mit `is_error:true` — beide landen als PROVIDER/LOCAL_ERROR
        auf DEMSELBEN Pfad hier, ohne opencode-Semantik zu brechen."""
        if ereignis is None:
            return
        if fakten is not None and ereignis.kind == adapter_puls.KIND_UNKNOWN:
            if fakten.kandidat and unauswertbar_art is None:
                if fakten.zusatz_beleg is None:
                    fakten.zusatz_beleg = _unauswertbar_beleg(ereignis.text, fakten=fakten)
                if puls is not None:
                    puls.notiere_ereignis(ereignis)
                return  # provisional: final completion gate decides E3
        if fakten is not None and ereignis.kind != adapter_puls.KIND_UNKNOWN:
            sid = fakten.zeilen_sitzung
            if fakten.sitzung is None and isinstance(sid, str) and sid:
                fakten.sitzung = sid
        if cli == "pi" and isinstance(ereignis, _PiEreignis) and puls is not None:
            if ereignis.assistant:
                # Last assistant wins, E0/plan Ea: a provider error may be retried.
                if not _strukturierter_fehler["treffer"]:
                    puls.lauf_strukturierter_fehler = _ist_fehler_ereignis(ereignis)
                    puls.strukturierter_fehler_text = ereignis.text if puls.lauf_strukturierter_fehler else ""
                    puls.strukturierter_fehler_art = "provider" if puls.lauf_strukturierter_fehler else ""
                puls.pi_thinking = ereignis.thinking
                puls.pi_stop_reason = ereignis.status
                puls.pi_aborted = ereignis.aborted
                puls.pi_settled = False
            if ereignis.settled:
                puls.pi_settled = True
                puls.pi_aborted = ereignis.aborted or getattr(puls, "pi_aborted", False)
        if ereignis.ist_modellantwort():
            # Reissleine: der Verdikt-Kanal traegt ausschliesslich Modelltext,
            # byte-getreu in Ereignis-Reihenfolge zusammengesetzt (keine
            # kuenstliche Trennung, keine Doppel-Antwort).
            puffer["stdout"].append(ereignis.text)
        if puls is not None:
            # Setzt `antwort_begonnen` GENAU beim ERSTEN model_text; tool_use/
            # step_*/error sind keine Modellantwort und beruehren die Kennung nicht.
            puls.notiere_ereignis(ereignis)
        if _ist_fehler_ereignis(ereignis):
            # Pi provider errors may recover via native retry; do not kill them.
            if not (cli == "pi" and getattr(ereignis, "assistant", False)):
                _strukturierter_fehler["treffer"] = True
            if puls is not None:
                # SYS-HERKUNFT-01 E2/E3 fail-closed (Audit-Runde 2, symmetrisch zum
                # `lauf_unauswertbar`-Merker gleich unten): der lokale
                # `_strukturierter_fehler["treffer"]` treibt AUSSCHLIESSLICH den
                # In-Schleifen-Sofort-Kill (`~1596`). Endet der Fremdprozess selbst
                # mit returncode 0 ZWISCHEN zwei Polls (nach `text` + `error`),
                # verlaesst die `while proc.poll() is None`-Schleife OHNE den
                # Fehler-Kill -> returncode bliebe 0, und ein gesehener getypter
                # Fehler ginge in `cmd_run` still als `ok` mit Teil-Antwort durch
                # (Bauplan §116, Konzept §11). Der Merker reist deshalb ZUSAETZLICH
                # auf dem Puls (dem gemeinsamen Zustands-Objekt Lauf<->Aufrufer):
                # `cmd_run` erzwingt daraus fail-closed `run_error`, UNABHAENGIG von
                # returncode/Kill. Der Sofort-Kill bleibt der schnelle Normalpfad;
                # dies ist allein die Absicherung fuer das Rennen. Merkername
                # CLI-neutral (E3): `cmd_run` uebersetzt ihn per CLI in den benannten
                # `abbruch_grund` (bei Claude native Endabsage: kontingent_erschoepft,
                # sonst claude_result_is_error; OpenCode unveraendert).
                puls.lauf_strukturierter_fehler = True
                # SYS-PRUEFER-ROBUST-01 W-D2-ADAPTER: den WORTLAUT + die ART des
                # getypten Anbieter-/Lokal-Fehlers additiv festhalten — notbremse-
                # unabhaengig, gespeist AUSSCHLIESSLICH aus dem bereits getypten
                # `type=="error"`-Ereignis (`_opencode_ereignis_aus_zeile`:
                # text = data.message | err.name), NIE aus rohem stdout/stderr. Der
                # Musterabgleich bleibt in gegencheck.py (Import-Zyklus-Regel); der
                # Adapter liefert nur den rohen, kind-sicheren Fakt. Die Art trennt
                # KIND_PROVIDER_ERROR (Fehler MIT statusCode -> "provider") von
                # KIND_LOCAL_ERROR ("local"), damit der Gegencheck den Kontingent-
                # Match nur bei "provider" auswertet (Verfeinerung A). Dynamische
                # Zusatz-Attribute auf der Puls-Instanz, analog zu
                # `lauf_strukturierter_fehler` — adapter_puls.py bleibt unediert.
                # Eine belegte Claude-Endabsage samt Herkunft/Text verriegeln;
                # spaetere allgemeine Fehler duerfen ihren Beleg nicht ersetzen.
                if not getattr(puls, "claude_kontingent_erschoepft", False):
                    puls.strukturierter_fehler_text = (
                        ereignis.text or getattr(ereignis, "status", None) or "")
                    puls.strukturierter_fehler_art = (
                        "provider"
                        if ereignis.kind == adapter_puls.KIND_PROVIDER_ERROR
                        else "local")
                if cli == "claude" and isinstance(ereignis, _ClaudeKontingentAbsage):
                    puls.claude_kontingent_erschoepft = True
        if ereignis.kind == adapter_puls.KIND_UNKNOWN and puls is not None:
            # SYS-HERKUNFT-01 E2/E3 fail-closed (Audit-Nachbesserung): ein unbekanntes/
            # unparsebares Ereignis im STRUKTURIERTEN Strom (opencode/claude) — nur dort
            # laeuft `_verbuche_strukturiertes_ereignis`, der `unstrukturiert`-Notbetrieb
            # (KIND_UNSTRUKTURIERT, andere Naht) kommt hier NIE an — macht das
            # Lauf-ENDE nicht mehr sicher bestimmbar: der erste fuer das Endergebnis
            # relevante Parsefehler macht die Auswertung unverlaesslich (Bauplan
            # §116, Konzept §11). BEWUSST KEIN Sofort-Stopp (fail-closed abgewogen):
            # anders als ein GETYPTES Fehlerereignis (provider/local) ist eine
            # unbekannte Zeile KEIN Beweis eines Anbieter-/Lokalfehlers — der Prozess
            # kann legitim weiterarbeiten, und ein Baum-Kill auf die erste Stoerzeile
            # risikierte, einen gesunden Lauf abzuschneiden. Fail-closed wird deshalb
            # am AUSGANG erzwungen: der End-Status wird in `cmd_run` zu run_error,
            # unabhaengig von returncode/stdout (nie ein stilles ok mit Teil-Antwort).
            # Der Merker reist auf dem Puls (dem gemeinsamen Zustands-Objekt
            # Lauf<->Aufrufer); die Sofort-Stopp-Mechanik fuer echte Fehlerereignisse
            # (`_strukturierter_fehler`) bleibt unberuehrt. Merkername CLI-neutral
            # (E3): `cmd_run` uebersetzt ihn per CLI in den benannten `abbruch_grund`.
            puls.lauf_unauswertbar = True
            # W-KONT-ADAPTER-1 S1: den Diagnose-Satz zum ERSTEN unauswertbaren
            # Ereignis dieses Laufs festhalten (Muster `strukturierter_fehler_text`;
            # dynamisches Attribut, adapter_puls.py bleibt unberuehrt). Weitere
            # unauswertbare Ereignisse desselben Laufs ueberschreiben ihn NICHT —
            # `cmd_run` schreibt ihn als `abbruch_beleg` statt "".
            if getattr(puls, "unauswertbar_beleg", None) is None:
                puls.unauswertbar_beleg = _unauswertbar_beleg(
                    ereignis.text, unauswertbar_art, fakten=fakten)

    def _merke_opencode_ende(zeile):
        """Ticket #1267: die EINE Stelle fuer Bedingung (2) bei opencode — fuer
        vollstaendige Zeilen (`_speise_jsonl`) UND die Restzeile am Stromende
        (`_lies`) gleich (Audit-Runde 2). Sauberes Ende ist ein `step_finish`
        mit `reason=="stop"` NACH der geduldeten Zeile; massgeblich ist die
        LETZTE Zeile des Stroms: jede weitere Zeile danach (`step_start` = neuer
        Schritt, `step_finish` mit anderem Grund, `text`, `tool_use`, `error`,
        Unbekanntes) nimmt das saubere Ende zurueck (Audit-Runde 1). Belegt am
        Fixture `cli_struct_20260901_case1_tool_stdout.jsonl`: `tool_use` ->
        `step_finish(tool-calls)` -> `step_start` -> `text` -> `step_finish(stop)`
        als letztes Ereignis. Der Schwanz der geduldeten Zeile kommt hier nie an
        (beide Aufrufer verwerfen ihn vorher)."""
        if _ueberlang["aufgetreten"] and cli == "opencode":
            _ueberlang["result_sauber"] = _opencode_step_finish_stop(zeile)

    def _pi_ueberlange_zeile(zeile):
        """One limit for complete lines and chunked lines, never for history size.

        PI_ZEILE_MAX stays 1048576 bytes (source/consequence at the constant).
        Discard only anchored first-key agent_end/tool_execution_update/
        tool_execution_end/turn_end or message_start/message_end followed by
        message with role=toolResult first. Keep a typed heartbeat, not payload;
        discarded tool_execution_end loses approved success evidence, but
        pending foreign reads are recorded conservatively. Count discarded tool ends
        on the pulse; cmd_run reports one summary after its error messages.
        Embedded type strings, assistant answers and unknown layouts stay loud.
        """
        if cli != "pi" or len(zeile.encode("utf-8", "replace")) <= PI_ZEILE_MAX:
            return False
        if fakten is not None:
            # This path deliberately precedes JSON decoding (possibly only a
            # prefix exists). Diagnose THIS line, never stale preceding facts.
            fakten.zeilen_sitzung = None
            _ueberlang_kopf_fakten(zeile, fakten)
            fakten.werkzeug_fakten_luecke = "zeile_zu_lang"
            fakten.kandidat = False
        m = re.match(
            r'^\s*\{\s*"type"\s*:\s*(?:'
            r'"(agent_end|tool_execution_update|tool_execution_end|turn_end)"\s*[,}]'
            r'|"(message_start|message_end)"\s*,\s*"message"\s*:\s*\{\s*'
            r'"role"\s*:\s*"toolResult"\s*[,}])', zeile)
        if m:
            typ = m.group(1) or m.group(2)
            if typ == "tool_execution_end":
                kopf = _pi_werkzeug_end_kopf(zeile)
                if fakten is not None and kopf is not None:
                    _pi_gate_antwort(fakten, *kopf)
                if puls is not None and hasattr(puls, "papier_leseprotokoll"):
                    puls.papier_leseprotokoll.verworfene_pi_werkzeug_zeile(zeile)
                if puls is not None:
                    puls.pi_verworfen_anzahl = getattr(puls, "pi_verworfen_anzahl", 0) + 1
            werkzeug = typ in ("tool_execution_update", "tool_execution_end")
            _verbuche_strukturiertes_ereignis(_PiEreignis(
                kind=adapter_puls.KIND_TOOL if werkzeug else adapter_puls.KIND_ACTIVITY,
                source=adapter_puls.SOURCE_TOOL if werkzeug else adapter_puls.SOURCE_CLI,
                stream=adapter_puls.STREAM_STDOUT, status=typ))
        else:
            _verbuche_strukturiertes_ereignis(adapter_puls.LaufEreignis(
                kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
                stream=adapter_puls.STREAM_STDOUT, text=zeile),
                unauswertbar_art="pi_antwort_zu_lang")
            if puls is not None:
                puls.pi_antwort_zu_lang = True
        return True

    def _speise_jsonl(text):
        """Rohtext-Happen in vollstaendige JSONL-Zeilen zerlegen und typen.
        Unvollstaendiger Rest bleibt im Restpuffer bis zum naechsten `\\n`;
        reisst er den Deckel, wird er fail-closed verworfen (nie unbegrenzt
        gehalten, nie geraten). Deckel: JSONL_RESTPUFFER_MAX, fuer Pi
        PI_ZEILE_MAX (ganze Antwort in einer Zeile, D5). Der Zeilentyper wird per
        CLI gewaehlt (`_ereignis_aus_zeile`), die Verbuchung ist CLI-neutral."""
        if puls is not None and hasattr(puls, "code_review_stream"):
            review_zeilen = (_review_rest["stdout"] + text).split("\n")
            _review_rest["stdout"] = review_zeilen.pop()
            puls.code_review_stream.extend(z for z in review_zeilen if z.strip())
        if _pi_zeilen_schwanz["aktiv"]:
            # Discard only until THIS line ends; never parse a payload fragment
            # as a new event (also applies to a rejected overlong answer).
            _kopf, ende, text = text.partition("\n")
            if not ende:
                return
            _pi_zeilen_schwanz["aktiv"] = False
        if _bild_echo_schwanz["aktiv"]:
            _kopf, ende, text = text.partition("\n")
            if not ende:
                return
            _bild_echo_schwanz["aktiv"] = False
        puffer_str =_jsonl_rest["stdout"] + text
        zeilen = puffer_str.split("\n")
        _jsonl_rest["stdout"] = zeilen.pop()      # unterminierter Rest
        if _ueberlang["aktiv"]:
            # Der Schwanz einer bereits geduldeten ueberlangen Zeile: der ERSTE
            # Eintrag gehoert noch zu ihr (er beginnt mitten in der Zeile) und
            # wird verworfen, sobald ein Zeilenende kam. Ohne `\n` laeuft der
            # Schwanz weiter — dann nichts typen (der Deckel unten raeumt ihn).
            if zeilen:
                zeilen.pop(0)
                _ueberlang["aktiv"] = False
        for zeile in zeilen:
            if zeile.strip():
                if _pi_ueberlange_zeile(zeile):
                    continue
                if stdin_stufen is not None and not stdin_stufen.zeile(zeile):
                    if puls is not None:
                        puls.notiere_ereignis(adapter_puls.LaufEreignis(
                            kind=adapter_puls.KIND_ACTIVITY,
                            source=adapter_puls.SOURCE_CLI,
                            stream=adapter_puls.STREAM_STDOUT, text=""))
                    continue
                if puls is not None and hasattr(puls, "pi_werkzeug_spur"):
                    puls.pi_werkzeug_spur.zeile(zeile)
                    puls.pi_verbrauch.zeile(zeile)
                if puls is not None and hasattr(puls, "agy_verbrauch"):
                    puls.agy_verbrauch.zeile(zeile)
                if puls is not None and hasattr(puls, "opencode_verbrauch"):
                    puls.opencode_verbrauch.zeile(zeile)
                if puls is not None and hasattr(puls, "papier_leseprotokoll"):
                    puls.papier_leseprotokoll.zeile(zeile)
                if fakten is not None:
                    fakten.kandidat = False
                _verbuche_strukturiertes_ereignis(_ereignis_aus_zeile(cli, zeile, fakten=fakten))
                # Bedingung 2: ein sauberes `result` zaehlt NUR, wenn es NACH der
                # geduldeten Zeile kommt (`aufgetreten` vorher gesetzt).
                if (_ueberlang["aufgetreten"] and cli == "claude"
                        and _claude_result_ohne_fehler(zeile)):
                    _ueberlang["result_sauber"] = True
                    # E2: war eine geduldete Zeile vom Typ `assistant`, hat der
                    # Lauf ihren Modelltext NICHT — das saubere `result` traegt
                    # die Endantwort im gleichnamigen Feld. Den Ersatz-Text
                    # festhalten (Composition am Lauf-Ende in `_spawn`); nichts
                    # tauschen, solange es keinen belegsaessigen Ersatz gibt.
                    if _ueberlang["assistant"]:
                        _ueberlang["ersatz"] = _claude_result_text(zeile)
                _merke_opencode_ende(zeile)
        rest = _jsonl_rest["stdout"]
        # D5 (Audit R1): Pi liefert die GANZE Antwort in EINER message_end-Zeile.
        # Der 128-KiB-Deckel der Deltas-CLIs wuerde eine gueltige lange Antwort
        # als `unknown` verwerfen. Pi bekommt deshalb PI_ZEILE_MAX (Wert/Quelle/
        # Konsequenz am Konstanten-Ort) und einen EIGENEN Grund.
        # B4 (Audit R1 #1508): agy liefert die ganze Antwort samt Usage in EINER
        # `result`-Zeile — derselbe Fall wie pi, derselbe Deckel (Wert/Quelle/
        # Konsequenz bei PI_ZEILE_MAX). Darueber: generischer `zeile_zu_lang`.
        deckel = PI_ZEILE_MAX if cli in ("pi", "agy") else JSONL_RESTPUFFER_MAX
        if len(rest.encode("utf-8", "replace")) > deckel:
            if fakten is not None:
                fakten.werkzeug_fakten_luecke = "zeile_zu_lang"
                _ueberlang_kopf_fakten(rest, fakten)
            if (getattr(stdin_stufen, "bilder", None)
                    and stdin_stufen.phase == "echt"
                    and _claude_anfang_ist_user(rest)):
                # #5795: Echo der eigenen Bild-Nachricht. Bis zum Zeilenende
                # verwerfen (nie halten); der Deckel selbst bleibt. Probe-Phase
                # und Laeufe ohne Bild brechen weiter ab.
                _bild_echo_schwanz["aktiv"] = True
                _jsonl_rest["stdout"] = ""
                if puls is not None:
                    puls.notiere_ereignis(adapter_puls.LaufEreignis(
                        kind=adapter_puls.KIND_ACTIVITY,
                        source=adapter_puls.SOURCE_CLI,
                        stream=adapter_puls.STREAM_STDOUT, text=""))
                return
            if stdin_stufen is not None:
                # Bestehender Parser-Deckel: ohne auswertbare Zeile kein Nachweis.
                stdin_stufen.abbrechen("JSON-Zeile ueber bestehendem Parser-Deckel")
                _jsonl_rest["stdout"] = ""
                return
            if _ueberlang["aktiv"]:
                # Schwanz derselben geduldeten Zeile reisst erneut den Deckel:
                # verwerfen, KEIN zweites unbekanntes Ereignis, Speicher frei.
                _jsonl_rest["stdout"] = ""
                return
            if cli == "pi":
                _pi_ueberlange_zeile(rest)
                _pi_zeilen_schwanz["aktiv"] = True
                _jsonl_rest["stdout"] = ""
                return
            if ((cli == "claude" and (_claude_anfang_ist_user(rest)
                                      or _claude_anfang_ist_assistant(rest)))
                    or (cli == "opencode"
                        and _opencode_anfang_ist_tool_use(rest))):
                # S2-L Weg (ii) + SYS-GRAPH-PFLEGE-02 E2: ueberlange claude-Zeile
                # vom Typ `user` ODER `assistant` eng dulden — dieselbe Mechanik,
                # dasselbe Muster (erstes Schluessel-Wert-Paar), dieselben
                # Bedingungen. Bedingung (1) ist hier belegt; (2) `result` ohne
                # `is_error` danach und (3) Rueckgabewert 0 prueft `cmd_run`.
                # Ohne beide endet der Lauf wie heute run_error mit Fall-Art
                # `zeile_zu_lang`.
                # Rest-Risiko (Karte (d)): ein Fehler, den claude NUR in einer
                # ueberlangen Zeile meldet und danach mit sauberem `result` und
                # Rueckgabewert 0 endet, ginge durch — begrenzt durch die
                # Pflicht-Quittung des Aufrufers und die Vorrang-Kette.
                # E2-Besonderheit `assistant`: sie trug MODELLTEXT; ihr Text
                # kommt nachher aus dem `result` (Merker unten), nie geraten.
                # Ticket #1267: opencode `tool_use` laeuft durch dieselbe
                # Mechanik (Bedingung 2 dort: `step_finish` mit `reason=="stop"`);
                # `tool_use` traegt keinen Modelltext -> `assistant` bleibt aus.
                _ueberlang["aktiv"] = True
                # K1: der Merker gilt JE geduldeter Zeile — eine neue ueberlange
                # Zeile setzt ihn zurueck, sonst deckte ein `result` der ersten
                # Zeile eine spaetere ohne `result` mit ab.
                _ueberlang["result_sauber"] = False
                _ueberlang["ersatz"] = ""
                if cli == "claude" and _claude_anfang_ist_assistant(rest):
                    # E2: der Verlust eines Modelltexts gilt bis Lauf-Ende.
                    _ueberlang["assistant"] = True
                if not _ueberlang["aufgetreten"]:
                    _ueberlang["aufgetreten"] = True
                    _ueberlang["erste_bytes"] = len(
                        rest.encode("utf-8", "replace"))
                    # K2: den Beleg der ueberlangen Zeile GETRENNT halten (nicht in
                    # `unauswertbar_beleg`, das dem ersten ANDEREN Ereignis gehoert)
                    # und festhalten, ob ein anderes unauswertbares Ereignis bereits
                    # davor kam — `cmd_run` waehlt danach den chronologisch ersten.
                    _ueberlang["beleg"] = _unauswertbar_beleg(
                        rest, "zeile_zu_lang", fakten=fakten)
                    _ueberlang["anderes_zuerst"] = (
                        puls is not None
                        and getattr(puls, "unauswertbar_beleg", None) is not None)
                _ueberlang["anzahl"] += 1
                if fakten is not None:
                    fakten.werkzeug_fakten_luecke = "zeile_zu_lang"
                _jsonl_rest["stdout"] = ""
                return
            _verbuche_strukturiertes_ereignis(adapter_puls.LaufEreignis(
                kind=adapter_puls.KIND_UNKNOWN, source=adapter_puls.SOURCE_UNKNOWN,
                stream=adapter_puls.STREAM_STDOUT, text=rest),
                unauswertbar_art="zeile_zu_lang")
            _jsonl_rest["stdout"] = ""

    def _lies(name):
        strom = getattr(proc, name, None)
        if strom is None:
            return
        dekoder = codecs.getincrementaldecoder("utf-8")("replace")
        jsonl = _strukturiert_stdout and name == "stdout"
        # E4-NACHZUG (belegter Produktionsdefekt, MEMO_Pruefer-Ausfaelle.md:672):
        # Bei einem STRUKTURIERT angebundenen CLI (opencode/claude/agy) kommt der
        # echte Fehler als getyptes stdout-Ereignis (Sofort-Stopp); sein stderr ist
        # Debug-Rauschen und darf den Signal-/Wiederholungs-Riegel NICHT fuettern —
        # deshalb als `strukturiert_stderr` (in RIEGEL_STOPP_AUSGESCHLOSSEN: nur
        # Aktivitaet, kein Riegel). NUR stderr erreicht `fuettere`, wenn strukturiert
        # (stdout laeuft ueber den JSONL-Parser); ist der CLI NICHT strukturiert,
        # bleibt es der echte `unstrukturiert`-Notbetrieb mit aktivem Riegel.
        notbetrieb_kind = (adapter_puls.KIND_STRUKTURIERT_STDERR
                           if _strukturiert_stdout
                           else adapter_puls.KIND_UNSTRUKTURIERT)
        try:
            while True:
                roh = strom.read(LESE_CHUNK)
                if not roh:
                    break
                text = dekoder.decode(roh)
                if not text:
                    continue
                if jsonl:
                    # strukturierter Zweig (E2 opencode / E3 claude): stdout ist JSONL
                    # -> strukturiert typen, KEIN puls.fuettere (kein Wortlisten-Raten
                    # hinter dem Parser).
                    _speise_jsonl(text)
                    continue
                puffer[name].append(text)
                if puls is not None:
                    puls.fuettere(name, text, kind=notbetrieb_kind)
                    # SYS-HERKUNFT-01 E1-Naht (weiterhin fuer stderr; bei einem
                    # nicht strukturierten CLI auch fuer stdout): der Happen ist
                    # ehrlich `unstrukturiert`/`strukturiert_stderr` (keine
                    # Modellantwort, setzt `antwort_begonnen` NICHT). Fuer
                    # opencode-/claude-/agy-stdout ist diese Naht durch den
                    # JSONL-Parser oben ERSETZT, nicht ergaenzt.
                    puls.notiere_ereignis(adapter_puls.LaufEreignis(
                        kind=notbetrieb_kind,
                        source=adapter_puls.SOURCE_UNKNOWN,
                        stream=name, text=text))
        except (OSError, ValueError):      # Strom geschlossen / Prozess weg
            pass
        finally:
            try:
                rest = dekoder.decode(b"", True)
                if rest:
                    if jsonl:
                        _speise_jsonl(rest)
                    else:
                        puffer[name].append(rest)
                        if puls is not None:
                            puls.fuettere(name, rest, kind=notbetrieb_kind)
            except Exception:
                pass
            # Lauf-Ende: ein unvollstaendig gebliebener JSONL-Rest ist nicht sicher
            # auswertbar -> fail-closed als `unknown` (nie als halbe Modellantwort).
            if jsonl and puls is not None and hasattr(puls, "code_review_stream"):
                if _review_rest["stdout"].strip():
                    puls.code_review_stream.append(_review_rest["stdout"])
                _review_rest["stdout"] = ""
            if jsonl and _jsonl_rest["stdout"].strip():
                if stdin_stufen is not None:
                    # Ohne Zeilenende kein belastbarer Proben-Nachweis.
                    stdin_stufen.abbrechen("unvollstaendige JSON-Zeile am Stromende")
                    _jsonl_rest["stdout"] = ""
                elif _ueberlang["aktiv"]:
                    # Der Rest ist der Schwanz der zuletzt geduldeten ueberlangen
                    # Zeile (kein Zeilenende mehr erreicht) -> verwerfen, KEIN
                    # zweites unbekanntes Ereignis.
                    _jsonl_rest["stdout"] = ""
                else:
                    # W-KONT-ADAPTER-1 S1: der Rest am Stromende ist eine eigene
                    # Fall-Art (`rest_am_stromende`), nicht `zeile_zu_lang`.
                    if puls is not None and hasattr(puls, "pi_werkzeug_spur"):
                        puls.pi_werkzeug_spur.zeile(_jsonl_rest["stdout"])
                        puls.pi_verbrauch.zeile(_jsonl_rest["stdout"])
                    if puls is not None and hasattr(puls, "agy_verbrauch"):
                        puls.agy_verbrauch.zeile(_jsonl_rest["stdout"])
                    if puls is not None and hasattr(puls, "opencode_verbrauch"):
                        puls.opencode_verbrauch.zeile(_jsonl_rest["stdout"])
                    if puls is not None and hasattr(puls, "papier_leseprotokoll"):
                        puls.papier_leseprotokoll.zeile(_jsonl_rest["stdout"])
                    _verbuche_strukturiertes_ereignis(_ereignis_aus_zeile(
                        cli, _jsonl_rest["stdout"], fakten=fakten),
                        unauswertbar_art="rest_am_stromende")
                    _merke_opencode_ende(_jsonl_rest["stdout"])
                    _jsonl_rest["stdout"] = ""
            if jsonl and stdin_stufen is not None:
                stdin_stufen.strom_ende()
            try:
                strom.close()
            except Exception:
                pass

    def _fuettere_stdin():
        try:
            if stdin_stufen is not None and proc.stdin is not None:
                stdin_stufen.schreibe(proc.stdin, prompt_text)
            elif proc.stdin is not None and prompt_text:
                proc.stdin.write(prompt_text.encode("utf-8", "replace"))
                proc.stdin.flush()
        except (OSError, ValueError):      # Kind schon weg -> nicht fatal
            if stdin_stufen is not None:
                stdin_stufen.abbrechen("stdin vorzeitig geschlossen")
        finally:
            try:
                if proc.stdin is not None:
                    proc.stdin.close()     # EOF (Haengerschutz, unveraendert)
            except Exception:
                pass

    threads = [threading.Thread(target=_fuettere_stdin, daemon=True)]
    for name in ("stdout", "stderr"):
        threads.append(threading.Thread(target=_lies, args=(name,), daemon=True))
    for t in threads:
        t.start()

    def _einsammeln():
        if stdin_stufen is not None:
            for t in threads[1:]:
                t.join(timeout=10)
            stdin_stufen.strom_ende()
        for t in threads:
            t.join(timeout=10)
        err = "".join(puffer["stderr"])
        if cli == "agy":
            # Nach stdout verbuchen: ein lokales ERROR-result darf den belegten
            # Anbieterfehler nicht durch Thread-Reihenfolge entwerten. Vorhandener
            # stderr-Puffer, auch ohne abschliessendes LF; kein neues Limit.
            fehler = None
            for zeile in err.splitlines():
                ev = _agy_stderr_ereignis_aus_zeile(zeile)
                if ev is not None and (fehler is None
                        or ev.kind == adapter_puls.KIND_PROVIDER_ERROR):
                    fehler = ev
            _verbuche_strukturiertes_ereignis(fehler)
        return "".join(puffer["stdout"]), err

    def _puls_schreiben():
        if puls_datei and puls is not None:
            adapter_puls.schreibe_puls(puls_datei, puls)

    t0 = time.monotonic()
    # SOFORT einen ersten Puls schreiben, nicht erst nach `puls_intervall`
    # (Fix-Runde 4): darin steht die Fremd-CLI-PID, und der Aufrufer braucht
    # sie ab der ERSTEN Sekunde — ein Abbruch in der Anlaufphase ist genau der
    # Fall, in dem der Enkel sonst unadressiert weiterlaeuft.
    _puls_schreiben()
    letzter_puls = t0
    while proc.poll() is None:
        jetzt = time.monotonic()
        if stdin_stufen is not None and stdin_stufen.fehler is not None:
            _kill_tree(proc)
            break
        if puls is not None and puls.pruefe() is not None:
            # Zustands-Riegel hat gegriffen -> DERSELBE Baum-Kill wie beim
            # Timeout. Der Grund selbst steht im `puls` (der Aufrufer holt
            # ihn dort ab) und geht auf dem NORMALEN Rueckweg raus.
            if stdin_stufen is not None and stdin_stufen.phase == "probe":
                stdin_stufen.abbrechen("Puls-Riegel vor Probe-Ende")
            _kill_tree(proc)
            break
        if _strukturierter_fehler["treffer"]:
            # SYS-HERKUNFT-01 E2: ein getyptes Fehlerereignis (top-level `error`)
            # ist SOFORT stoppbar — derselbe Baum-Kill, ohne aufs Stille-Budget zu
            # warten. `raw_output` bleibt leer (der Fehler war nie Modelltext), der
            # Lauf endet nicht falsch-gruen (returncode != 0 -> run_status run_error).
            _kill_tree(proc)
            break
        if timeout and (jetzt - t0) >= timeout:
            _kill_tree(proc)
            out, err = _einsammeln()
            _puls_schreiben()
            raise subprocess.TimeoutExpired(argv, timeout, output=out,
                                            stderr=err)
        if puls_datei and (jetzt - letzter_puls) >= puls_intervall:
            _puls_schreiben()
            letzter_puls = jetzt
        time.sleep(POLL_TAKT_S)
    out, err = _einsammeln()
    # SYS-GRAPH-PFLEGE-02 E2: eine geduldete ueberlange `assistant`-Zeile trug
    # MODELLTEXT — ihren Text hat der Zeilenstrom danach NICHT mehr. Der Ersatz
    # kommt nur belegt: ein sauberes `result` nach ihr (Merker `ersatz`) traegt
    # die Endantwort im gleichnamigen Feld (Claude-Stream-Vertrag, an den
    # Fixture-Zeilen gemessen). Der Result-Text ist die massgebliche Endantwort
    # und ersetzt auch abweichende Zwischenmeldungen komplett und doppelfrei.
    # Ohne Antworttext bleibt die Duldung ungueltig (Pruefung in `cmd_run`).
    # Die End-Gates (Bedingung 2/3, Vorrang-Kette in `cmd_run`) sind hiervon
    # unberuehrt: der Kanal bekommt, was belegt da ist; die Einordnung urteilt
    # darueber wie heute.
    # Kein Antworttext (leer/nur Leerraum) ist KEIN Ersatz: dann bleibt der
    # bisherige Kanal stehen und `ueberlang_antwort_vollstaendig` (unten) macht
    # den Lauf fail-closed. Ein Leerraum-`result` ueberschreibt also nichts.
    if (cli == "claude" and _ueberlang["assistant"]
            and _ueberlang["ersatz"].strip()):
        out = _ueberlang["ersatz"]
    _puls_schreiben()
    # W-KONT-ADAPTER-1 S2-L: den Duldungs-Zustand an `cmd_run` weiterreichen
    # (dynamische Attribute auf dem Puls, adapter_puls.py bleibt unberuehrt).
    if puls is not None:
        puls.ueberlang_geduldet = _ueberlang["aufgetreten"]
        puls.ueberlang_anzahl = _ueberlang["anzahl"]
        puls.ueberlang_erste_bytes = _ueberlang["erste_bytes"]
        puls.result_sauber_nach_ueberlang = _ueberlang["result_sauber"]
        puls.ueberlang_antwort_vollstaendig = (
            not _ueberlang["assistant"] or bool(_ueberlang["ersatz"].strip()))
        # K2: den Beleg der ueberlangen Zeile und die Chronologie-Orientierung
        # getrennt weiterreichen (adapter_puls.py bleibt unberuehrt).
        puls.ueberlang_beleg = _ueberlang["beleg"]
        puls.ueberlang_anderes_zuerst = _ueberlang["anderes_zuerst"]
    return out, err, proc.returncode


# SYS-HERKUNFT-01 E3 Teil 2: der fruehere agy-End-JSON-Weg (`_agy_json_auspacken`
# + `_agy_stderr_fehlerzeile`, `--output-format json`) ist HIER ersatzlos entfallen.
# agy laeuft jetzt ueber denselben streamenden JSONL-Zweig wie opencode/claude
# (`_agy_ereignis_aus_zeile` -> `_verbuche_strukturiertes_ereignis`); die
# Fail-closed-Pruefung (status != SUCCESS -> run_error, Unbekanntes -> unauswertbar)
# passiert dort, nicht mehr in einem eigenen Auspacker. KEIN Parallelbetrieb End-JSON
# + Stream — der alte Weg bleibt nicht als toter Rumpf stehen (Bauplan E3 §144-179).


# SYS-HERKUNFT-01 E3: die Fail-closed-Merker auf dem Puls sind CLI-neutral
# (`lauf_strukturierter_fehler`/`lauf_unauswertbar`); der benannte `abbruch_grund`
# haengt aber vom Vokabular ab. opencode behaelt EXAKT seine E2-Gruende (externe
# Konsumenten matchen sie), claude bekommt eigene. Kein zweiter Mechanik-Weg — nur
# die Beschriftung des einen Merkers.
_GRUND_STRUKTURIERTER_FEHLER = {
    "opencode": "opencode_strukturierter_fehler",
    "claude": "claude_result_is_error",
    "agy": "agy_result_error",
    "pi": "pi_assistant_error",
}
_GRUND_UNAUSWERTBAR = {
    "opencode": "opencode_unbekanntes_ereignis",
    "claude": "claude_unbekanntes_ereignis",
    "agy": "agy_unbekanntes_ereignis",
    "pi": "pi_unbekanntes_ereignis",
}


def _werkzeug_liste(text):
    """`--claude-werkzeuge "Read,Grep,Glob"` -> ["Read", "Grep", "Glob"].
    Leerer Text = leere Liste = claude ohne eingebaute Werkzeuge (`--tools ""`
    ist laut `claude --help` genau diese Bedeutung) — bewusst erlaubt."""
    return [t.strip() for t in text.split(",") if t.strip()]


def _werkzeug_satz_pruefen(args):
    """Fehlertext, wenn ein Werkzeug-Satz fuer eine CLI ohne gemessenen
    Schalter angegeben ist — sonst None. Laut statt still ignoriert
    (Modellkarten-Regel: kann nicht -> laut melden)."""
    gesetzt = [n for n, w in (("--claude-werkzeuge", getattr(args, "claude_werkzeuge", None)),
                              ("--claude-freigabe", getattr(args, "claude_freigabe", None)),
                              ("--claude-setting-sources", getattr(args, "claude_setting_sources", None)))
               if w is not None and w != []]
    if getattr(args, "claude_code_review", False):
        gesetzt.append("--claude-code-review")
    if gesetzt and getattr(args, "cli", None) != "claude":
        return ("%s gilt nur fuer --cli claude; fuer %r ist kein Werkzeug-"
                "Schalter gemessen — es wird keiner erfunden."
                % (" / ".join(gesetzt), getattr(args, "cli", None)))
    return None


_CODE_REVIEW_SLASH = (r"/code-review medium --max-findings all "
                      r"[0-9a-f]{40,64}\.\.[0-9a-f]{40,64}")


def _code_review_prompt_zulaessig(prompt_text):
    """W-AR-8: genau der gemessene Slash-Aufruf oder er plus fester Zusatz.

    Der Zusatz ist der eine Wortlaut aus `audit_code_review.GEGENPRUEF_ZUSATZ`;
    beide Pfade liegen unter `_runtime/audit/<Zahl>/<Laufkennung>/` mit denselben
    Namen `einwaende.md` und `auftrag.md`. Kein freier Text, keine anderen Pfade.
    """
    if re.fullmatch(_CODE_REVIEW_SLASH + r"\s*", prompt_text) is not None:
        return True
    import audit_code_review
    vor, rest = audit_code_review.GEGENPRUEF_ZUSATZ.split("{einwaende}")
    mitte, nach = rest.split("{auftrag}")
    ordner = r"(?P<gw_ordner>_runtime/audit/\d+/[A-Za-z0-9_-]+/)"
    muster = (re.escape(vor) + ordner + r"einwaende\.md" + re.escape(mitte)
              + r"(?P=gw_ordner)" + r"auftrag\.md" + re.escape(nach))
    return re.fullmatch(_CODE_REVIEW_SLASH + muster + r"\s*", prompt_text) is not None


# --------------------------------------------------------------------------- #
# Dienst-Sperre fuer opencode-Laeufe (W-LADELAST-1, BAUPLAN_SYS-LADELAST-01)
# --------------------------------------------------------------------------- #
# Jeder opencode-Lauf, den der Adapter startet, bekommt die FREMDEN MCP-Dienste
# abgeschaltet: fremd = (mcp-Schluessel der globalen opencode-Einstellung) −
# (mcp-Schluessel der Projekt-Einstellung am Lauf-Ort). Die Liste wird
# abgeleitet, nie getippt — ein neuer globaler Dienst ist automatisch mit aus.
# Transport: Kind-Env `OPENCODE_CONFIG_CONTENT` (hoechster Vorrang in opencodes
# Merge-Ordnung, KONZEPT_SYS-LOKAL-LLM-01:78) mit `{"mcp": {<n>: {"enabled":
# false}}}`. Am Ende des Kind-Env-Aufbaus kommt bei Mitschrift das OTEL-Plugin
# hinzu (auch ohne Sperre); ein Treue-Overlay behaelt seine Gate-Plugins.
# Projekt-`permission`/Plugins bleiben durch opencodes Konfig-Merge erhalten.
#
# Quellen (Wert + Quelle + Konsequenz, P0 „keine stillen Limits"):
#   * global: `<Heim>/.config/opencode/` `opencode.json` + `opencode.jsonc`
#     (Router-Entscheid W-LADELAST-1: die opencode-Doku nennt `config.json`
#     nicht -> nicht gelesen). Heim = das Heim, das das KIND sieht
#     (`_opencode_global_dir`): Windows USERPROFILE reicht `clean_child_env`
#     durch -> `Path.home()`; POSIX HOME reicht es durch, ersetzt es aber durch
#     das Konto-Heim (`echtes_home()`, #1301 PA-2: HOME kann auf einen Wegwerf-
#     Ordner zeigen). Reicht eine Attrappe HOME nicht durch -> Benutzer-Datenbank
#     (`getpwuid`), wie ein Prozess ohne HOME. Unbestimmbar -> Abbruch.
#   * Projekt: vom Lauf-Ort aufwaerts bis zur Git-Wurzel (Ebene mit `.git`,
#     Ordner ODER Datei = Worktree; ohne Git bis zur Laufwerkswurzel), je Ebene
#     `opencode.json` + `opencode.jsonc`; Projekt-Schluessel werden VEREINIGT,
#     ein Projekt-Dienst wird nie ueberstimmt.
#   * Bekannte Grenzen (bewusst, laut): `.opencode/opencode.json(c)` wird NICHT
#     gelesen (in diesem Repo liegt dort keine Konfig-Datei); `XDG_CONFIG_HOME`
#     und `OPENCODE_CONFIG` werden nicht ausgewertet — beide reicht
#     `clean_child_env` dem Kind ohnehin nicht durch.
#
# Geheimnis-Haltung (P0): gelesen werden die Dateien nur, um die Schluessel-
# NAMEN unter `mcp` zu behalten; der Rest wird sofort verworfen. Kein Inhalt in
# Log, Envelope oder Fehlertext — hoechstens Datei-Name + Zeilennummer.
OPENCODE_KONFIG_DATEIEN = ("opencode.json", "opencode.jsonc")
DIENST_SPERRE_ENV = "OPENCODE_CONFIG_CONTENT"
# Quelle: Projekt-opencode.json:66-68. Absichtlich eine Adapter-Konstante:
# Plugin-Laden darf keine Projekt-Konfig am Lauf-Ort oder im Adapter-Repo brauchen.
OPENCODE_OTEL_PLUGIN = "@devtheops/opencode-plugin-otel"
JSON5_INSTALL_ZEILE = "python -m pip install json5"


def _opencode_v2_gate(root=None):
    """Fail closed before spawning OpenCode: manifest, import and registration.

    This is a local Node probe, not an OpenCode/model invocation. 30 s is the
    existing JS gate test's hang guard; expiration refuses startup, never opens
    the gate. The host's eventual plugin load is separately covered live.
    """
    root = Path(root) if root is not None else _REPO_ROOT
    plugin = root / ".opencode" / "plugins" / "ks_gate_hook"
    try:
        manifest = json.loads((plugin / "package.json").read_text(encoding="utf-8"))
        entry = plugin / "index.js"
        if (not isinstance(manifest, dict)
                or manifest.get("exports") != "./index.js"
                or manifest.get("type") != "module"
                or not entry.is_file()):
            raise ValueError("ungueltiges V2-Manifest")
        node = which("node")
        if not node:
            raise ValueError("Node fuer Gate-Ladeprobe fehlt")
        probe = subprocess.run([
            node, "--input-type=module", "-e",
            'const p=(await import(process.argv[1])).default; '
            'let registered=false; '
            'if(p.id!=="ks-gate-hook") throw Error("gate id"); '
            'await p.setup({location:{directory:process.argv[2]},tool:{hook:(n,f)=>{'
            'if(n==="execute.before" && typeof f==="function") registered=true;}}}); '
            'if(!registered) throw Error("no gate hook");',
            entry.resolve().as_uri(), str(root)],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
            encoding="utf-8", errors="replace", **verborgen_kwargs())
        if probe.returncode:
            raise ValueError("V2-Gate nicht ladbar (Node Exit %s)" % probe.returncode)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise DienstSperreFehler("KS-OpenCode-Gate fehlt oder laedt nicht: %s" % exc) from None
    return plugin.resolve()


class DienstSperreFehler(Exception):
    """Die Dienst-Sperre ist nicht sicher ableitbar -> Lauf startet NICHT
    (fail-closed). Der Text traegt nie Datei-Inhalt, hoechstens Name + Zeile."""


def _kind_heim_variable():
    """Die Heim-Variable, aus der das Betriebssystem-Heim gelesen wird (Python
    `Path.home()` wie node/libuv `os.homedir()`): Windows USERPROFILE, sonst HOME."""
    return "USERPROFILE" if os.name == "nt" else "HOME"


def _opencode_global_dir():
    """Ort der globalen opencode-Einstellung — aufgeloest so, wie das KIND sein
    Heim findet, nicht wie unser Prozess. Ob das Kind die Heim-Variable bekommt,
    entscheidet die Allowlist von `clean_child_env` (abgefragt ueber die
    Funktion selbst, nicht nachgebaut): Windows USERPROFILE wird durchgereicht
    -> `echtes_home()` (Windows `Path.home()`, POSIX das Konto-Heim, gleicher
    Wert wie im Kind); wird HOME NICHT durchgereicht -> das Kind faellt auf die Benutzer-Datenbank zurueck
    (`getpwuid`), also lesen wir dieselbe Quelle. Nicht aufloesbar ->
    DienstSperreFehler (fail-closed, kein stiller Rueckfall). Eigene Funktion,
    damit Tests das Heim umlenken koennen und nie die echte Datei lesen."""
    heim_var = _kind_heim_variable()
    if heim_var in clean_child_env(base={heim_var: "probe"}):
        try:
            heim = echtes_home()
        except (RuntimeError, KeyError):
            raise DienstSperreFehler(
                "Heim des Kindes nicht bestimmbar (%s)" % heim_var) from None
    else:
        try:
            import pwd
            heim_text = pwd.getpwuid(os.getuid()).pw_dir
        except (ImportError, AttributeError, KeyError):
            raise DienstSperreFehler(
                "Heim des Kindes nicht bestimmbar (%s nicht durchgereicht, "
                "Benutzer-Datenbank nicht lesbar)" % heim_var) from None
        if not heim_text:
            raise DienstSperreFehler(
                "Heim des Kindes nicht bestimmbar (%s nicht durchgereicht, "
                "Benutzer-Datenbank ohne Heim)" % heim_var)
        heim = Path(heim_text)
    return heim / ".config" / "opencode"


def _konfig_vorhanden(pfad, art):
    """Existiert `pfad`? Ein nicht pruefbarer Pfad (z.B. Zugriff verweigert) ist
    KEIN „nicht vorhanden" — das waere die stille Lesart, die alles freigibt."""
    try:
        return pfad.exists()
    except OSError:
        raise DienstSperreFehler(
            "%s nicht pruefbar (%s)" % (art, pfad.name)) from None


def _parser_zeile(exc):
    """Zeilennummer aus einer json5-Fehlermeldung (`<name>:<zeile> ...`) — NUR die
    Zahl wird uebernommen, nie der Meldungstext (er kann Inhalt zitieren)."""
    treffer = re.match(r"^[^:\s]*:(\d+)", str(exc))
    if treffer is None:
        return "?"
    return treffer.group(1)


def _mcp_namen(pfad, json5, art):
    """Liest EINE opencode-Einstellung und gibt nur die mcp-Schluesselnamen
    (sortiert) zurueck. Fehlt `mcp`, ist die Menge leer (opencode-Schema: `mcp`
    ist optional). Unlesbar / nicht parsebar / falsche Form -> DienstSperreFehler."""
    try:
        text = pfad.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise DienstSperreFehler(
            "%s nicht lesbar (%s)" % (art, pfad.name)) from None
    try:
        cfg = json5.loads(text)
    except ValueError as exc:
        raise DienstSperreFehler("%s nicht lesbar (%s, Zeile %s)"
                                 % (art, pfad.name, _parser_zeile(exc))) from None
    del text
    if not isinstance(cfg, dict):
        raise DienstSperreFehler(
            "%s nicht lesbar (%s, kein Objekt)" % (art, pfad.name))
    if "mcp" not in cfg:
        return []
    mcp = cfg["mcp"]
    if not isinstance(mcp, dict):
        raise DienstSperreFehler(
            "%s nicht lesbar (%s, `mcp` kein Objekt)" % (art, pfad.name))
    return sorted(mcp.keys())


def _mcp_schalter(pfad, json5, art):
    """Liest EINE opencode-Einstellung und gibt je `mcp`-Schluessel den
    `enabled`-Schalter zurueck (name -> bool). Nur Name + Wahrheitswert, kein
    weiterer Eintrags-Inhalt. Fehlendes `enabled` gilt als AN
    (opencode-Schema-Vorgabe); nur der ausdrueckliche Wert `false` schaltet aus.
    Unlesbar / nicht parsebar / falsche Form -> DienstSperreFehler (wie
    `_mcp_namen`)."""
    try:
        text = pfad.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise DienstSperreFehler(
            "%s nicht lesbar (%s)" % (art, pfad.name)) from None
    try:
        cfg = json5.loads(text)
    except ValueError as exc:
        raise DienstSperreFehler("%s nicht lesbar (%s, Zeile %s)"
                                 % (art, pfad.name, _parser_zeile(exc))) from None
    del text
    if not isinstance(cfg, dict):
        raise DienstSperreFehler(
            "%s nicht lesbar (%s, kein Objekt)" % (art, pfad.name))
    if "mcp" not in cfg:
        return {}
    mcp = cfg["mcp"]
    if not isinstance(mcp, dict):
        raise DienstSperreFehler(
            "%s nicht lesbar (%s, `mcp` kein Objekt)" % (art, pfad.name))
    schalter = {}
    for name, eintrag in mcp.items():
        aus = isinstance(eintrag, dict) and eintrag.get("enabled") is False
        schalter[name] = not aus
    return schalter


def _projekt_konfig_dateien(lauf_ort):
    """Projekt-Einstellungen vom Lauf-Ort bis zur Git-Wurzel (inklusive)."""
    ort = Path(lauf_ort).resolve()
    dateien = []
    for ebene in (ort, *ort.parents):
        for name in OPENCODE_KONFIG_DATEIEN:
            kandidat = ebene / name
            if _konfig_vorhanden(kandidat, "Projekt-opencode-Einstellung"):
                dateien.append(kandidat)
        if _konfig_vorhanden(ebene / ".git", "Git-Wurzel"):
            break
    return dateien


def _opencode_dienst_sperre(lauf_ort, global_dir, eltern_gesetzt, *,
                            projekt_config_abgeschaltet=False):
    """Reine Ableitung der Dienst-Sperre fuer EINEN opencode-Lauf.

    lauf_ort: Quelle der Projekt-Schalter; normalerweise der Arbeitsort des
      Kindes, im Fremd-Audit der Steuerbaum.
    projekt_config_abgeschaltet: Die Projekt-Datei erreicht das Kind nicht;
      global bekannte Dienste ohne ausdrueckliche Steuer-Freigabe sperren.
      Nur global bekannte, dort freigegebene Dienste als an melden.
    global_dir: Ordner der globalen opencode-Einstellung.
    eltern_gesetzt: traegt UNSERE Umgebung schon `OPENCODE_CONFIG_CONTENT`?
      Er wird NICHT durchgereicht (Q2, Hans-Entscheid; `clean_child_env` filtert
      ihn) — nur die Tatsache wird gemeldet, nie der Wert.

    Rueckgabe `(extra_env, bericht)`: `extra_env` ist `{}` (nichts zu sperren)
    oder `{"OPENCODE_CONFIG_CONTENT": <json>}`; `bericht` geht unveraendert als
    `meta.dienst_sperre` in die Envelope (nur Namen, keine Werte).
    Wirft `DienstSperreFehler`, wenn die Sperre nicht sicher ableitbar ist.
    """
    bericht = {
        "aus": [], "an": [], "grund": None,
        "global_quellen": [], "projekt_quellen": [], "hinweise": [],
        "eltern_wert": "ignoriert" if eltern_gesetzt else "nicht_gesetzt",
    }
    global_dateien = [global_dir / name for name in OPENCODE_KONFIG_DATEIEN
                      if _konfig_vorhanden(global_dir / name,
                                           "globale opencode-Einstellung")]
    projekt_dateien = _projekt_konfig_dateien(lauf_ort)
    if global_dateien or projekt_dateien:
        try:
            import json5
        except ImportError:
            raise DienstSperreFehler(
                "Paket json5 fehlt — %s" % JSON5_INSTALL_ZEILE) from None
    global_namen = set()
    for pfad in global_dateien:
        global_namen.update(_mcp_namen(pfad, json5, "globale opencode-Einstellung"))
        bericht["global_quellen"].append(str(pfad))
    # ZR4: Projekt-Eintraege tragen ihren `enabled`-Schalter — ein Eintrag mit
    # `enabled: false` ist AUS (Projekt-Einstellung), nicht „an". `fremd =
    # global − Projekt-Namen` bleibt unveraendert (die Projekt-Abschaltung
    # gewinnt ohnehin); zusaetzlich wandert jeder Projekt-Aus-Name in den
    # Aus-Bericht, und `an` nennt nur noch die eingeschalteten Projekt-Dienste
    # (sonst stuenden die vier gesperrten Projekt-Schluessel faelschlich unter
    # „an").
    projekt_schalter = {}
    for pfad in projekt_dateien:
        projekt_schalter.update(
            _mcp_schalter(pfad, json5, "Projekt-opencode-Einstellung"))
        bericht["projekt_quellen"].append(str(pfad))
    if not projekt_dateien:
        bericht["hinweise"].append(
            "keine Projekt-opencode-Einstellung zwischen Lauf-Ort und Git-Wurzel "
            "— Projekt-Dienste leer")
    projekt_namen = set(projekt_schalter)
    projekt_aus = sorted(name for name, an in projekt_schalter.items() if not an)
    fremd = sorted(global_namen - projekt_namen)
    bericht["an"] = sorted(projekt_namen - set(projekt_aus))
    bericht["aus"] = sorted(set(fremd) | set(projekt_aus))
    if projekt_config_abgeschaltet:
        projekt_an = projekt_namen - set(projekt_aus)
        fremd = sorted(global_namen - projekt_an)
        bericht["an"] = sorted(global_namen & projekt_an)
        for name in sorted(projekt_an - global_namen):
            bericht["hinweise"].append("%s: im Fremd-Audit nicht verfügbar" % name)
    if not global_dateien:
        # Auch ohne globale Datei gehoeren Projekt-Schalter in Bericht und Zeile;
        # ein Kind-Sperrwert ist nur fuer fremde globale Dienste noetig.
        bericht["grund"] = "keine globale Einstellung"
        return {}, bericht
    if not fremd:
        # Ohne abgeschaltete Projekt-Konfig wirkt Projekt-Aus nativ; mit
        # Abschalter sind hier keine globalen Dienste mehr zu sperren.
        if projekt_aus:
            bericht["grund"] = "Projekt-Einstellung schaltet Dienste aus"
        elif global_namen:
            bericht["grund"] = "alle globalen Dienste sind Projekt-Dienste"
        else:
            bericht["grund"] = "globale Einstellung ohne Dienste"
        return {}, bericht
    # 2.4.4 drops enabled-only legacy MCP entries during translation.
    # Native policies remove denied servers before connection, without copying
    # commands, headers or environment values from global configuration.
    # Source + real-host RED/GREEN: #575 MESSUNG_E3_roh/v244-mcp-schema.txt.
    sperre = {"policies": [
        {"action": "mcp.use", "resource": name, "effect": "deny"}
        for name in fremd]}
    return {DIENST_SPERRE_ENV: json.dumps(sperre)}, bericht


def _dienst_sperre_zeile(bericht):
    """Die eine laute Zeile je Lauf (Namen sind keine Geheimnisse)."""
    if bericht["aus"]:
        an = ", ".join(bericht["an"]) if bericht["an"] else "keine Projekt-Dienste"
        return "aus: %s · an: %s" % (", ".join(bericht["aus"]), an)
    return "nichts zu sperren: %s" % bericht["grund"]


HELFER_LAUF_VERBOTENE_ROLLEN = ("bauer", "planer", "test-schreiber")


def _helfer_lauf_widerspruch(args):
    """E7.12e (a): Text des Widerspruchs, wenn --helfer-lauf mit einem Bau-Etikett kombiniert
    ist (--anlass bau oder --lauf-rolle bauer|planer|test-schreiber), sonst None.
    --erlaube-datei-schreiben allein ist KEIN Widerspruch (Papier schreiben zaehlt als Helfer)."""
    if getattr(args, "anlass", None) == "bau":
        return ("--helfer-lauf widerspricht --anlass bau: ein Bau-Lauf bleibt auf Rang 5; "
                "es wird nichts gestartet.")
    rolle = getattr(args, "lauf_rolle", None)
    if rolle in HELFER_LAUF_VERBOTENE_ROLLEN:
        return ("--helfer-lauf widerspricht --lauf-rolle %s: Bau- und Plan-Rollen bleiben auf "
                "Rang 5; es wird nichts gestartet." % rolle)
    return None


def _verteiler_befehl(args, ticket):
    """Namespace des run-Parsers verlustfrei als Worker-Aufruf (auch append)."""
    argv = [sys.executable, str(ticket / "scripts/cli_adapter.py"), "run"]
    # Bestehender Wurzel-Vertrag: Parameter vor REPO_ROOT. Die Umgebung
    # muss als expliziter Pfad mitreisen, sonst zeigt sie auf dem Worker
    # weiter ins urspruengliche Ticket statt in die eigene Kopie.
    if getattr(args, "workspace_root", None) is None and "REPO_ROOT" in os.environ:
        argv.extend(["--workspace-root", os.environ["REPO_ROOT"]])
    for name, wert in vars(args).items():
        if name == "cmd" or name.startswith("_") or wert is None or wert is False:
            continue
        schalter = "--" + name.replace("_", "-")
        if wert is True:
            argv.append(schalter)
        else:
            for einzel in wert if isinstance(wert, list) else [wert]:
                argv.extend([schalter, str(einzel)])
    return argv


def _verteiler_abbruch(args, code, stderr):
    """Transportfehler ohne Worker-Envelope: gleicher Fehlervertrag wie lokal."""
    grund = stderr.partition(":")[0]
    if code == EX_SECRET:
        # Eigener Grund ausserhalb der Stoerungs-Vorsilben (ist_transportstoerung):
        # der Geheimnis-Riegel ist kein Ausfall der Liste.
        grund = "geheimnis_riegel"
    elif not grund.startswith(("verteiler_", "auftragsliste_")):
        grund = "verteiler_abbruch"
    meta = {"duration_s": 0.0, "returncode": None, "run_status": "run_error",
            "abbruch_grund": grund, "abbruch_beleg": stderr, "stderr_tail": stderr}
    _LETZTER_LAUF.update(meta)
    sys.stdout.write(json.dumps({"cli": args.cli, "model": args.model,
                                 "raw_output": "", "meta": meta}, ensure_ascii=False) + "\n")
    sys.stderr.write(stderr + "\n")
    return code


def _papier_nur_lesen(args, w):
    """Ticket-Papier fuer Bau/Pruefung schuetzen, auch Pruef-Messungen; nie den Arbeitsordner."""
    rolle = getattr(args, "lauf_rolle", None) or ""
    pruef_messung = (rolle in ("messung", "smoke")
                     and getattr(args, "pruef_art", None) in TRACE_PRUEF_ARTEN)
    if (rolle not in ("bauer", "test-schreiber", "kontra") and not rolle.startswith("pruefer")
            and not pruef_messung
            or w.herkunft.get("papier_root") not in (
                wurzeln.QUELLE_TICKET_PAPIER, wurzeln.QUELLE_UMGEBUNG)):
        return None
    papier = Path(w.papier_root).resolve()
    return None if Path(w.workspace_root).resolve().is_relative_to(papier) else papier


def cmd_run(args):
    # W-MW-4f: vor Transport und jedem Modellstart, lokal wie auf dem Worker.
    _LETZTER_LAUF.clear()
    if not os.environ.get("KS_FAKE_CLI"):
        import modellkarte
        rolle = getattr(args, "lauf_rolle", None)
        if rolle is None:
            rolle = "helfer" if getattr(args, "helfer_lauf", False) else "bauer"
        ausnahme = getattr(args, "freigabe_ausnahme", None)
        try:
            urteil = modellkarte.darf_starten(
                rolle, args.cli, args.model,
                claude_code_review=getattr(args, "claude_code_review", False),
                freigabe_ausnahme=ausnahme)
        except (modellkarte.ModellkarteError, OSError, UnicodeError) as exc:
            sys.stderr.write(f"FEHLER (Freigabe-Riegel): Rolle {rolle}, Modell "
                             f"{args.cli}/{args.model}: Modellkarte unlesbar: {exc}; "
                             "freigegebene Modelle nicht bestimmbar; kein Start.\n")
            return EX_USAGE
        if not urteil.erlaubt:
            sys.stderr.write("FEHLER (Freigabe-Riegel): " + urteil.meldung
                             + "; Aufgabe mit --lauf-rolle angeben; kein Start.\n")
            return EX_USAGE
        args.model = urteil.model
        if ausnahme is not None:
            sys.stderr.write("FREIGABE-AUSNAHME: " + urteil.meldung + "\n")
    import verteiler
    verteiler_an = verteiler.aktiv()
    pruef_art = getattr(args, "pruef_art", None)
    if verteiler_an and pruef_art in ("go_nachpruefung", "go_sichtung"):
        # E3-Reissleine: diese Pruef-Art bleibt oertlich, bis der Befund behoben ist.
        sys.stderr.write("[verteiler] Pruef-Art %s: oertlicher Lauf, der Geheimnis-Riegel weist den "
                         "mitreisenden Commit-Stand ab; Adapter holt Einlass.\n" % pruef_art)
    elif verteiler_an:
        _LETZTER_LAUF.clear()
        try:
            # Nur der eingeschaltete Weg braucht Git. Auch aus Unterordnern
            # reist der ganze Ticket-Baum, nie die Steuerfassung des Werkzeugs.
            steuer = getattr(args, "control_root", None)
            ticket = verteiler.verteiler_ticket(steuer) if steuer is not None else None
            if ticket is None:
                ticket = verteiler.verteiler_ticket(Path.cwd())
            befehl = _verteiler_befehl(args, ticket) if ticket is not None else None
            if (ticket is None or getattr(args, "bild", None) or
                    verteiler.projekt_ticket(befehl, ticket)):
                sys.stderr.write("[verteiler] Projekt-Ordner: oertlicher Lauf; Adapter holt Einlass.\n")
            else:
                try:
                    ergebnis = verteiler.vertreten(
                        befehl, ticket_ordner=ticket,
                        puls_datei=getattr(args, "puls_datei", None))
                except (KeyboardInterrupt, SystemExit):
                    # Strg-C am Vertreter selbst: nur seinen eigenen Auftrag.
                    verteiler.vertreter_abbrechen_und_melden(
                        [verteiler.prozess_kennung(os.getpid())], [ticket])
                    raise
                code, stdout, stderr = ergebnis
                if code and not isinstance(ergebnis, verteiler.ModellErgebnis):
                    return _verteiler_abbruch(args, code, stderr)
                sys.stdout.write(stdout)
                sys.stderr.write(stderr)
                return code
        except (verteiler.VerteilerFehler, OSError, ValueError) as exc:
            code = EX_RUN_ERROR
            if isinstance(exc, verteiler.VerteilerFehler) and exc.exit_code == EX_SECRET:
                code = EX_SECRET
            return _verteiler_abbruch(args, code, "verteiler_abbruch: " + str(exc))
    # S1a-1: der Uebergabe-Slot gehoert diesem Lauf. Er wird HIER geleert und
    # nicht nur in der Trace-Huelle — sonst koennte ein direkter cmd_run-Aufruf
    # (Tests/Fixtures) die Werte eines frueheren Laufs stehen lassen und ein
    # spaeterer Leser sie einem falschen Lauf zuordnen (Audit-Runde 2, Befund 4).
    # Bei einem fruehen Rueckweg unten bleibt der Slot damit LEER — der Trace
    # traegt dann nur den Exit-Code, was ehrlich ist: run_status/abbruch_grund
    # entstehen erst nach dem Modell-Lauf, es gibt sie in dem Fall gar nicht.
    _LETZTER_LAUF.clear()
    # #3360: ein Konto-Riegel fuer ALLE Modellstarts, auch Direct-Call und
    # KS_FAKE_CLI. Nur das Konto pruefen, nicht die Live-Namensliste: legitime
    # Testnamen bleiben erlaubt. Exit 2 = unzulaessiger Aufruf, nichts gestartet.
    if model_registry.konto(args.model) in model_registry.CLI_KONTO_AUSSCHLUSS.get(args.cli, ()):
        sys.stderr.write(
            "FEHLER (CLI_KONTO_AUSSCHLUSS): %s unter %s: Konto %s bewusst "
            "ausgeschlossen; kein Modellprozess gestartet.\n"
            % (args.model, args.cli, model_registry.konto(args.model)))
        return EX_USAGE
    # E1a-2/E1b-1: Kind-Telemetrie gehoert diesem Lauf. Wird HIER geleert und
    # neu gefuellt — nie ein Alt-Stand eines frueheren Laufs (gleiche Haltung
    # wie `_LETZTER_LAUF` oben). `args` geht in beide Zweige (Claude: Resource-,
    # opencode: Span-Merkmale set/welle/anlass; Quelle ist `_trace_felder`).
    # Leer fuer Mitschrift aus -> der Lauf laeuft exakt wie vor dieser Welle.
    _KIND_TELEMETRIE.clear()
    _KIND_TELEMETRIE.update(_kind_telemetrie(getattr(args, "cli", None), args))
    # Konto-Sperre an jedem Lauf (Ticket #3452): statische Pruefung, kein Netz, fail-closed.
    _konto_ok, _konto_meldung = model_registry.pruefe_konto(
        getattr(args, "cli", None), getattr(args, "model", None))
    if not _konto_ok:
        sys.stderr.write("FEHLER: %s\n" % _konto_meldung)
        return EX_USAGE
    # E7.12e (a), #2678: --helfer-lauf widerspricht den Bau-Etiketten; Abbruch VOR Einlass
    # und Modell-Lauf (Missbrauchsschutz Schicht 2).
    if getattr(args, "helfer_lauf", False):
        _widerspruch = _helfer_lauf_widerspruch(args)
        if _widerspruch:
            sys.stderr.write("FEHLER: %s\n" % _widerspruch)
            return EX_USAGE
    # E1B-2/E1B-3, #3639 Landung 2: Dienst und Meldung nur fuer einen Sender.
    # Seit E6 sendet auch bei leerem Kind-Env die Huelle (agy/pi). Sperrt
    # `_mit_trace` ihren Versand, braucht nur ein selbst sendendes Kind den
    # Dienst. Ohne beide Sender waeren Start und Mitschrift-Meldung falsch.
    # Antwortet der Uebersetzer nicht, sorgt der Lauf EINMAL selbst nach
    # (E1B-3, Hans-Entscheid 2026-08-15); scheitert auch das, geht eine laute
    # Zeile mit Grund raus — und der Lauf laeuft in jedem Fall weiter
    # (fail-open). Kein Waechter: hoechstens ein Anlauf je Lauf.
    if _trace_an() and (not _TRACE_VERSAND_GESPERRT.get()
                        or args.cli in _SELBST_SENDENDE_TELEMETRIE_CLIS):
        _collector_sicherstellen()
        # E8 (W-LANGFUSE-DOPPEL-1): faellt Langfuse aus, geht EINE laute Zeile
        # raus — der Lauf selbst laeuft unveraendert weiter (fail-open).
        _langfuse_pruefen()
    angelegte_dateien = {}
    prompt_path = Path(args.prompt_file)
    if not prompt_path.is_file():
        sys.stderr.write("FEHLER: Prompt-Datei nicht gefunden: %s\n" % prompt_path)
        # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
        return EX_RUN_ERROR
    try:
        prompt_text = prompt_path.read_text(encoding="utf-8")
    except OSError as exc:
        sys.stderr.write("FEHLER: Prompt nicht lesbar: %s\n" % exc)
        # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
        return EX_RUN_ERROR

    if args.cli not in CLIS:
        sys.stderr.write("FEHLER: unbekannte CLI %r (bekannt: %s)\n"
                         % (args.cli, ", ".join(sorted(CLIS))))
        # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
        return EX_RUN_ERROR

    # Profil-Konflikte vor den Papier-Voraussetzungen der Lese-Pruefarten
    # ablehnen: ein unzulaessiges Profil darf deren Pruefung nicht erreichen.
    fehler = _profil_pruefen(args)
    if fehler:
        sys.stderr.write("FEHLER: %s\n" % fehler)
        return EX_USAGE

    bild_bloecke, bild_beleg = [], []
    if getattr(args, "bild", None):
        try:
            bild_bloecke, bild_beleg = _bild_lesen(args.bild)
        except PapierSecretFehler as exc:
            sys.stderr.write("GEHEIMNIS-RIEGEL: %s\n" % exc)
            return EX_SECRET
        except (OSError, ValueError) as exc:
            sys.stderr.write("FEHLER (--bild): %s\n" % exc)
            return EX_RUN_ERROR

    # Öffentlicher Referenzvertrag: optional an Direct-Callern, Pflicht bei Treue.
    papier_datei = getattr(args, "papier_datei", None)
    papier_pfade = []
    if papier_datei is not None:
        try:
            papier_pfade = [Path(p).resolve() for p in papier_datei]
            if len(set(papier_pfade)) != len(papier_pfade):
                raise ValueError("Doppelte Papierpfade")
            for p in papier_pfade:
                papier_stoff(p)
        except PapierSecretFehler as exc:
            sys.stderr.write("GEHEIMNIS-RIEGEL: %s\n" % exc)
            return EX_SECRET
        except (OSError, ValueError) as exc:
            sys.stderr.write("FEHLER (Papier-Fassung): %s\n" % exc)
            return EX_RUN_ERROR
    begrenztes_lesen = getattr(args, "pruef_art", None) in BEGRENZTES_LESEN_PRUEF_ARTEN
    lese_grenze_warnung = None
    if getattr(args, "claude_code_review", False):
        # #3236: der gemessene Slash-Aufruf muss am Anfang von stdin stehen.
        # W-AR-8: zusaetzlich genau die eine feste Vorlage mit den zwei Pfaden
        # (`einwaende.md`, `auftrag.md`) unter `_runtime/audit/<Zahl>/<Lauf>/`.
        # Nur die belegte lokale Syntax, keine allgemeinen Prompt-Ausnahmen.
        if (args.cli != "claude"
                or getattr(args, "lauf_rolle", None) != "pruefer-audit"
                or getattr(args, "claude_setting_sources", None) != "user"
                or not _code_review_prompt_zulaessig(prompt_text)):
            sys.stderr.write("FEHLER: code-review erwartet lokalen Slash-Aufruf, "
                             "pruefer-audit und Quellenwahl user.\n")
            return EX_USAGE
    else:
        prompt_text = auftrag_mit_startsatz(prompt_text, getattr(args, "pruef_art", None),
                                            getattr(args, "lauf_rolle", None))
    stand_ordner = getattr(args, "stand_ordner", None)
    if stand_ordner is not None and getattr(args, "pruef_art", None) not in ("go_nachpruefung", "go_sichtung"):
        sys.stderr.write("FEHLER: --stand-ordner nur fuer go_nachpruefung oder go_sichtung.\n")
        return EX_USAGE
    if begrenztes_lesen and getattr(args, "pruef_art", None) == "treue" and len(papier_pfade) != 2:
        sys.stderr.write("FEHLER: Treue braucht genau zwei bezeichnete Papier-Fassungen.\n")
        return EX_USAGE
    if getattr(args, "pruef_art", None) in ("go_nachpruefung", "go_sichtung"):
        if args.cli not in ("opencode", "pi") or not papier_pfade or stand_ordner is None:
            sys.stderr.write("FEHLER: go_nachpruefung/go_sichtung braucht opencode/pi, Papiere und --stand-ordner.\n")
            return EX_USAGE

    # --- Werkzeug-Satz (W-NUTZ-VERGLEICH-1): nur claude kennt ihn ---------
    # Vor Wurzel-/Rollen-Aufloesung: ein Bedienfehler bricht als erstes ab.
    fehler = _werkzeug_satz_pruefen(args)
    if fehler:
        sys.stderr.write("FEHLER: %s\n" % fehler)
        # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
        return EX_USAGE

    # --- S1-1: WO der Lauf arbeitet (erster Konsument des Wurzel-Aufloesers) --
    profil_name = _profil_name(args)
    werkzeug_probe = (_WerkzeugProbe(PROFILE[profil_name][args.cli], profil_name)
                      if profil_name else None)
    if bild_bloecke:
        werkzeug_probe.bilder = bild_bloecke
    # Der Aufloeser (S0-2) beantwortet die Frage EINMAL fuer alle. Hier zaehlt
    # aber nicht nur der Wert, sondern die HERKUNFT: nur ein AUSDRUECKLICH
    # genanntes Arbeitsverzeichnis (Parameter oder Umgebung) verschiebt den
    # Lauf. Kommt der Wert aus der Vorgabe, bleibt alles wie vor dieser Welle —
    # sonst waere die Welle ein stiller Verhaltenswechsel fuer jeden bestehenden
    # Aufrufer (P0: keine stillen Wechsel).
    try:
        w = wurzeln.aufloesen(
            __file__,
            workspace_root=getattr(args, "workspace_root", None),
            control_root=getattr(args, "control_root", None))
    except wurzeln.WurzelFehler as exc:
        sys.stderr.write("FEHLER: %s\n" % exc)
        # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
        return EX_USAGE
    lese_ordner = _papier_nur_lesen(args, w)
    for meldung in w.meldungen:
        sys.stderr.write("HINWEIS (Wurzeln): %s\n" % meldung)
    ausdruecklich = w.herkunft["workspace_root"] in (wurzeln.QUELLE_PARAMETER,
                                                    wurzeln.QUELLE_UMGEBUNG)
    lauf_workspace = w.workspace_root if ausdruecklich else None
    lauf_control = w.control_root if ausdruecklich else None
    audit_fremd = (getattr(args, "pruef_art", None) == "audit"
                   and lauf_workspace is not None and lauf_control is not None
                   and Path(lauf_workspace).resolve() != Path(lauf_control).resolve())
    # agy fuehrt Haken aus jedem geoeffneten Ordner aus, auch --add-dir.
    # Fremde Werkstuecke deshalb nur ueber absolute Dateipfade lesen lassen.
    lauf_arbeitsordner = (lauf_control if args.cli == "agy" and audit_fremd
                         else lauf_workspace)
    if ausdruecklich:
        sys.stderr.write(
            "[S1-1] Lauf arbeitet in %s (%s) · Steuerbaum %s\n"
            % (lauf_arbeitsordner, w.herkunft["workspace_root"], lauf_control))
    if args.cli == "agy" and audit_fremd:
        sys.stderr.write("HINWEIS: Audit-agy startet im Steuerbaum und liest das "
                         "Werkstueck %s ueber absolute Pfade, nicht als "
                         "Arbeits- oder Zusatz-Ordner.\n" % lauf_workspace)

    # --- Rollen-Auflösung (SYS-NEUTRAL-REST A4), fail-closed vor allem Weiteren --
    # `is not None` statt Wahrheitswert (Gegencheck-Fund 2, openai/gpt-5.6-sol):
    # `--rolle ""` ist ein ANGEGEBENER, aber leerer Name. Mit `if rolle:` fiel er
    # durch die Pruefung und der Lauf startete still in der Standard-Rolle —
    # obwohl der Aufrufer ausdruecklich eine Rolle wollte. Jetzt: Exit 2.
    rolle = getattr(args, "rolle", None)
    audit_rollen_workspace = None
    audit_rollen_overlay = None
    # W-NEUTRAL-M6-2: rollenloser OpenCode-Dispatch bekommt das Maschinen-Schild
    # (OC_MASCHINEN_ROLLE) — VOR der KS_FAKE_CLI-Abzweigung und vor allen
    # weiteren Pruefungen, damit kein Test- und kein Produktiv-Lauf dem Schild
    # entkommt. Der Default-Name laeuft durch denselben fail-closed
    # _resolve_rolle-Nachweis wie jeder genannte: fehlt die Rollendatei am
    # Arbeitsort, bricht der Lauf LAUT mit Exit 2, statt still ungeschildert
    # (agent=build, ununterscheidbar von Hans-Chats) zu starten. Claude-/agy-
    # Weige unberuehrt — dorthin wird kein Schild vergeben.
    maschinen_default = rolle is None and args.cli == "opencode"
    if maschinen_default:
        rolle = OC_MASCHINEN_ROLLE
    if rolle is not None:
        if args.cli in ("agy", "claude"):
            # W1c-E1 (#1502): claude bekommt dieselbe Behandlung wie agy — die
            # Rolle ist ein REINES Mitschrift-Feld (args.rolle -> `_mitschrift_rolle`
            # -> Merkmal `rolle`), sie geht NICHT an `_claude_argv` (das einen
            # Rollen-Wert weiter fail-closed abweist, es gibt headless keinen
            # gemessenen Rollen-Start-Schalter). Vorher: Exit 2.
            # B2 (W-LANGSTACK-AUSWERT-1, Hans E2): agy hat KEINEN wirksamen
            # Rollen-START-Schalter im Kopfmodus (B9, `_agy_argv` wirft bei
            # `rolle is not None`). Die Rolle ist hier ein REINES Mitschrift-Feld:
            # sie bleibt in `args.rolle` -> `_trace_felder` (:541) schreibt sie als
            # durchsuchbares Merkmal (`langsmith.metadata.rolle`), aber sie geht
            # NICHT an `_agy_argv` (lokales `rolle` -> None). Damit fallen agy-
            # Laeufe nicht mehr aus jeder Rollen-Auswertung. Start-Mechanik bleibt
            # gesperrt — das deutet SYS-NEUTRAL-REST A4 ("Rolle nur fuer opencode")
            # ausdruecklich um: Trace-Label != Start-Schalter (KONZEPT_SYS-NEUTRAL-
            # REST §A4, Ausnahme).
            rolle = None
        elif args.cli not in ("opencode", "pi"):
            sys.stderr.write(
                "FEHLER: --rolle ist nur fuer --cli opencode/pi zulaessig. Fuer %r "
                "liegt kein gemessener Rollen-Schalter vor (SYS-NEUTRAL-REST A4) "
                "— es wird keiner erfunden.\n" % args.cli)
            # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
            return EX_USAGE
        else:
            # opencode: echter Start-Schalter — Rolle im Adapter aufloesen.
            # S1-3 (gemessen 2026-08-15 im Live-Lauf, echter Defekt aus S1-1):
            # OHNE `cwd` prueft der Nachweis gegen UNSER Verzeichnis — der Lauf
            # geht aber nach `lauf_workspace`. Ein Aufruf mit --workspace-root
            # meldete die Rolle deshalb als gefunden und OpenCode fiel dort still
            # auf seine Standard-Rolle zurueck. Genau der Fall, vor dem der
            # Docstring von `_resolve_rolle` warnt — S1-1 hat ihn ueber einen
            # neuen Weg wieder aufgemacht. Jetzt wird dort geprueft, wo der Lauf
            # wirklich steht.
            rollen_name = rolle
            if not audit_fremd:
                rolle, hinweis = _resolve_rolle(rolle, cwd=lauf_workspace)
            if audit_fremd:
                rolle, hinweis = _resolve_rolle(rollen_name, cwd=lauf_control)
                if rolle is not None:
                    audit_rollen_workspace = lauf_control
                    sys.stderr.write("HINWEIS: Audit-Rolle %s aus Steuerbaum %s, "
                                     "nicht aus dem Werkstueck.\n" % (rolle, lauf_control))
                    if args.cli == "opencode":
                        try:
                            audit_rollen_overlay = _audit_opencode_rolle(
                                lauf_control, rolle, maschinen_default=maschinen_default)
                        except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
                            sys.stderr.write("FEHLER: Audit-Rolle/Steuer-Konfig unlesbar: %s\n" % exc)
                            return EX_USAGE
            if rolle is None:
                # Beim Maschinen-Default (W-NEUTRAL-M6-2) heisst der Fehlertext
                # auch WARUM der Lauf ohne Angabe einer Rolle abbricht — sonst
                # staende dort eine Rollen-Pflicht, die der Aufrufer nie gesetzt
                # hat.
                sys.stderr.write("FEHLER: %s%s\n" % (
                    "Maschinen-Default (W-NEUTRAL-M6-2): " if maschinen_default
                    else "", hinweis))
                # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
                return EX_USAGE
            if hinweis:
                sys.stderr.write("%s\n" % hinweis)

    # --- Test-Naht KS_FAKE_CLI (LAUT, nie still) ---------------------------- #
    # Kein Produktiv-Pfad haengt davon ab: ohne die Umgebungsvariable laeuft
    # exakt der alte Weg. Ist sie gesetzt, wird STATT des echten CLI ein
    # Attrappen-Skript gestartet (tests/fixtures/fake_cli_*.py) — das ist der
    # vom Massstab §6.1 geforderte DETERMINISTISCHE Nachweisweg: er wartet auf
    # kein echtes erschoepftes Kontingent. Zusatz-Argumente fuer die Attrappe
    # via KS_FAKE_CLI_ARGS (z.B. "--transient" oder "--dauer 660").
    fake_cli = os.environ.get("KS_FAKE_CLI")
    if fake_cli:
        try:
            extra = shlex.split(os.environ.get("KS_FAKE_CLI_ARGS", ""))
        except ValueError as exc:
            sys.stderr.write("FEHLER: KS_FAKE_CLI_ARGS nicht lesbar: %s\n" % exc)
            # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
            return EX_RUN_ERROR
        if not Path(fake_cli).is_file():
            sys.stderr.write("FEHLER: KS_FAKE_CLI zeigt auf keine Datei: %s\n" % fake_cli)
            # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
            return EX_RUN_ERROR
        argv = [sys.executable, fake_cli] + extra
        sys.stderr.write("[KS_FAKE_CLI] Test-Naht AKTIV — es laeuft NICHT %s, "
                         "sondern %s\n" % (args.cli, " ".join(argv[1:])))
    else:
        exe = _resolve_bin(args.cli)
        if not exe:
            sys.stderr.write("FEHLER: %s-Binary nicht auf PATH gefunden.\n" % args.cli)
            # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
            return EX_NOT_FOUND
        # --- Wache „Dienst-Liste vorhanden“ (W-LADELAST-3), NUR cli=claude ---
        # fail-closed VOR dem argv-Bau und damit VOR _spawn: fehlt die
        # Projekt-.mcp.json des Steuerbaums, startet KEIN Claude-Lauf — still
        # weiterlaufen hiesse „mit allen Konto-Diensten“ oder „ohne context7“
        # (stilles Limit, P0). Kein neuer Exit-Code (D5, Muster W-LADELAST-1):
        # EX_RUN_ERROR + Grund in `meta.abbruch_grund`, Umschlag geht trotzdem
        # raus (Form wie die Dienst-Sperre unten). Bewusst HIER und nicht
        # hinter der KS_FAKE_CLI-Naht: die Naht ersetzt das ganze CLI
        # („es laeuft NICHT claude“) und bleibt von der Claude-Pflicht
        # unberuehrt. Der Pfad wird zur Laufzeit aus _REPO_ROOT gebildet —
        # dieselbe Quelle wie im argv-Bauer (Bau-Auflage Plan-Gegencheck
        # 2026-10-04).
        if args.cli == "claude" and (
                profil_name is None or profil_name != "ohne-werkzeuge"):
            # #2395: ein Profil mit eigener Konfig-Datei (nur-web/nur-notion-
            # lesen) prueft diese Datei statt der Projekt-.mcp.json.
            mcp_pfad = (_REPO_ROOT / ".mcp.json" if profil_name is None else
                        (_REPO_ROOT / PROFILE[profil_name]["claude"]["mcp_config"]
                         ).resolve())
            if not mcp_pfad.is_file():
                grund = "mcp_liste: %s fehlt (%s)" % (mcp_pfad.name, mcp_pfad)
                sys.stderr.write(
                    "FEHLER: %s — claude wird NICHT gestartet.\n" % grund)
                # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
                _LETZTER_LAUF.update({"duration_s": 0.0, "returncode": None,
                                      "run_status": "run_error",
                                      "abbruch_grund": grund})
                sys.stdout.write(json.dumps({
                    "cli": args.cli,
                    "model": args.model,
                    "raw_output": "",
                    "meta": {
                        "duration_s": 0.0,
                        "returncode": None,
                        "run_status": "run_error",
                        "stderr_tail": "",
                        "abbruch_grund": grund,
                        "abbruch_beleg": "",
                        "strukturierter_fehler": False,
                        "strukturierter_fehler_text": "",
                        "strukturierter_fehler_art": "",
                        # puls entsteht erst vor dem Spawn -> hier sauber als
                        # Vor-Start-Werte gefuellt (Konsumenten lesen per
                        # meta.get, None ist der etablierte Vor-Start-Wert).
                        "zustand": None,
                        "bytes_stdout": 0,
                        "bytes_stderr": 0,
                        "last_activity_at": None,
                        "antwort_begonnen": False,
                        "dienst_sperre": None,
                    },
                }, ensure_ascii=False) + "\n")
                return EX_RUN_ERROR
        try:
            # W-CLAUDE-SCHREIB-1: bau_modus kommt AUSSCHLIESSLICH aus dem
            # Einzweck-Schalter --erlaube-datei-schreiben (den nur build.py
            # auf dem Bau-Weg setzt) — NICHT aus --anlass, das bleibt
            # Telemetrie ohne Verhaltenswirkung. Einheitlich an ALLE
            # argv-Bauer durchgereicht (uniforme Signatur, kein CLI-
            # Sonderpfad im Dispatcher); _claude_argv und _agy_argv (seit
            # W-KONT-4-INTEG, Erprobungs-Konfigurationssatz) werten aus.
            bau_modus = getattr(args, "erlaube_datei_schreiben", False)
            # W-NUTZ-VERGLEICH-1: Werkzeug-Satz NUR fuer claude; nur dann als
            # Keyword, damit die anderen argv-Bauer (und ihre Attrappen)
            # unveraendert bleiben. Fremd-CLI mit Angabe ist oben schon
            # laut abgewiesen (_werkzeug_satz_pruefen).
            zusatz = {}
            if args.cli == "agy":
                zusatz["angelegte_dateien"] = angelegte_dateien
                if begrenztes_lesen:
                    # Jobordner-Riegel VOR dem Haken-Schreiben.
                    if lauf_workspace is None or any(
                            p.parent != Path(lauf_workspace).resolve() for p in papier_pfade):
                        raise ValueError("Treue braucht einen expliziten Jobordner mit genau "
                                         "den zwei Fachpapieren")
                    zusatz["treue_papiere"] = [str(p) for p in papier_pfade]
                if audit_fremd:  # Geheimnis-Sperren auch fuer das fremde Werkstueck
                    zusatz["werkstueck"] = lauf_workspace
            if args.cli == "claude":
                if audit_fremd and not getattr(args, "claude_code_review", False):
                    zusatz["setting_sources"] = "user"
                elif getattr(args, "claude_setting_sources", None) is not None:
                    zusatz["setting_sources"] = args.claude_setting_sources
                if getattr(args, "claude_code_review", False):
                    zusatz["code_review"] = True
                if (lese_ordner is not None and not begrenztes_lesen and not profil_name
                        and getattr(args, "claude_werkzeuge", None) is None
                        and not getattr(args, "claude_code_review", False)):
                    zusatz["lese_ordner"] = lese_ordner
                if profil_name:
                    zusatz["profil"] = profil_name
                if bild_bloecke:
                    zusatz["bild"] = True
                if getattr(args, "claude_werkzeuge", None) is not None:
                    zusatz["werkzeuge"] = _werkzeug_liste(args.claude_werkzeuge)
                if getattr(args, "claude_freigabe", None):
                    zusatz["freigaben"] = list(args.claude_freigabe)
            if args.cli == "pi":
                if audit_rollen_workspace is not None:
                    zusatz["rollen_workspace"] = audit_rollen_workspace
                zusatz["orte_laden"] = not (getattr(args, "pruef_art", None) or profil_name)
                if begrenztes_lesen:
                    zusatz["treue"] = True
            if args.cli == "pi" and getattr(args, "lauf_rolle", None) == STARTSATZ_LOSE_LAUF_ROLLE:
                zusatz["ohne_startsatz"] = True
            argv = CLIS[args.cli]["argv"](
                exe, args.model, args.effort, rolle,
                prompt_text=prompt_text, timeout=args.timeout,
                workspace_root=lauf_arbeitsordner, control_root=lauf_control,
                bau_modus=bau_modus, **zusatz)
            if (args.cli == "claude" and audit_fremd
                    and not getattr(args, "claude_code_review", False)):
                argv += _audit_claude_profil(lauf_control)
                argv = _settings_fuer_cmd_shim(exe, argv)
                sys.stderr.write("HINWEIS: Audit-Claude-Schutz aus Steuerbaum %s, "
                                 "nicht aus dem Werkstueck.\n" % lauf_control)
            if args.cli == "pi":
                if audit_fremd:
                    # Pi 1.4.0 --help: keine lokalen Freigaben/Skills laden.
                    argv += ["--no-approve", "--no-skills"]
                    sys.stderr.write("HINWEIS: Audit-Pi ohne Projekt-Freigaben und "
                                     "Skills des Werkstuecks.\n")
                # D1: der pi.cmd-Rueckfall laeuft durch cmd.exe (8191 Zeichen).
                # Laute Sperre VOR dem Senden statt stillem Abschneiden.
                grenze = _pi_cmd_grenze(exe, argv)
                if grenze:
                    raise ValueError(grenze)
            if begrenztes_lesen:
                if lauf_workspace is None or any(p.parent != Path(lauf_workspace).resolve() for p in papier_pfade):
                    raise ValueError("Treue braucht einen expliziten Jobordner mit genau den zwei Fachpapieren")
                if stand_ordner is not None:
                    stand_lesemenge_pruefen(stand_ordner, lauf_workspace)
                lese_menge = "zwei_papiere" if args.pruef_art == "treue" else "papiere_und_stand"
                faehig, grund = treue_faehig(args.cli, lese_menge)
                if not faehig:
                    raise ValueError(grund)
                if args.cli == "opencode" and grund:
                    sys.stderr.write("HINWEIS: %s\n" % grund)
                    lese_grenze_warnung = grund
                if args.cli in ("pi", "agy"):
                    pass  # pi: nur read + Kind-ENV; agy: Haken + --settings aus _agy_argv.
                elif args.cli == "claude":
                    argv += treue_claude_profil(papier_pfade, lauf_workspace)
                    argv = _settings_fuer_cmd_shim(exe, argv)
                else:
                    git = lastsicht.run(subprocess.Popen, ["git", "-C", str(lauf_workspace), "rev-parse", "--show-toplevel"],
                        capture_output=True, text=True, encoding="utf-8", check=False, **verborgen_kwargs())
                    if git.returncode == 0:
                        raise ValueError("OpenCode-Treue braucht belegten noVCS-Jobordner, nicht Git-worktree")
                    if git.returncode != 128 or "not a git repository" not in git.stderr.casefold():
                        raise ValueError("OpenCode-Treue: noVCS nicht belegbar (Git-Probe unklar)")
        except ValueError as exc:
            sys.stderr.write("FEHLER: %s\n" % exc)
            # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
            _pi_temp_aufraeumen()
            return EX_USAGE
        except OSError as exc:
            sys.stderr.write("FEHLER: agy-Auftragsdatei nicht schreibbar: %s\n" % exc)
            # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
            _pi_temp_aufraeumen()
            return EX_RUN_ERROR

    # --- Puls-Kern armieren (W-NEU-ADAPTER-ZUSTAND-1) ---
    # EIN Werkzeug fuer "wie geht es dem laufenden Lauf": adapter_puls. Hier wird
    # NICHTS davon nachgebaut — nur gebaut und gefuettert. Alle Schwellen kommen
    # aus den (optionalen) CLI-Argumenten; fehlen sie (Alt-Aufrufer/Tests), gelten
    # die Modul-Standardwerte.
    puls = adapter_puls.puls_aus_args(args)
    if args.cli in ("opencode", "claude", "pi", "agy"):
        puls.lauf_fakten = _LaufFakten(args.cli)
    if args.cli == "claude" and getattr(args, "claude_code_review", False):
        puls.code_review_stream = []
    if args.cli == "pi":
        puls.pi_werkzeug_spur = PiWerkzeugSpur()
        puls.pi_verbrauch = PiVerbrauch()
    if args.cli == "agy":
        puls.agy_verbrauch = AgyVerbrauch()
    if args.cli == "opencode":
        puls.opencode_verbrauch = OpencodeVerbrauch()
    if papier_pfade:
        puls.papier_leseprotokoll = PapierLeseProtokoll(
            args.cli, papier_pfade, w.workspace_root, stand_ordner=stand_ordner)
    puls_datei = getattr(args, "puls_datei", None)
    puls_intervall = getattr(args, "puls_intervall", adapter_puls.PULS_INTERVALL)

    # agy steht im Fremd-Audit im Steuerbaum, alle anderen im Werkstueck.
    # Die Dienst-Sperre stammt dort immer aus dem Steuerbaum.
    ziel = lauf_arbeitsordner or os.getcwd()

    # --- Dienst-Sperre (W-LADELAST-1), NUR cli=opencode, fail-closed VOR dem Start --
    # Kann die Sperre nicht sicher abgeleitet werden, startet opencode NICHT: ein
    # Lauf „mit allen Diensten" waere still ~106.000 Tokens schwerer (Bauplan
    # Fehlerfall-Tabelle). Kein neuer Exit-Code (D5): EX_RUN_ERROR + Grund in
    # `meta.abbruch_grund`; die Envelope geht trotzdem raus (Form wie unten).
    sperre_env = {}
    dienst_sperre = None
    if args.cli == "opencode":
        eltern_gesetzt = DIENST_SPERRE_ENV in os.environ
        try:
            if audit_fremd:
                sperre_env, dienst_sperre = _opencode_dienst_sperre(
                    lauf_control, _opencode_global_dir(), eltern_gesetzt,
                    projekt_config_abgeschaltet=True)
            else:
                sperre_env, dienst_sperre = _opencode_dienst_sperre(
                    ziel, _opencode_global_dir(), eltern_gesetzt)
        except DienstSperreFehler as exc:
            grund = "dienst_sperre: %s" % exc
            sys.stderr.write("FEHLER: %s — opencode wird NICHT gestartet.\n" % grund)
            # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - nichts gesendet.
            _LETZTER_LAUF.update({"duration_s": 0.0, "returncode": None,
                                  "run_status": "run_error",
                                  "abbruch_grund": grund})
            sys.stdout.write(json.dumps({
                "cli": args.cli,
                "model": args.model,
                "raw_output": "",
                "meta": {
                    "duration_s": 0.0,
                    "returncode": None,
                    "run_status": "run_error",
                    "stderr_tail": "",
                    "abbruch_grund": grund,
                    "abbruch_beleg": "",
                    "strukturierter_fehler": False,
                    "strukturierter_fehler_text": "",
                    "strukturierter_fehler_art": "",
                    "zustand": puls.zustand(),
                    "bytes_stdout": puls.bytes_stdout,
                    "bytes_stderr": puls.bytes_stderr,
                    "last_activity_at": puls.last_activity_at,
                    "antwort_begonnen": puls.antwort_begonnen,
                    "dienst_sperre": {"fehler": str(exc)},
                },
            }, ensure_ascii=False) + "\n")
            return EX_RUN_ERROR
        sys.stderr.write("[dienst_sperre] %s\n" % _dienst_sperre_zeile(dienst_sperre))
        for hinweis in dienst_sperre["hinweise"]:
            sys.stderr.write("[dienst_sperre] HINWEIS: %s\n" % hinweis)
        if eltern_gesetzt:
            sys.stderr.write(
                "[dienst_sperre] %s ist in der aufrufenden Umgebung gesetzt -> "
                "ignoriert (nicht durchgereicht, Wert nicht ausgegeben)\n"
                % DIENST_SPERRE_ENV)

    # --- Lauf (Zustands-Riegel + Prozessbaum-Kill; Zeit nur als Notbremse) ---
    spawn_kwargs = {"puls": puls, "puls_datei": puls_datei,
                    "puls_intervall": puls_intervall, "cli": args.cli}
    # S1-1: `cwd` NUR als Keyword mitgeben, wenn er wirklich gesetzt ist —
    # sonst brechen bestehende _spawn-Attrappen in Tests und Fixtures, die
    # dieses optionale Keyword nicht kennen.
    # `ziel` bleibt der Lauf-Ort, auch wenn Audit-Schutz aus dem Steuerbaum kommt.
    if lauf_workspace:
        spawn_kwargs["cwd"] = ziel
    # W-KONT-4-INTEG (B2): der agy-Auto-Update-Riegel ist Prozess-ENV (kein
    # argv-Flag) und gilt nur fuer den agy-Bau-Weg — NUR der Kindprozess
    # bekommt ihn (clean_child_env-Allowlist bleibt unberuehrt). Optional-
    # Keyword wie cwd: ohne ihn bleibt _spawn-Verhalten byte-gleich.
    if (args.cli == "agy"
            and getattr(args, "erlaube_datei_schreiben", False)):
        spawn_kwargs["extra_env"] = {"AGY_CLI_DISABLE_AUTO_UPDATE": "true"}
    # #3126 E1b: der agy-Pruefer-Lauf (`--settings` mit command-Erlaubnis aus
    # `_agy_argv`) startet den Haken im Pruefer-Modus - nur am Kindprozess.
    # Nicht im Bau: der Pruefer-Modus des Hakens wuerde die Test-/Bau-Befehle abweisen.
    if (args.cli == "agy" and "--settings" in argv
            and not getattr(args, "erlaube_datei_schreiben", False)):
        spawn_kwargs["extra_env"] = {**spawn_kwargs.get("extra_env", {}), AGY_PRUEFER_ENV: "1",
                                    **_agy_git_haertung_env()}
    if args.cli == "agy" and begrenztes_lesen:
        # #6477 E2: die Papierliste nur am Kindprozess.
        spawn_kwargs["extra_env"] = {**spawn_kwargs.get("extra_env", {}),
            _agy_haken_module()[0].TREUE_ENV: json.dumps([str(p) for p in papier_pfade])}
    # W-LADELAST-1: die opencode-Dienst-Sperre reist auf DEMSELBEN Kanal (nur der
    # Kindprozess bekommt sie; `_spawn` bleibt unveraendert). Nur gesetzt, wenn
    # etwas zu sperren ist — schliesst den agy-Zweig aus (cli=opencode). Ein
    # Eltern-Wert wird nicht gemischt: `clean_child_env` filtert ihn, `extra`
    # traegt allein unseren Sperr-Wert (Q2). Die Mitschrift-Ergaenzung folgt
    # zentral NACH allen Overlays.
    if sperre_env:
        spawn_kwargs["extra_env"] = sperre_env
    if args.cli == "opencode" and audit_fremd:
        # Gemessen mit OpenCode 2.6.7: Projekt-Plugins und lokale Dienste
        # bleiben aus; die ausdrueckliche Rollen-Lauf-Einstellung gilt weiter.
        spawn_kwargs["extra_env"] = {**spawn_kwargs.get("extra_env", {}),
                                    "OPENCODE_DISABLE_PROJECT_CONFIG": "1"}
        sys.stderr.write("HINWEIS: Audit-OpenCode ohne Projekt-Einstellungen des "
                         "Werkstuecks; Dienst-Sperre aus Steuerbaum %s.\n" % lauf_control)
    if werkzeug_probe is not None:
        spawn_kwargs["stdin_stufen"] = werkzeug_probe
        spawn_kwargs["extra_env"] = {
            **spawn_kwargs.get("extra_env", {}), **werkzeug_probe.profil["env"]}
    if fake_cli:
        # Test seam ONLY: explicit synthetic fixture paths, not the parent env.
        # Production children retain clean_child_env's default-deny unchanged.
        fixture_env = {k: os.environ[k] for k in (
            "FAKE_PI_STROM", "FAKE_PI_ZEUGE", "FAKE_PI_SCHREIBE") if k in os.environ}
        spawn_kwargs["extra_env"] = {**spawn_kwargs.get("extra_env", {}), **fixture_env}
    if args.cli == "pi" and begrenztes_lesen:
        # Unvertraute Eltern-Werte werden nie uebernommen. Nur dieser Lauf
        # bekommt die expliziten Papierpfade; ohne sie kein offener Start.
        if not papier_pfade:
            sys.stderr.write("FEHLER: Pi-Papierprofil ohne Allowlist verweigert.\n")
            return EX_USAGE
        spawn_kwargs["extra_env"] = {**spawn_kwargs.get("extra_env", {}),
            "KS_PI_READ_ALLOWLIST": json.dumps({
                "files": [str(p) for p in papier_pfade],
                "directories": [str(p) for p in stand_ordner_liste(stand_ordner)]})}
    if papier_pfade and begrenztes_lesen and args.cli == "opencode" and not fake_cli:
        rechte = papier_rechte_opencode(papier_pfade, stand_ordner=stand_ordner,
                                         workspace_root=ziel)
        overlay = {}
        if DIENST_SPERRE_ENV in sperre_env:
            overlay = json.loads(sperre_env[DIENST_SPERRE_ENV])
        overlay.update({"permission": rechte, "agent": {rolle: {"permission": rechte}}})
        spawn_kwargs["extra_env"] = {**sperre_env, DIENST_SPERRE_ENV: json.dumps(overlay)}
    # #3381: EIN finaler Ort, nach Dienst-Sperre, Werkzeug-Profil und Treue.
    # Nur die selbst aufgebaute Kind-Konfig lesen, NIE den Eltern-Wert (Q2).
    # Jeder opencode-Lauf traegt OPENCODE_CONFIG_CONTENT mit festem Titel-Modell.
    if args.cli == "opencode":
        extra_env = spawn_kwargs.get("extra_env", {})
        overlay = (json.loads(extra_env[DIENST_SPERRE_ENV])
                   if DIENST_SPERRE_ENV in extra_env else {})
        if audit_rollen_overlay is not None:
            permission, agent, instructions = audit_rollen_overlay
            overlay["permission"] = permission
            overlay["instructions"] = instructions
            overlay.setdefault("agent", {}).setdefault(rolle, {}).update(agent)
            sys.stderr.write("HINWEIS: Audit-OpenCode laedt AGENTS.md und instructions "
                             "aus dem Steuerbaum: %s\n" % ", ".join(instructions))
        if not fake_cli:
            try:
                gate = _opencode_v2_gate()
            except DienstSperreFehler as exc:
                sys.stderr.write("FEHLER: %s — OpenCode wird NICHT gestartet.\n" % exc)
                return EX_RUN_ERROR
            # V2 directory packages, same IDs/absolute paths as auto-discovery.
            # Host deduplication is measured in live_oc_plugins_v2.py.
            plugins = [gate, *(gate.parent / name for name in (
                "ks_kontext_melder", "ks_wieder",
                "ks_session_title", "ks_bericht"))]
            for plugin in plugins:
                if not (plugin / "package.json").is_file() or not (plugin / "index.js").is_file():
                    sys.stderr.write("FEHLER: KS-OpenCode-Plugin fehlt: %s — OpenCode wird NICHT gestartet.\n" % plugin)
                    return EX_RUN_ERROR
            # W-F: nur schreibende Helfer, nie Pruef-/Lese-/werkzeuglose Profile.
            # Kein Pflicht-Gate: eine fehlende Datei darf keinen Lauf sperren.
            if (getattr(args, "erlaube_datei_schreiben", False)
                    and not getattr(args, "pruef_art", None) and not profil_name):
                orte_plugin = gate.parent / "ks_orte"
                if all((orte_plugin / name).is_file() for name in ("package.json", "index.js")):
                    plugins.append(orte_plugin)
                else:
                    sys.stderr.write("OpenCode-Orts-Hinweis fehlt: %s - Lauf ohne Hinweis.\n" % orte_plugin)
            # Helfer ohne Disziplin-Erinnerung: OpenCode findet das Plugin im Projektordner
            # selbst, Streichen allein reicht nicht (gemessen mit 2.6.7). Der Abschalter ist
            # kein Pfad und steht zuletzt; ein spaeterer Eintrag schaltete wieder ein.
            ohne_erinnerung = "-ks-disziplin-reminder"
            overlay["plugins"] = [*(p for p in dict.fromkeys(
                [*overlay.get("plugins", []), *(str(p) for p in plugins)])
                if p != ohne_erinnerung), ohne_erinnerung]
        # OTEL's V1 entry must not be injected into a V2 host until compatible.
        # Ticket #3452: Titel-Modell als Daten aus der Registry, keine Modellwahl hier.
        overlay["small_model"] = model_registry.OPENCODE_TITEL_MODELL
        spawn_kwargs["extra_env"] = {
            **extra_env, DIENST_SPERRE_ENV: json.dumps(overlay)}
    out_dir = getattr(args, "out_dir", None)
    if (lese_ordner is not None
            and (out_dir is None or not Path(out_dir).resolve().is_relative_to(lese_ordner))):
        spawn_kwargs["extra_env"] = {**spawn_kwargs.get("extra_env", {}),
                                     "KS_NUR_LESEN_ORDNER": str(lese_ordner)}
    # #6530: eigenes agy-Protokoll je Lauf, damit ein Haken-Ausfall sichtbar wird.
    agy_protokoll = None
    if args.cli == "agy" and not fake_cli:
        AGY_PROMPT_DIR.mkdir(parents=True, exist_ok=True)
        agy_protokoll = str((AGY_PROMPT_DIR / ("protokoll_%s.log" % uuid.uuid4().hex)).resolve())
        argv = argv[:1] + ["--log-file", agy_protokoll] + argv[1:]
    t0 = time.time()
    notbremse = False
    aufruf_fehler = False
    try:
        stdin_text = "" if args.cli == "agy" else prompt_text
        # SYS-PCLAST-01 W7 E3 (#1670): Einlass nur um den Modell-Lauf, nicht um die
        # Vorab-Pruefungen. Wartet ab 80 % Gesamt-CPU (GL-2d); Beobachtung nur
        # Rueckfall SCHWELLE = None. Ein Kind eines haltenden Eltern-Prozesses fragt nicht erneut.
        # E7.12e (a), #2678: mit --helfer-lauf meldet sich der Lauf unter der Stelle `helfer`
        # (Rang 2) an, Herkunft im Zusatzfeld `quelle`; ohne Schalter bleibt es Stelle
        # `cli_adapter` (Rang 5). Die Stelle steht als Ausdruck im Aufruf (Fundstellen-Test).
        _helfer = bool(getattr(args, "helfer_lauf", False))
        with startkoordination.einlass("helfer" if _helfer else "cli_adapter",
                                       getattr(args, "set_id", None) or _auto_set_id(),
                                       quelle="cli_adapter" if _helfer else None):
            stdout, stderr, returncode = _spawn(argv, stdin_text, args.timeout,
                                                **spawn_kwargs)
    except MCPorterHuerdeFehler as exc:
        # W-LADELAST-5 ZR3: fehlt die leere mcporter-Konfig, startet NICHTS
        # (fail-closed, kein stiller Lauf ohne Huerde). Form wie die
        # Dienst-Sperre: EX_RUN_ERROR + Grund im Beipack, Envelope geht raus.
        grund = "mcporter_huerde: %s" % exc
        sys.stderr.write("FEHLER: %s — %s wird NICHT gestartet.\n"
                         % (grund, args.cli))
        _LETZTER_LAUF.update({"duration_s": 0.0, "returncode": None,
                              "run_status": "run_error", "abbruch_grund": grund})
        sys.stdout.write(json.dumps({
            "cli": args.cli,
            "model": args.model,
            "raw_output": "",
            "meta": {
                "duration_s": 0.0,
                "returncode": None,
                "run_status": "run_error",
                "stderr_tail": "",
                "abbruch_grund": grund,
                "abbruch_beleg": "",
                "strukturierter_fehler": False,
                "strukturierter_fehler_text": "",
                "strukturierter_fehler_art": "",
                "zustand": puls.zustand(),
                "bytes_stdout": puls.bytes_stdout,
                "bytes_stderr": puls.bytes_stderr,
                "last_activity_at": puls.last_activity_at,
                "antwort_begonnen": puls.antwort_begonnen,
                "dienst_sperre": dienst_sperre,
            },
        }, ensure_ascii=False) + "\n")
        return EX_RUN_ERROR
    except subprocess.TimeoutExpired as exc:
        # Die aeusserste NOTBREMSE hat gegriffen (nur wenn --timeout > 0 gesetzt
        # wurde; ab Werk ist sie aus, D1). Der Exit-Code bleibt EX_TIMEOUT und
        # bedeutet weiter genau "Timeout" — ABER die Envelope geht trotzdem raus.
        # Genau hier wurde der Grund bisher verschluckt (return VOR dem Grund-Bau).
        sys.stderr.write("FEHLER: Zeit-Notbremse nach %ss -> Prozessbaum gekillt.\n"
                         % args.timeout)
        notbremse = True
        fakten = getattr(puls, "lauf_fakten", None)
        # OS boundary exceptions need not carry captured bytes. Preserve the
        # already parsed answer just as on the OSError path; never parse twice.
        stdout = exc.output if exc.output is not None else (
            "".join(fakten.teiltext) if fakten is not None and fakten.gestartet else "")
        stderr = exc.stderr if exc.stderr is not None else (
            "".join(fakten.stderr) if fakten is not None and fakten.gestartet else "")
        returncode = None
    except OSError as exc:
        sys.stderr.write("FEHLER: %s-Aufruf fehlgeschlagen: %s\n" % (args.cli, exc))
        # SYS-ADAPTER-ZEITPUNKT-01: MEHRDEUTIG - kein pauschales "nichts
        # gesendet". Dieser except OSError faengt ZWEI Quellen und trennt sie
        # am Exit nicht: (a) meist Startfehler des Kindprozesses (Popen in
        # _spawn :1562) -> Kind nie gestartet -> nichts gesendet; (b) OSError
        # aus dem Kill-Pfad (_kill_tree :1229-1247, taskkill ungekapselt),
        # aufgerufen NACH Lauf-Abbruch (:1806/:1813/:1816) -> Kind lief
        # bereits, es kann gesendet worden sein. Zustand nicht eindeutig.
        fakten = getattr(puls, "lauf_fakten", None)
        if fakten is None or not fakten.gestartet:
            return EX_RUN_ERROR
        aufruf_fehler = True
        stdout, stderr, returncode = "".join(fakten.teiltext), "".join(fakten.stderr), None
    finally:
        # D1: die Rollendatei lebt nur fuer den Lauf — nach dem Prozess weg
        # (atexit deckt den Absturz-Fall, hier der normale Weg).
        _pi_temp_aufraeumen()
    duration = round(time.time() - t0, 2)

    stdout = stdout or ""
    stderr = stderr or ""

    # --- Abbruch-Grund einsammeln (A3) ---
    # `pruefe()` liefert None oder einen `Treffer` (grund_code + Belegzeile), NIE
    # einen Exit-Code (D5). W7b §C: even if the outer time limit fires,
    # preserve ONLY an already evidenced account refusal; every other pulse
    # hit remains subordinate to the time limit as before.
    treffer = puls.pruefe()
    if notbremse and (treffer is None or
                      treffer.grund_code != "kontingent_erschoepft"):
        treffer = None
    # SYS-HERKUNFT-01 E2 fail-closed: hat der strukturierte opencode-Strom ein
    # unbekanntes/unparsebares Ereignis gesehen (Merker auf dem Puls, in `_spawn`
    # gesetzt), ist das Lauf-ENDE nicht sicher auswertbar. Vorrang hat ein echter
    # Riegel/die Notbremse; ohne die traegt der Merker den Grund allein.
    unauswertbar = getattr(puls, "lauf_unauswertbar", False)
    pi_aborted = args.cli == "pi" and getattr(puls, "pi_aborted", False)
    if args.cli == "pi" and not getattr(puls, "pi_settled", False):
        unauswertbar = True
        if not getattr(puls, "unauswertbar_beleg", None):
            puls.unauswertbar_beleg = "Pi-Strom ohne agent_settled"
    fakten = getattr(puls, "lauf_fakten", None)
    fakten_fehler = None
    pi_thinking = getattr(puls, "pi_thinking", None)
    pi_stop_reason = getattr(puls, "pi_stop_reason", None)
    # E0 Zusatz C: length is truncated; deferred needs a separate retrieval.
    # toolUse still awaits a follow-up assistant answer; agent_settled does not
    # complete it. Only the LAST assistant stopReason decides (normal tools work).
    pi_unvollstaendig = (args.cli == "pi"
                         and pi_stop_reason in ("length", "deferred", "toolUse"))
    if pi_unvollstaendig:
        sys.stderr.write("[pi] Antwort nicht vollstaendig: stopReason=%s\n" % pi_stop_reason)
    # D5 (Audit R1): eine Pi-Antwortzeile ueber PI_ZEILE_MAX ist ein EIGENER,
    # benannter Ausfall — nicht das namenlose "unbekanntes Ereignis".
    pi_zu_lang = args.cli == "pi" and getattr(puls, "pi_antwort_zu_lang", False)
    if pi_zu_lang:
        sys.stderr.write("[pi] Antwortzeile ueber PI_ZEILE_MAX=%d Bytes -> pi_antwort_zu_lang\n"
                         % PI_ZEILE_MAX)
    pi_abweichung = None
    if args.cli == "pi" and args.effort is not None and pi_thinking != args.effort:
        pi_abweichung = {"verlangt": args.effort, "gemessen": pi_thinking}
        sys.stderr.write("[pi:thinking] verlangt %s, gemessen %s — Denkstufen-Abweichung\n" % (args.effort, pi_thinking))
    # W-KONT-ADAPTER-1 S2-L + SYS-GRAPH-PFLEGE-02 E2: eine geduldete ueberlange
    # claude-Zeile (Typ `user` ODER `assistant`) ist NUR dann kein Fehler, wenn
    # danach ein sauberes `result` kam (Bedingung 2) UND der Rueckgabewert 0 ist
    # (Bedingung 3). Bei `assistant` muss das `result` die Antwort tragen;
    # fuer die bestehende `user`-Duldung ist das nicht erforderlich.
    # Sonst endet der Lauf wie vor der Duldung run_error. Die
    # Vorrang-Kette unten bleibt unveraendert: ein getypter Fehler oder ein
    # Riegel geht weiter vor.
    ueberlang_geduldet = getattr(puls, "ueberlang_geduldet", False)
    ueberlang_geduldet_sauber = (
        ueberlang_geduldet
        and getattr(puls, "result_sauber_nach_ueberlang", False)
        and getattr(puls, "ueberlang_antwort_vollstaendig", True)
        and returncode == 0)
    if ueberlang_geduldet and not ueberlang_geduldet_sauber:
        unauswertbar = True
    if fakten is not None and fakten.gestartet:
        if aufruf_fehler:
            fakten_fehler = args.cli + "_strom_io_fehler"
        elif not unauswertbar and args.cli != "agy":
            fakten_fehler = fakten.fehlergrund(returncode, stdout)
    # K3: „geduldet" nur sagen, wenn wirklich geduldet wurde (Bedingung 2 und 3
    # erfuellt) — sonst endet der Lauf run_error und die Zeile waere falsch.
    if ueberlang_geduldet_sauber:
        # SYS-GRAPH-PFLEGE-02 E2: die laute Meldung nennt jetzt beide
        # geduldeten Typen (`user/assistant`).
        # Ticket #1267: opencode duldet nur `tool_use` und nennt das so.
        art = ("opencode-tool_use" if args.cli == "opencode"
               else "claude-user/assistant")
        sys.stderr.write(
            "[adapter] %d ueberlange %s-Zeile(n) geduldet "
            "(gehaltener Anfang der ersten: %d Bytes)\n"
            % (getattr(puls, "ueberlang_anzahl", 0), art,
               getattr(puls, "ueberlang_erste_bytes", 0)))
    # SYS-HERKUNFT-01 E2 fail-closed (Audit-Runde 2): hat der strukturierte
    # opencode-Strom ein GETYPTES Fehlerereignis (top-level `error`, provider/local)
    # gesehen (Merker auf dem Puls, in `_spawn` gesetzt), ist das Lauf-ENDE
    # unzuverlaessig — auch dann, wenn das Rennen den Sofort-Kill verpasst hat und
    # der Prozess sauber mit 0 endete. Vorrang hat ein echter Puls-Riegel/die
    # Notbremse; danach der getypte Fehler, dann das (schwaechere) unbekannte
    # Ereignis.
    strukturierter_fehler = getattr(puls, "lauf_strukturierter_fehler", False)
    # SYS-PRUEFER-ROBUST-01 W-D2-ADAPTER: der WORTLAUT + die ART des getypten
    # Fehlers, additiv aus `_verbuche_strukturiertes_ereignis` gespeist. BEWUSST
    # AUSSERHALB der Prioritaetskette unten (notbremse > treffer >
    # strukturierter_fehler > unauswertbar) — sie bestimmt weiterhin ALLEIN
    # `abbruch_grund`/`abbruch_beleg`, unveraendert. Diese zwei Fakten reisen
    # zusaetzlich in die Envelope, damit gegencheck.py auf den herkunftsgesicherten
    # Text matchen kann statt auf einen rohen Vier-Felder-Scan.
    strukturierter_fehler_text = getattr(puls, "strukturierter_fehler_text", "") or ""
    strukturierter_fehler_art = getattr(puls, "strukturierter_fehler_art", "") or ""
    werkzeug_abweichung = (werkzeug_probe.fehler
                          if werkzeug_probe is not None else None)
    if werkzeug_abweichung is not None:
        abbruch_grund, abbruch_beleg = werkzeug_abweichung, ""
        # #5795: scheiterte schon die Probe am Anbieter, reist dessen Fehler mit.
        # Der Lauf bleibt run_error mit leerer Antwort.
        probe_fehler = werkzeug_probe.probe_fehler
        if probe_fehler is not None:
            strukturierter_fehler = True
            strukturierter_fehler_text = probe_fehler.text or probe_fehler.status or ""
            strukturierter_fehler_art = (
                "provider" if probe_fehler.kind == adapter_puls.KIND_PROVIDER_ERROR
                else "local")
            if isinstance(probe_fehler, _ClaudeKontingentAbsage):
                abbruch_grund = "kontingent_erschoepft"
        stdout = ""
        sys.stderr.write("FEHLER: %s\n" % werkzeug_abweichung)
    elif notbremse and treffer is not None:
        abbruch_grund, abbruch_beleg = treffer.grund_code, treffer.belegzeile
    elif notbremse:
        abbruch_grund, abbruch_beleg = "notbremse", ""
    elif treffer is not None:
        abbruch_grund, abbruch_beleg = treffer.grund_code, treffer.belegzeile
    elif pi_aborted:
        abbruch_grund, abbruch_beleg = "pi_abgebrochen", "agent_settled/stopReason aborted"
    elif pi_unvollstaendig:
        abbruch_grund, abbruch_beleg = "pi_unvollstaendig", "stopReason=" + pi_stop_reason
    elif pi_zu_lang:
        abbruch_grund = "pi_antwort_zu_lang"
        abbruch_beleg = getattr(puls, "unauswertbar_beleg", "") or (
            "Antwortzeile ueber %d Bytes" % PI_ZEILE_MAX)
    elif strukturierter_fehler:
        # MW9 E2: nur native Claude-Endabsage, hinter allen bestehenden
        # Vorrang-Riegeln. Kein Puls-Signal: Timeout/Exit/Status bleiben gleich.
        if args.cli == "claude" and getattr(puls, "claude_kontingent_erschoepft", False):
            abbruch_grund, abbruch_beleg = "kontingent_erschoepft", ""
        else:
            # E3: benannter Grund je CLI; Rueckfall nur fuer neue CLIs.
            abbruch_grund, abbruch_beleg = _GRUND_STRUKTURIERTER_FEHLER.get(
                args.cli, "strukturierter_fehler"), ""
    elif fakten_fehler is not None or unauswertbar:
        abbruch_grund = fakten_fehler if fakten_fehler is not None else _GRUND_UNAUSWERTBAR.get(
            args.cli, "unbekanntes_ereignis")
        abbruch_beleg = ""
        if (abbruch_grund == "pi_unbekanntes_ereignis"
                and getattr(args, "pruef_art", None) == "treue"):
            # PI-A10: kontra.ist_adapter_ende_mit_antwort zaehlt jedes
            # `*_unbekanntes_ereignis` mit Befund-Form als Antwort (gemessen fuer
            # claude/opencode/agy). Auch gescheiterte Zusatz-Duldung bleibt
            # unvollstaendig; benannte IO-Fehler werden nicht umgeschrieben.
            abbruch_grund = "pi_strom_unvollstaendig"
        # W-KONT-ADAPTER-1 S1/K2: `unauswertbar_beleg` traegt das erste ANDERE
        # unauswertbare Ereignis. Zaehlt die geduldete ueberlange Zeile mit
        # (Bedingung 2/3 nicht erfuellt), gewinnt das chronologisch erste
        # Ereignis: kam vor ihr ein anderes, bleibt dieses; kam sie zuerst, ist
        # ihr getrennt gehaltener Beleg der richtige. Er geht wie stdout/stderr
        # unveraendert in die Envelope (kein Ausgabe-Riegel mehr, E1b-B).
        diagnose = getattr(puls, "unauswertbar_beleg", None)
        if diagnose is None and fakten is not None:
            diagnose = fakten.zusatz_beleg
        if (ueberlang_geduldet and not ueberlang_geduldet_sauber
                and not getattr(puls, "ueberlang_anderes_zuerst", False)):
            diagnose = getattr(puls, "ueberlang_beleg", None) or diagnose
        if diagnose:
            abbruch_beleg = diagnose
    else:
        abbruch_grund, abbruch_beleg = None, ""

    # #6530: Ausfall der ersten Sperr-Schicht. Ein schon gesetzter Grund behaelt Vorrang;
    # der Bau-Lauf bleibt gueltig, beim Pruefer mit Befehlen zaehlt das Urteil nicht.
    agy_waechter = waechter_grund = None
    if agy_protokoll:
        ausfaelle, geladen = _agy_waechter_protokoll(agy_protokoll)
        if ausfaelle:
            sys.stderr.write("WAECHTER-AUSFALL: agy-Haken %d-mal ausgefallen - diese Aufrufe "
                             "liefen nur mit den --settings-Regeln (%s).\n"
                             % (len(ausfaelle), agy_protokoll))
        behalten = bool(ausfaelle)
        if not behalten:
            try:
                Path(agy_protokoll).unlink(missing_ok=True)
            except OSError as exc:  # ein fertiger Lauf endet daran nie
                sys.stderr.write("WARNUNG: agy-Protokoll %s nicht geloescht (%s).\n"
                                 % (agy_protokoll, type(exc).__name__))
                behalten = True
        if behalten:
            # Als Adapter-Datei belegen, sonst meldet build.py eine fremde Datei.
            st = os.stat(agy_protokoll)
            angelegte_dateien[agy_protokoll] = [st.st_mtime_ns, st.st_ctime_ns,
                                                st.st_size, st.st_mode, st.st_ino]
        agy_waechter = {"ausfaelle": len(ausfaelle), "geladen": geladen,
                        "protokoll": agy_protokoll if behalten else None}
        # Ein Ausfall zaehlt immer; fehlender Ladebeleg nur bei sonst gruenem Lauf mit
        # Befehlen oder begrenztem Lesen (#6477 E4).
        # E8: bei begrenztem Lesen verdeckt "unbekanntes Ereignis" den Ausfall nicht,
        # denn kontra.py zaehlt diesen Grund als Antwort.
        if ((abbruch_grund is None
             or (begrenztes_lesen and abbruch_grund == "agy_unbekanntes_ereignis"))
                and not getattr(args, "erlaube_datei_schreiben", False)
                and (ausfaelle or (not geladen
                                   and (begrenztes_lesen or _agy_befehl_erlaubt(argv))
                                   and returncode == 0 and stdout.strip()))):
            waechter_grund = abbruch_grund = (
                "agy_waechter_ausfall" if ausfaelle else "agy_waechter_nicht_messbar")
            abbruch_beleg = ausfaelle[0] if ausfaelle else "kein Ladebeleg im agy-Protokoll"
            sys.stderr.write("AUSFALL: agy-Pruefer-Lauf zaehlt nicht (%s).\n" % waechter_grund)

    # SYS-HERKUNFT-01 E3 Teil 2: KEIN agy-Sonderpfad mehr. agy laeuft jetzt ueber
    # den strukturierten Stream-Zweig (`_strukturiert_stdout`), genau wie opencode
    # und claude — `raw_output` ist bereits aus den `agent_response`-`text_delta`
    # gebaut, ein `result` mit status != SUCCESS hat den Fail-closed-Merker
    # (`lauf_strukturierter_fehler` -> `agy_result_error`) armiert. Der alte
    # `_agy_json_auspacken`-Aufruf ist ersatzlos entfallen (kein Doppelweg).

    # --- Lauf-Fakten fuer den Aufrufer (W-NEU-ADAPTER-REASON-1) ---
    # Der Grund eines Fehlschlags lebte bisher NUR im stderr und wurde verworfen ->
    # der Aufrufer sah 'leere Antwort + returncode' OHNE Warum und konnte 'Modell am
    # Limit / Provider-Serverfehler' nicht von 'kurzer Wackler' trennen (er retryte
    # dasselbe tote Modell). Jetzt reicht der Adapter zwei reine FAKTEN mit, KEINE
    # GO/NO-GO- oder Wechsel-Deutung (die bleibt Aufrufer-Politik, gegencheck.py):
    #   * stderr_tail: begrenzter Fehler-Kanal-Auszug. Er landet in einem EIGENEN
    #     meta-Feld, NICHT in raw_output -> der Verdikt-Kanal (stdout) bleibt rein,
    #     die alte Sorge 'stderr verfaelscht die Verdikt-Deutung' bleibt gewahrt.
    #     Unveraendert aus stdout/stderr (kein Ausgabe-Riegel mehr, E1b-B).
    #   * run_status: grobe, quelle-nahe Einordnung des LAUFS aus returncode+Leere.
    stderr_tail = ausfall_beleg.stderr_auszug(stderr, STDERR_TAIL_MAX)
    if werkzeug_abweichung is not None or waechter_grund is not None:
        run_status = "run_error"
    elif (strukturierter_fehler or unauswertbar or pi_unvollstaendig or fakten_fehler) and treffer is None and not notbremse and not pi_aborted:
        # E2 fail-closed: ein GETYPTES Fehlerereignis (strukturierter_fehler) ODER
        # ein unbekanntes/unparsebares Ereignis (unauswertbar) im strukturierten
        # opencode-Strom -> Ende nicht sicher/nicht gruen. `run_error` UNABHAENGIG
        # von returncode/stdout: opencode beendet sich sauber mit 0, ein Teiltext
        # kann schon in raw_output stehen, und beim Fehler-Rennen feuert der
        # Sofort-Kill nicht -> nie ein stilles ok mit Teil-Antwort. Ein echter
        # Riegel/die Notbremse hat Vorrang und bleibt `abgebrochen`; hier ist der
        # Merker der ALLEINIGE Grund.
        run_status = "run_error"
    elif abbruch_grund is not None:
        run_status = "abgebrochen"  # ein Riegel/die Notbremse hat den Lauf beendet
    elif returncode == 0 and stdout.strip():
        run_status = "ok"
    elif returncode == 0:
        run_status = "empty"       # lief sauber, lieferte aber nichts (OpenCode-Leerlauf)
    else:
        run_status = "run_error"   # innerer returncode != 0 (z.B. Provider-Serverfehler)

    # raw_output = stdout (Antwort-/Verdikt-Kanal, rein); Diagnose separat in meta.
    # Die Envelope geht AUCH beim Abbruch raus — ohne das waere der benannte Grund
    # wieder verschluckt und die Welle haette ihr Ziel verfehlt.
    envelope = {
        "cli": args.cli,
        "model": args.model,
        "raw_output": stdout,
        "meta": {
            "duration_s": duration,
            "returncode": returncode,
            "run_status": run_status,
            "stderr_tail": stderr_tail,
            # --- W-NEU-ADAPTER-ZUSTAND-1, additiv (D5: der Grund reist im
            # Beipack, NICHT im Exit-Code) ---
            "abbruch_grund": abbruch_grund,   # Beispiele (nicht vollstaendig): kontingent_erschoepft|kreist|still|notbremse|opencode_strukturierter_fehler|opencode_unbekanntes_ereignis|claude_result_is_error|claude_unbekanntes_ereignis|agy_result_error|agy_unbekanntes_ereignis|null
            "abbruch_beleg": abbruch_beleg,   # ausloesende Zeile
            # --- SYS-PRUEFER-ROBUST-01 W-D2-ADAPTER, additiv ---
            # Herkunftsgesichertes Fehler-Signal fuer die Ersatzwahl (gegencheck.py):
            # Bool + WORTLAUT + ART des getypten Anbieter-/Lokal-Fehlers,
            # notbremse-unabhaengig. Kein bestehendes Feld veraendert.
            "strukturierter_fehler": bool(strukturierter_fehler),
            "strukturierter_fehler_text": strukturierter_fehler_text,
            "strukturierter_fehler_art": strukturierter_fehler_art,
            "zustand": puls.zustand(),        # arbeitet|steht|blockiert
            "bytes_stdout": puls.bytes_stdout,
            "bytes_stderr": puls.bytes_stderr,
            "last_activity_at": puls.last_activity_at,
            # --- SYS-HERKUNFT-01 E1, additiv (im Envelope gefuehrt) ---
            # In E1 noch NICHT verhaltenswirksam: die Stille-Phasen lesen weiter
            # `bytes_stdout` (Umstellung auf diese Kennung = E4). Bei den drei
            # heute unstrukturierten CLIs bleibt sie False, bis E2/E3 die
            # Ereignisse typisieren (nur `model_text` setzt sie).
            "antwort_begonnen": puls.antwort_begonnen,
            # --- W-LADELAST-1, additiv: welche Dienste dieser Lauf aus/an hatte
            # (nur Namen). `None` = nicht opencode, keine Sperre vorgesehen.
            "dienst_sperre": dienst_sperre,
            "adapter_dateien": angelegte_dateien,
        },
    }
    if fakten is not None and fakten.gestartet:
        envelope["meta"].update(fakten.meta())
        if (fakten.zusaetze and fakten_fehler is None and run_status == "ok"):
            sys.stderr.write("[adapter] harmloser Zusatz nach vollstaendigem Abschluss geduldet\n")
    if hasattr(puls, "code_review_stream"):
        envelope["meta"]["code_review_stream"] = puls.code_review_stream
    if werkzeug_probe is not None:
        if werkzeug_probe.name == "ohne-werkzeuge":
            envelope["meta"]["ohne_werkzeuge"] = werkzeug_probe.spur
        else:
            envelope["meta"]["werkzeug_profil"] = {
                "name": werkzeug_probe.name, **werkzeug_probe.spur}
    if bild_beleg:
        envelope["meta"]["bilder"] = bild_beleg
    if papier_pfade:
        if lese_grenze_warnung is not None:
            envelope["meta"]["lese_grenze_warnung"] = lese_grenze_warnung
        envelope["meta"]["lese_nachweis"] = puls.papier_leseprotokoll.nachweis()
        if getattr(args, "pruef_art", None) in ("go_nachpruefung", "go_sichtung"):
            proof = envelope["meta"]["lese_nachweis"]
            proof["zustand"] = ("fremd_gelesen" if proof["fremd_gelesen"] else
                                "belegt_ohne_fremd" if proof["erfolgreiche_pfade"] else
                                "kein_nachweis")
        envelope["meta"]["lese_kontrollantwort"] = lese_kontrollantwort(stdout)
    if args.cli == "pi":
        envelope["meta"]["pi_werkzeug_spur"] = puls.pi_werkzeug_spur.spur
        envelope["meta"]["pi_verbrauch"] = puls.pi_verbrauch.ergebnis()
        _pi = puls.pi_verbrauch.daten
        _pi_zahlen = None
        if _pi["anfragen"] > 0 and _pi["pflicht_fehlt"] > 0:
            # B2: input/output fehlte in mindestens einer gezaehlten Antwort ->
            # keine Generation, keine Null als Messwert.
            _pi_zahlen = {"unvollstaendig": True}
        elif _pi["anfragen"] > 0:
            # B1: pi meldet `input` OHNE Cache (cache-stats.js: promptTokens =
            # input + cacheRead + cacheWrite). Der Exporter bildet total aus
            # input+output und verwirft ein eigenes total -> Eingabe GESAMT.
            # Audit R2: fehlte `cacheRead`/`cacheWrite` in einer gezaehlten Antwort,
            # ist der Cache-Anteil unbekannt (nicht 0): nur die gemeldete Eingabe,
            # keine Cache-Details, Huelle `verbrauch_cache="fehlt"`.
            if _pi["cache_fehlt"] > 0:
                _pi_zahlen = {"input_tokens": _pi["eingabe"],
                              "output_tokens": _pi["ausgabe"], "cache_fehlt": True}
            else:
                _pi_eingabe = _pi["eingabe"] + _pi["cache_lesen"] + _pi["cache_schreiben"]
                _pi_zahlen = {"input_tokens": _pi_eingabe, "output_tokens": _pi["ausgabe"],
                              "total_tokens": _pi_eingabe + _pi["ausgabe"],
                              "cache_read": _pi["cache_lesen"],
                              "cache_creation": _pi["cache_schreiben"]}
        _quelle = _verbrauch_in_spur("pi", args.model, _pi_zahlen)
        if _quelle == "pi" and not puls.pi_verbrauch.ergebnis()["token_vollstaendig"]:
            _LETZTER_LAUF["verbrauch_quelle"] = "pi_unvollstaendig"
    if args.cli == "opencode":
        # Kontext-Preisstufen gelten je Modellaufruf, nicht fuer die Lauf-Summe.
        for _zahlen in puls.opencode_verbrauch.zahlen() or [None]:
            _verbrauch_in_spur("opencode", args.model, _zahlen)
    if args.cli == "agy":
        envelope["meta"]["agy_verbrauch"] = puls.agy_verbrauch.ergebnis()
        envelope["meta"]["agy_waechter"] = agy_waechter
        _verbrauch_in_spur("agy", args.model, puls.agy_verbrauch.zahlen())
    if args.cli == "pi":
        envelope["meta"].update({"thinking_verlangt": args.effort,
            "thinking_gemessen": pi_thinking, "thinking_abweichung": pi_abweichung,
            "stop_reason": pi_stop_reason})
    # S1a-1: dieselben Werte zusaetzlich in den Uebergabe-Slot, damit die
    # Trace-Huelle sie mitschreiben kann. Sie sieht sonst NUR den Exit-Code —
    # `cmd_run` gibt einen int zurueck, alles Weitere geht auf stdout hinaus
    # (Audit-Runde 1, Blocker 3). KEIN Modelltext: `raw_output` bleibt draussen.
    _LETZTER_LAUF.update({
        "duration_s": duration,
        "returncode": returncode,
        "run_status": run_status,
        "abbruch_grund": abbruch_grund,
    })
    sys.stdout.write(json.dumps(envelope, ensure_ascii=False) + "\n")
    if werkzeug_abweichung is not None:
        exit_code = EX_RUN_ERROR
    elif notbremse:
        # SYS-ADAPTER-ZEITPUNKT-01: NACH dem Senden - das Modell kann gelaufen
        # sein (das Kind lief bereits und wurde gekillt).
        exit_code = EX_TIMEOUT     # Bedeutung unveraendert: Zeitgrenze gerissen
    elif abbruch_grund is not None:
        # SYS-ADAPTER-ZEITPUNKT-01: NACH dem Senden - das Modell kann gelaufen
        # sein (drei moegliche Quellen: Puls-Riegel, getyptes Fehlerereignis,
        # unauswertbares Ereignis - am Zeitpunkt aendert das nichts, NACH).
        exit_code = EX_RUN_ERROR   # Zustands-Abbruch = Lauf-Fehler (D5, kein neuer Code)
    # D5 / #5111: kein neuer Exit-Code; ohne Antwort ist der Lauf kein Erfolg.
    # Die Huelle steht schon auf stdout. run_error MIT Antwort bleibt Exit 0.
    elif run_status == "empty":
        sys.stderr.write("AUSFALL: leere Modell-Antwort (run_status=empty) - kein Erfolg\n")
        exit_code = EX_RUN_ERROR
    elif run_status == "run_error" and not stdout.strip():
        sys.stderr.write("AUSFALL: Lauf-Fehler (run_status=run_error, returncode=%s)\n"
                         % returncode)
        exit_code = EX_RUN_ERROR
    else:
        # SYS-ADAPTER-ZEITPUNKT-01: NACH dem Senden - das Modell ist gelaufen.
        exit_code = EX_OK
    # #5812 cr-3: build behaelt nur die ersten 500 stderr-Zeichen als Fehler.
    # Die Sammelzeile darf deshalb keine eigentliche Fehlermeldung verdraengen.
    if args.cli == "pi" and getattr(puls, "pi_verworfen_anzahl", 0):
        sys.stderr.write(
            "[pi] verworfen: Anzahl=%d type=tool_execution_end PI_ZEILE_MAX=%d Bytes; "
            "Lese-Beleg fehlt\n" % (puls.pi_verworfen_anzahl, PI_ZEILE_MAX))
    return exit_code


def _auto_set_id():
    """F2a (W-LANGSTACK-SETID-AUTO): fehlende --set-id aus dem Arbeitsverzeichnis
    ableiten. Quelle = os.getcwd() (der ausloesende Ort). Fail-open, Praezedenz
    welle_abschluss_engine.py:779-780: Hauptordner/unbekannter Pfad -> None, dann
    bleibt der sichtbare Platzhalter TRACE_UNBEKANNT (_trace_felder :533), kein
    Absturz, keine erfundene Kennung.

    Fuellt NUR die Mitschrift-Kennung. W-ABBAU-11: `ticket-<nr>` aus dem
    Ticket-Ordner (`set_schalter.ticket_kennung_aus_cwd`), wie `_auto_welle_id`
    daneben.
    """
    import set_schalter
    return set_schalter.ticket_kennung_aus_cwd(os.getcwd())


def _auto_welle_id():
    """B1 (W-LANGSTACK-WELLEID-AUTO): fehlende --welle-id ableiten. Seit
    W-ABBAU-3 E5 kommt sie aus dem Ticket-Ordner
    (`set_schalter.ticket_kennung_aus_cwd(os.getcwd())` -> `ticket-<nr>`), nicht
    mehr aus dem Claim in der Sperrtafel. Kein Ticket-Ordner -> None, dann
    bleibt der sichtbare Platzhalter TRACE_UNBEKANNT (`_trace_felder`), keine
    erfundene Kennung. Reine Zeichenketten-Arbeit, kein Datei-Zugriff; ein
    fehlender Import von `set_schalter` endet laut (Modul lebt).
    """
    import set_schalter
    return set_schalter.ticket_kennung_aus_cwd(os.getcwd())


def _kern_waechter_ziel(args):
    """Ziel des Kern-Schalter-Wächters (SYS-FIXDIENST-01 E2 (b)): genau die Wurzel-Logik von `cmd_run`
    (`wurzeln.aufloesen`); ausdruecklich genannt (Parameter oder Umgebung) -> `workspace_root`, sonst
    das Arbeitsverzeichnis. `WurzelFehler` -> None (der Lauf meldet den Fehler selbst wie bisher)."""
    try:
        w = wurzeln.aufloesen(
            __file__,
            workspace_root=getattr(args, "workspace_root", None),
            control_root=getattr(args, "control_root", None))
    except wurzeln.WurzelFehler:
        return None
    if w.herkunft["workspace_root"] in (wurzeln.QUELLE_PARAMETER, wurzeln.QUELLE_UMGEBUNG):
        return w.workspace_root
    return os.getcwd()


def _mit_kern_waechter(fn, args):
    """Kern-Schalter-Wächter um `fn(args)` (SYS-FIXDIENST-01 E2 (b), Ticket #4768): liest `core.worktree`
    und `core.bare` der gemeinsamen Git-Config des Lauf-Ziels vor dem Lauf und vergleicht danach. Befund:
    Zeile `KERN-SCHALTER-BEFUND:` sofort auf stderr; ein sonst gruener Exit 0 wird `EX_RUN_ERROR`, jeder
    andere Exit bleibt. Eine Ausnahme des Laufs wird nie verdraengt (der Vergleich laeuft im finally in
    eigenem try/except). Kein Selbst-Heilen, nur der Befehl wird gedruckt."""
    waechter = None
    try:
        ziel = _kern_waechter_ziel(args)
        if ziel is not None:
            try:
                from scripts import ks_ort_git
            except ImportError:
                import ks_ort_git
            waechter = ks_ort_git.kern_waechter(ziel)
    except Exception as exc:  # noqa: BLE001 — Systemgrenze: der Wächter ist Beigabe, kein Tor
        sys.stderr.write("WARNUNG (Kern-Wächter): nicht angelegt — %s: %s\n"
                         % (type(exc).__name__, exc))
        waechter = None
    try:
        rc = fn(args)
    finally:
        if waechter is not None:
            try:
                waechter.nachher_vergleich()
            except Exception as exc:  # noqa: BLE001 — Melden, nie die Ausnahme des Laufs verdraengen
                try:
                    sys.stderr.write("WARNUNG (Kern-Wächter): Nachher-Vergleich ausgefallen — %s: %s\n"
                                     % (type(exc).__name__, exc))
                except Exception:  # noqa: BLE001
                    pass
    if waechter is not None and waechter.befund_zeilen and not rc:
        return EX_RUN_ERROR
    return rc


def _startname_setzen(args):
    """#5420/#6084: Startname aus Grundzuordnung und optionaler Karten-Aufgabe,
    bei Aenderung laut; so nennen Start, Bericht und Mitschrift denselben Namen.
    Eine genannte Denkstufe folgt dem Startnamen (bei agy laeuft die aus dem Namen),
    auch wenn der Name selbst schon der Startname ist."""
    if (args.cli == "claude" and args.model in model_registry.CLAUDE_ALIASE
            and not os.environ.get("KS_FAKE_CLI")):
        import modellkarte
        try:
            args.model = modellkarte.agent_alias(args.model)
        except (modellkarte.ModellkarteError, OSError, UnicodeError):
            # Name bleibt stehen; der Riegel liest selbst und lehnt benannt ab.
            return
    aufgabe = getattr(args, "aufgabe", None)
    grund: str | None = model_registry.startgrund(args.model, aufgabe=aufgabe)
    if grund is None:
        return
    start: str = model_registry.startname(args.model, aufgabe=aufgabe)
    if start != args.model:
        sys.stderr.write("HINWEIS (Startname): %s startet als %s — %s\n"
                         % (args.model, start, grund))
        args.model = start
    stufe: str = start.rpartition("-")[2]
    effort: str | None = getattr(args, "effort", None)
    if effort and effort != stufe and ("-" + stufe) in AGY_STUFEN_SUFFIXE:
        sys.stderr.write("HINWEIS (Startname): Denkstufe %s gilt nicht, Lauf und "
                         "Mitschrift von %s nennen %s (Stufe des Startnamens)\n"
                         % (effort, start, stufe))
        args.effort = stufe


def main(argv=None):
    parser = argparse.ArgumentParser(description="cli_adapter — ein fremdes CLI-Modell headless (Mechanismus).")
    sub = parser.add_subparsers(dest="cmd")
    pr = sub.add_parser("run", help="Ein CLI-Modell mit einem Prompt laufen lassen.")
    pr.add_argument("--cli", required=True, choices=sorted(CLIS), help="opencode | claude | agy | pi.")
    pr.add_argument("--model", required=True, help="Modellname (CLI-eigenes Format).")
    pr.add_argument("--aufgabe", choices=("pruefung",), default=None,
                    help="Explizite Aufgaben-Zuordnung aus Tabelle E; sonst Grundzuordnung.")
    pr.add_argument("--prompt-file", required=True, help="Pfad zur Prompt-Datei.")
    pr.add_argument("--effort", default=None, help="Denkstufe (low|medium|high; CLI-abhaengig).")
    pr.add_argument("--rolle", default=None,
                    help="OPTIONAL (SYS-NEUTRAL-REST A4): Rollen-Name aus "
                         ".opencode/agent/<name>.md — startet den Lauf IN dieser "
                         "Rolle (Kopfzeilen = Rechte, Koerper = Auftrag) bei "
                          "--cli opencode/pi; unbekannter Name = Exit 2 (fail-closed, "
                         "kein stiller Rueckfall auf die Standard-Rolle). Bei "
                         "--cli agy/claude nur Mitschrift-Feld (kein Start-Schalter).")
    pr.add_argument("--freigabe-ausnahme", default=None, metavar="GRUND",
                    help="Nicht-leerer Pflicht-Grund fuer eine laute Freigabe-Ausnahme; nie in Pruef-Rollen.")
    pr.add_argument("--wahl-grund", default=None,
                    help="Freiwilliger Grund der Modellwahl fuer die Lauf-Spur.")
    pr.add_argument("--lauf-rolle", default=None, choices=TRACE_LAUF_ROLLEN,
                    help="Aufgabe und Freigabe-Pruefung vor dem Start — %s. "
                         "Ohne Angabe gilt bauer, mit --helfer-lauf helfer. "
                         "Fehlende Freigabe oder unbekannter Wert = Exit 2, kein Start. "
                         "Zugleich Mitschrift (Merkmal rolle), kein CLI-Schalter; "
                         "die Warnung bei fehlendem Rollen-Etikett bleibt."
                         % "|".join(TRACE_LAUF_ROLLEN))
    pr.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT,
                    help="Aeusserste Zeit-NOTBREMSE in s. Standard %s = AUS "
                         "(Hans-Entscheid D1: keine Zeitgrenze ab Werk, weil es "
                         "Bauten gibt, die 2 h und mehr brauchen). N>0 schaltet "
                         "sie fuer DIESEN Aufruf ein; greift sie, ist der Exit 4 "
                         "(Timeout) und meta.abbruch_grund='notbremse'. Ohne Wert "
                         "endet ein Lauf nur ueber die drei Zustands-Riegel."
                         % DEFAULT_TIMEOUT)
    # Schwellen der drei Zustands-Riegel + Puls-Datei — kein Wert ist fest
    # verdrahtet (P0 "keine stillen Limits"). Definiert wird das EINMAL in
    # adapter_puls; hier wird es nur angehaengt, nicht ein zweites Mal gebaut.
    adapter_puls.fuege_argumente_hinzu(pr)
    # OPTIONAL: Kennung fuer die Mitschrift (der Absturz-Merker ist seit
    # W-ABBAU-3 E5 gestrichen).
    pr.add_argument("--welle-id", default=None,
                    help="OPTIONAL: Welle-ID fuer die Mitschrift; ohne Angabe "
                         "`ticket-<nr>` aus dem Ticket-Ordner.")
    pr.add_argument("--set-id", default=None,
                    help="OPTIONAL: Set-ID fuer die Mitschrift.")
    pr.add_argument("--pruefung-id", default=None,
                    help="OPTIONAL: Kennung des Pruefvorgangs fuer die Mitschrift.")
    pr.add_argument("--pruef-runde", default=None,
                    help="OPTIONAL: Ueberarbeitungs-Runde fuer die Mitschrift.")
    pr.add_argument("--pruef-platz", default=None,
                    help="OPTIONAL: Pruefer-Platz fuer die Mitschrift.")
    pr.add_argument("--bau-versuch", type=int, default=None,
                    help="Bau-Versuch ab 1, nur Mitschrift.")
    pr.add_argument("--bau-weiterzug", type=int, default=None,
                    help="Weiterer Zug im selben Bau-Aufruf ab 1, nur Mitschrift.")
    pr.add_argument("--bau-stufe", type=int, default=None,
                    help="Bau-Stufe ab 0, nur Mitschrift.")
    pr.add_argument("--bau-wechsel", choices=("modell", "konto"), default=None,
                    help="Art des Bau-Wechsels, nur Mitschrift.")
    pr.add_argument("--pruef-versuch", default=None,
                    help="OPTIONAL: Anlauf auf dem Pruefer-Platz fuer die Mitschrift.")
    pr.add_argument("--main-root", default=None,
                    help="WIRKUNGSLOS seit W-ABBAU-3 E5 (frueher Test-Seam der "
                         "Sperrtafel); bleibt fuer alte Aufrufer stehen.")
    # S1-1 (SYS-BAUSYSTEM-01): WO der Lauf arbeitet und WELCHE Fassung des
    # Bau-Systems dabei gilt. Beide OPTIONAL und additiv — ohne sie laeuft der
    # Adapter exakt wie vor dieser Welle (das Kind erbt unser Verzeichnis).
    # Aufgeloest wird ueber `scripts/wurzeln.py` (S0-2), damit es EINE
    # Vorrang-Kette gibt und nicht hier eine zweite entsteht.
    pr.add_argument("--out-dir", default=None,
                    help="OPTIONAL: Schreibziel des Bau-Aufrufs; ausserhalb des Tickets "
                         "oertlicher Lauf. Aendert nicht das Arbeitsverzeichnis.")
    pr.add_argument("--workspace-root", default=None,
                    help="OPTIONAL (S1-1): Verzeichnis, in dem der Lauf "
                         "ARBEITEN soll. Wirkt dreifach: `cwd` des Kindes, "
                         "`--dir` bei opencode. Ohne Angabe (und ohne ENV "
                         "REPO_ROOT) bleibt alles wie bisher — die Vorgabe des "
                         "Aufloesers verschiebt den Lauf NICHT.")
    pr.add_argument("--control-root", default=None,
                    help="OPTIONAL (S1-1): Fassung des Bau-Systems, die "
                         "erreichbar bleiben soll (Rollen/Regeln/Hooks). Geht "
                         "als `--add-dir` an claude und agy; opencode hat "
                         "keinen gemessenen Schalter dafuer (die Verzeichnis-"
                         "Verknuepfung S1-3 ist verworfen, #1226). Wirkt nur zusammen mit "
                         "einem ausdruecklichen --workspace-root.")
    # S1c (SYS-SICHTBARKEIT-01): WOFUER der Lauf gefahren wird. Rein fuer die
    # Mitschrift — keine Lock-Beruehrung, keine sonstige
    # Verhaltensaenderung. `choices` macht die Ablehnung eines Fremdwerts zu
    # Exit 2, ohne eigene Pruef-Zeile: dieselbe fail-closed Haltung wie
    # `--rolle`, aber an der Stelle, an der argparse sie ohnehin schon kann.
    cli_anlaesse = tuple(a for a in TRACE_ANLAESSE if a != "sitzung")
    pr.add_argument("--anlass", default=None, choices=cli_anlaesse,
                    help="OPTIONAL (S1c): Wofuer der Lauf war — %s. Nur fuer "
                         "die Mitschrift. Unbekannter Wert = Exit 2 "
                         "(fail-closed). Fehlt der Schalter, steht '%s' im "
                         "Eintrag — sichtbar, nicht stumm."
                          % ("|".join(cli_anlaesse), TRACE_UNBEKANNT))
    # W-CLAUDE-SCHREIB-1 (SYS-CLAUDE-SCHREIB-01): EINZWECK-Schalter mit
    # Verhaltenswirkung — gibt dem Claude-Bauzweig headless die
    # Schreib-Erlaubnis (_claude_argv: --permission-mode acceptEdits +
    # --allowedTools Write Edit plus die benannte Befehls-Liste
    # CLAUDE_BAU_BEFEHLS_REGELN, W-KONT-BAUER-BEFEHLE-1). Wird AUSSCHLIESSLICH
    # vom Bau-Weg gesetzt
    # (build.py run_adapter, neben --anlass bau); kein Pruef-/Audit-/Panel-/
    # smoke-/langstack-Pfad setzt ihn. Default False = fail-closed (Review-
    # Pfad schreiblos). Bewusst NICHT aus --anlass abgeleitet: --anlass bleibt
    # ein reines Mitschrift-Feld ohne Verhaltenswirkung.
    pr.add_argument("--erlaube-datei-schreiben", action="store_true",
                    default=False,
                    help="Bau-Weg (build.py) und Papier-Schreiben ueber einen Helfer "
                         "(auch mit --helfer-lauf erlaubt): gibt dem Claude-Zweig "
                         "headless Schreib-Erlaubnis (--permission-mode "
                         "acceptEdits + --allowedTools Write Edit) plus die "
                         "feste Befehls-Liste CLAUDE_BAU_BEFEHLS_REGELN "
                         "(Python-Aufrufe, lesendes git). Auf "
                         "Pruef-Pfaden NIE setzen — Default aus ist "
                         "fail-closed. Kein stilles Limit: der Zweck steht "
                         "hier sichtbar.")
    # E7.12e (a), #2678: Einzweck-Schalter mit Wirkung nur auf die Reihenfolge der
    # Start-Warteschlange. Default aus = Stelle cli_adapter, Rang 5 (fail-closed).
    pr.add_argument("--helfer-lauf", action="store_true", default=False,
                    help="Nur fuer Helfer-Laeufe (lesen, recherchieren, Papier schreiben): der "
                         "Lauf kommt in der Start-Warteschlange vor Pruefung (Rang 4) und Bau "
                         "(Rang 5) dran (Rang 2). Nie bei einem Bau setzen: zusammen mit "
                         "--anlass bau oder --lauf-rolle bauer/planer/test-schreiber bricht der "
                         "Aufruf mit Exit 2 ab. Ohne den Schalter bleibt es Rang 5.")
    # W-NUTZ-VERGLEICH-1: Werkzeug-Satz fuer den claude-Zweig. Ohne Angabe
    # bleibt der argv byte-gleich; fuer andere CLIs laut abgewiesen (Exit 2).
    pr.add_argument("--ohne-werkzeuge", action="store_true", default=False,
                    help="Ohne Werkzeuge und Dienste: nur CLIs mit Nachweis; "
                         "sonst laute Ablehnung. claude prueft die leeren Listen "
                         "mit einer harmlosen Probe vor der echten Nachricht.")
    pr.add_argument("--bild", action="append", default=None,
                    help="Bild (JPEG, PNG, WebP, GIF), wiederholbar, in dieser "
                         "Reihenfolge vor dem Text. Nur --cli claude mit "
                         "--ohne-werkzeuge.")
    pr.add_argument("--nur-web", action="store_true", default=False,
                    help="Nur WebSearch und WebFetch, keine Dienste, keine "
                         "anderen Werkzeuge: nur claude (sonst laute "
                         "Ablehnung, Exit 2). Eine Probe vor der echten "
                         "Nachricht prueft die gemeldete Werkzeugliste exakt; "
                         "Abweichung bricht ab. Schliesst sich mit anderen "
                         "Werkzeug-Schaltern aus.")
    pr.add_argument("--nur-notion-lesen", action="store_true", default=False,
                    help="Nur lesender Notion-Zugang (notion-search, "
                         "notion-fetch, notion-query-data-sources), keine "
                         "anderen Werkzeuge: nur claude (sonst laute "
                         "Ablehnung, Exit 2). Die Probe verlangt genau diese "
                         "drei Namen und den Dienst notion=connected; sonst "
                         "Abbruch. Anmeldung haelt das Programm selbst, kein "
                         "Token im Adapter. Schliesst sich mit anderen "
                         "Werkzeug-Schaltern aus.")
    pr.add_argument("--claude-werkzeuge", default=None,
                    help="NUR --cli claude: kommagetrennte eingebaute "
                         "Werkzeuge (-> claude --tools), z.B. 'Read,Grep,Glob'. "
                         "Nur diese sind im Lauf vorhanden.")
    pr.add_argument("--claude-freigabe", action="append", default=None,
                    help="NUR --cli claude, wiederholbar: Rechte-Regel, die "
                         "ohne Rueckfrage laeuft (-> claude --allowedTools), "
                         "z.B. 'Bash(python rag_suche.py search *)'.")
    pr.add_argument("--claude-code-review", action="store_true",
                    help="#3236: gemessene Review-Rechte und vollstaendiger zugeordneter Stream")
    pr.add_argument("--claude-setting-sources", default=None,
                    help="NUR --cli claude: Quellenliste user,project,local fuer "
                         "--setting-sources. Ohne Angabe unveraendert; "
                         "user schliesst Projektquellen aus, nicht Benutzer-Hooks.")
    pr.add_argument("--prompt-fassung", type=prompt_fassung_argument, default=None,
                    help="W5a: 12-stellige Hex-Kennung der Prompt-Vorlage (optional)")
    pr.add_argument("--pruef-art", default=None, choices=TRACE_PRUEF_ARTEN,
                    help="OPTIONAL (E11b-0): Welche Pruefart der Lauf war — %s. "
                         "Nur fuer die Mitschrift. Unbekannter Wert = Exit 2 "
                         "(fail-closed). Fehlt der Schalter, steht '%s' im "
                         "Eintrag — sichtbar, nicht stumm."
                          % ("|".join(TRACE_PRUEF_ARTEN), TRACE_UNBEKANNT))
    pr.add_argument("--stand-ordner", default=None, action="append",
                    help="GO-Pruefungen: exportierter Job-Unterordner stand; wiederholbar je Fall")
    pr.add_argument("--papier-datei", action="append", default=None,
                    help="Bezeichnete Papier-Fassung, wiederholbar; Treue genau zwei.")
    args = parser.parse_args(argv)
    if args.cmd == "run":
        for name, minimum in (("bau_versuch", 1), ("bau_stufe", 0), ("bau_weiterzug", 1)):
            wert = getattr(args, name, None)
            if wert is not None and wert < minimum:
                parser.error("--%s muss mindestens %d sein" % (name.replace("_", "-"), minimum))

    if args.cmd == "run":
        lastsicht.messe_prozessbaum("cli_adapter")  # GL-18: erste Anweisung des Laufs
        _startname_setzen(args)  # #5420: VOR _mit_trace, die Huelle liest args.model
        # F2a (W-LANGSTACK-SETID-AUTO): fehlt --set-id, aus dem Worktree-Pfad
        # ableiten; explizit gesetzter Wert gewinnt. Sitzt VOR _mit_trace, damit
        # sowohl das Trace-Feld (_trace_felder :533) als auch cmd_run den
        # abgeleiteten Wert sehen. Fail-open.
        set_id_ausdruecklich = getattr(args, "set_id", None)  # vor der Ableitung festhalten
        if getattr(args, "set_id", None) is None:
            args.set_id = _auto_set_id()
        # W-TESTGATE-LASTSICHT-1: Set-Zuordnung der Startzaehlung (Modell-Start).
        # GL-18-Vorrang --set-id > KS_SET_ID > Ticket-Ordner: nur der ausdrueckliche
        # Wert uebersteuert; die Ableitung aus dem Arbeitsordner bleibt der lastsicht-Kette.
        lastsicht.setze_kontext(set_id_ausdruecklich, quelle="cli_adapter --set-id")
        # B1 (W-LANGSTACK-WELLEID-AUTO), seit W-ABBAU-3 E5 aus dem Ticket-Ordner:
        # fehlt --welle-id, gilt `ticket-<nr>` des Arbeitsordners. Explizit
        # gesetzter Wert gewinnt (wie F2a beim set_id). Sitzt VOR _mit_trace,
        # damit das Trace-Feld den Wert sieht. Kein Ticket-Ordner -> kein Feld.
        if getattr(args, "welle_id", None) is None:
            auto = _auto_welle_id()
            if auto:
                args.welle_id = auto
        # W1c-E1 (#1502): laut, nicht abbrechend — der Plan sagt "meldet laut".
        # Exit-Code und Lauf bleiben unveraendert; das Merkmal `rolle` fehlt dann
        # an der Huelle (Abnahme A5 zaehlt genau diese Luecke).
        if _mitschrift_rolle(args) is None:
            sys.stderr.write(
                "[W1c] WARNUNG: Lauf ohne Rolle (--lauf-rolle fehlt, kein --rolle, "
                "kein opencode-Maschinen-Schild) — Merkmal 'rolle' bleibt leer. "
                "Aufrufer nachziehen; Werte: %s\n" % "|".join(TRACE_LAUF_ROLLEN))
        # S1a-1: die Huelle sitzt HIER, nicht an cmd_run — cmd_run bleibt damit
        # unveraendert aufrufbar (Tests/Fixtures, die es direkt rufen, merken
        # nichts). Ohne KS_SPUREN_AN ist das ein reiner Durchreicher.
        # SYS-FIXDIENST-01 E2 (b): Kern-Schalter-Wächter um den ganzen Lauf (alle Startwege ueber `main`).
        return _mit_kern_waechter(lambda args: _mit_trace(cmd_run, args), args)
    parser.print_help()
    # SYS-ADAPTER-ZEITPUNKT-01: VOR dem Senden - kein Lauf wurde je gestartet.
    return EX_RUN_ERROR


if __name__ == "__main__":
    sys.exit(main())
