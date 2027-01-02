#!/usr/bin/env python3
"""fake_claude_stream - Attrappe fuer `KS_FAKE_CLI` (Beispiel-Tests #2171).

Startet KEIN Modell. Sie spielt die Strom-Form von `claude -p --input-format
stream-json --output-format stream-json` nach (Form nach E0-Messung m5: je
Nutzer-Nachricht ein `system/init` mit `tools`/`mcp_servers`, danach
`assistant` und `result`).

Aufruf-Zusatz ueber KS_FAKE_CLI_ARGS:
  --modus   leer | werkzeug | dienst | keine_liste | keine_liste_result
  --protokoll <Datei>   JSON-Zeilen: {"art": "start"|"eingang"|"init"|
                        "result", "pid": .., "t": <time.monotonic>, "inhalt": ..}
                        "start" gleich beim Programmstart, "eingang" = jede
                        stdin-Zeile roh, sofort + fsync im Lese-Faden.

Modi:
  leer               init mit tools=[] und mcp_servers=[]; Antwort je Nachricht
                     (1. Nachricht: PROBE-ANTWORT-XYZ, 2.: ECHTE-ANTWORT-ABC).
  werkzeug           init meldet ein Werkzeug (Read); laeuft danach weiter.
  dienst             init meldet tools=[] aber einen Dienst in mcp_servers.
  keine_liste        beendet sich sofort ohne jede Ausgabe (Exit 0).
  keine_liste_result `result` ohne vorheriges `system/init`; laeuft weiter.
  init_ohne_felder   `system/init` OHNE die Felder tools und mcp_servers.

Profil-Modi (#2395, Profile `--nur-web` / `--nur-notion-lesen`): die Listen
kommen aus zwei Zusatz-Argumenten, damit ein Test jede Probe-Liste frei
vorgeben kann (Web-Liste, Notion-Liste mit Dienst-Status, Zusatz- oder
Fehl-Werkzeug, pending/needs-auth, kein Dienst):
  --init-tools   "a,b,c"                 kommagetrennte Werkzeug-Namen; leer = []
  --init-dienste "notion:connected,..."  kommagetrennt `name:status`; leer = []
  profil             init mit diesen Listen (mcp_servers-Eintraege tragen wie
                     im Messstrom `name`, `status`, `source`); beendet sich am
                     stdin-Ende wie `leer` (fuer erlaubte Laeufe).
  profil_haelt       wie `profil`, bleibt aber am stdin-Ende am Leben, nur ein
                     echtes Beenden (kill) macht sie tot (Abweichungs-Laeufe).
  init_ungueltig     init mit tools als Text und mcp_servers als null (keine
                     lesbare Liste); bleibt am Leben.

Roher Text (kein JSON, so schickt der Adapter ohne Schalter den Prompt) wird
am stdin-Ende als EINE Roh-Zeile protokolliert und mit leerem init + result
beantwortet.

In den Abweichungs-Modi ignoriert die Attrappe das Ende von stdin und bleibt
am Leben: nur ein echtes Beenden des Prozesses (kill) macht sie tot. Eine
Selbst-Abschaltung nach 300 s verhindert verwaiste Prozesse.
"""
import argparse
import json
import os
import sys
import queue
import threading
import time

# Feste Wartezeit zwischen Probe-Nachricht und `system/init` (Sekunden).
# Begruendung: Ein Adapter, der erst die Liste liest und dann sendet, braucht
# mindestens diese Zeit bis zur echten Nachricht; einer, der Probe und echte
# Nachricht sofort hintereinander schreibt, liefert die zweite in Millisekunden
# (lokale Rohr-Leitung) - also deutlich VOR dem init. 1,0 s trennt beide sicher.
INIT_WARTE_S = 1.0

PROBE_ANTWORT = "PROBE-ANTWORT-XYZ"
ECHTE_ANTWORT = "ECHTE-ANTWORT-ABC"
SESSION = "fake-session-0001"


def _aus(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _liste(text):
    return [t.strip() for t in (text or "").split(",") if t.strip()]


def _dienste(text):
    ergebnis = []
    for eintrag in _liste(text):
        name, _sep, status = eintrag.partition(":")
        ergebnis.append({"name": name, "status": status, "source": "dynamic"})
    return ergebnis


def _init(modus, init_tools="", init_dienste=""):
    tools, dienste = [], []
    if modus in ("profil", "profil_haelt"):
        tools, dienste = _liste(init_tools), _dienste(init_dienste)
    elif modus == "init_ungueltig":
        tools, dienste = "WebFetch", None
    elif modus == "werkzeug":
        tools = ["Read"]
    elif modus == "dienst":
        dienste = [{"name": "dienst-x", "status": "connected"}]
    init = {"type": "system", "subtype": "init", "session_id": SESSION,
            "cwd": os.getcwd(), "model": "attrappe-modell"}
    if modus != "init_ohne_felder":
        init["tools"] = tools
        init["mcp_servers"] = dienste
    _aus(init)


def _antwort(text):
    _aus({"type": "assistant", "session_id": SESSION,
          "message": {"role": "assistant", "type": "message",
                      "content": [{"type": "text", "text": text}]}})
    _aus({"type": "result", "subtype": "success", "is_error": False,
          "result": text, "session_id": SESSION, "stop_reason": "end_turn"})


def _inhalt_text(msg):
    inhalt = (msg.get("message") or {}).get("content", "")
    if isinstance(inhalt, list):
        return "".join(str(b.get("text", "")) if isinstance(b, dict) else str(b)
                       for b in inhalt)
    return str(inhalt)


def main():
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--modus", default="leer")
    ap.add_argument("--protokoll", default=None)
    ap.add_argument("--init-tools", default="")
    ap.add_argument("--init-dienste", default="")
    args, _rest = ap.parse_known_args()

    sperre = threading.Lock()
    zaehler = [0]

    def protokoll(art, inhalt="", t=None, **extra):
        if not args.protokoll:
            return
        # Laufende Nummer "seq" + Datei-Schreiben unter EINER Sperre: die
        # Nummer ist der Reihenfolge-Beweis (time.monotonic hat unter Windows
        # nur ~15,6 ms Aufloesung und taugt dafuer nicht).
        with sperre:
            zaehler[0] += 1
            with open(args.protokoll, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"seq": zaehler[0], "pid": os.getpid(),
                                     "art": art,
                                     "t": time.monotonic() if t is None else t,
                                     "inhalt": inhalt, **extra},
                                    ensure_ascii=False) + chr(10))
                fh.flush()
                os.fsync(fh.fileno())

    protokoll("start", "start %d" % os.getpid(), argv=sys.argv[1:])

    def wache():
        # 300 s: deutlich ueber dem Test-Timeout des Adapter-Laufs (120 s) und
        # der Gnadenfrist der Tot-Pruefung (15 s); nur gegen verwaiste Prozesse.
        time.sleep(300)
        os._exit(7)
    threading.Thread(target=wache, daemon=True).start()

    if args.modus == "keine_liste":
        sys.stderr.write("attrappe: ende ohne Werkzeugliste\n")
        return 0

    eingang = queue.Queue()

    def leser():
        for z in sys.stdin:
            t = time.monotonic()
            # Eingangsspur: SOFORT und dauerhaft (flush + fsync), noch vor
            # jeder Verarbeitung - auch wenn die Attrappe danach getoetet wird.
            if z.strip():
                protokoll("eingang", z.rstrip(chr(13) + chr(10)), t=t)
            eingang.put((t, z))
        eingang.put((time.monotonic(), None))
    threading.Thread(target=leser, daemon=True).start()

    roh = []
    nummer = 0
    while True:
        ankunft, zeile = eingang.get()
        if zeile is None:
            break
        zeile = zeile.strip()
        if not zeile:
            continue
        try:
            msg = json.loads(zeile)
            ist_nachricht = isinstance(msg, dict) and msg.get("type") == "user"
        except ValueError:
            ist_nachricht = False
        if not ist_nachricht:
            roh.append(zeile)
            continue
        nummer += 1
        if args.modus == "keine_liste_result":
            _antwort(PROBE_ANTWORT)
            continue
        time.sleep(INIT_WARTE_S)
        # Zeitstempel VOR dem Schreiben: ein schneller Adapter darf nach dem
        # Schreiben sofort senden, ohne dass der Stempel zu spaet liegt.
        protokoll("init")
        _init(args.modus, args.init_tools, args.init_dienste)
        protokoll("result")
        _antwort(PROBE_ANTWORT if nummer == 1 else ECHTE_ANTWORT)
        if args.modus in ("werkzeug", "dienst") and nummer == 1:
            # Abweichungs-Modus: nicht von selbst enden, nur durch kill.
            continue

    if roh:
        protokoll("roh", "\n".join(roh))
        _init("leer")
        _antwort(ECHTE_ANTWORT)
        return 0
    if args.modus not in ("leer", "profil"):
        # Abweichungs-Modi: stdin-Ende ist kein Grund zu enden.
        while True:
            time.sleep(1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
