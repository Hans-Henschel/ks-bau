#!/usr/bin/env python3
"""SYS-PAPIERLAST-01 REST-3 Etappe E1 - gemeinsamer Pruefkern "Helfer-Start-Erinnerung".

PreToolUse-Waechter fuer den Start eingebauter Helfer (Claude Code `Agent`,
Codex CLI `spawn_agent`/`Agent`). Pruefkern reine Stdlib; der Einlass liest die Last. Die Modell-Karte wird
nur im Fall `Auftrag: bau` lazy geladen (gemessen 2026-11-09: import +
`kategorie_quelle()` = 90 ms). Die Abschnitts-Pruefung laedt `brief_preflight`
erst nach gueltiger Weg-Zeile (Importzeit 0,26 s, 2026-12-25).
Plan: Bauplan SYS-HELFER-FREIGABE-01, archiviert (§B.1-B.4).

Aufruf:  <hook-json auf stdin> | python helferstart_erinnerung.py --werkzeug claude|codex|antigravity

Antigravity (E7.12d, Werkzeug `invoke_subagent`): Nutzlast `toolCall: {name, args}` statt
tool_name/tool_input, `parentConversationId` statt `agent_id`, Argumente `Model`/`Prompt`/`Role`
(auch klein geschrieben); `Model: inherit` zaehlt wie ein fehlendes Modell. Ausgabe immer exit 0 mit
{"decision":"allow"} bzw. {"decision":"deny","reason":...} (auch Fail-open: allow + stderr-Zeile).
Grenze: die Karte kennt kein cli `antigravity`, die Bau-Freigabe ist dort wie bei Codex nicht
abfragbar (lauter Durchlass).

Geprueft wird nur FORM, nie Inhalt (kein NLP, keine Aufgaben-Zensur, Plan §2/§8):
  1. Aufruf-Parameter `model` gesetzt (sonst erbt der Helfer unbemerkt das Router-Modell).
  2. Auftragstext traegt die Zeile `Weg: <X>, weil <Grund> · Auftrag: bau|lesen|prüfen ·
     Modell: <M>[, weil <Grund>]`.
  3. `Auftrag` ist einer der drei erlaubten Werte.
  4. M passt zu `model` (Plan §2 Modellname-Zuordnung, §7 Nr. 5 bekannte Unschaerfe).
  5. Modell ausserhalb der Kleinliste -> Modell-Grund Pflicht.
  6. Nur bei `Auftrag: bau`: Bau-Freigabe aus der Karte; ohne Freigabe Zurueckweisung
     mit Modell, Karten-Freigaben und Liste der Freigegebenen (B.4). Unlesbare Karte
     -> lauter Durchlass: Bau-Freigabe ungeprueft, Karte reparieren (W13-B3).
  7. Fehlende Pflicht-Abschnitte im Auftrag oder einer genannten Markdown-Datei:
     nur Hinweis. Eigener Pruefausfall: lauter Durchlass fuer jede Auftragsart.
     Unter-Agenten und Kill-Switch bleiben unveraendert.

Ausgabe:
  Claude  : exit 0, stdout {"hookSpecificOutput": {hookEventName, permissionDecision:"deny",
            permissionDecisionReason}} - KEIN top-level "decision" (Plan §2).
  Codex   : exit 0, stdout {"decision":"block","reason":...} (gemessen, Codex 0.144.1;
            gleiche Form wie scripts/hooks/codex_gate_adapter.py `_emit_block`, Kopf-Docstring).
  Pass    : exit 0, ohne Hinweis stdout leer; ohne Warte-/Fehlerdiagnose stderr leer.
  Hinweis : Claude ein JSON mit additionalContext (bau auch systemMessage), nie
            permissionDecision; Codex/Antigravity eine stderr-Zeile, AGY weiterhin allow.
  Eigener Ausfall: exit 0, ein ASCII-JSON mit systemMessage und gleichlautendem
            additionalContext (Claude/Codex), zusaetzlich stderr; nie permissionDecision.
            Hinweise werden gesammelt; bei Abweisung steht nur das Urteil auf stdout.
            Karte/Einlass/Abschnitts-Pruefung: Ausnahmetyp und -text einzeilig;
            Eingabe/unerwartete innere Ausnahme: nur Typ, Text allein auf stderr.
            Bekanntes Nein zur Bau-Freigabe bleibt trotz unlesbarem
            Erlaeuterungstext bestehen (Platzhalter: nicht lesbar).
  Fremdes Werkzeug / Kill-Switch / Textfeld unbekannt: stdout leer, Diagnose auf stderr.
  Unter-Agent (`agent_id` gesetzt): stiller Durchlass (Plan §7 Nr. 1).

Einlass (SYS-PCLAST-01 GL-2e, #2860): ein bestandener oder lauter durchgelassener
Helfer-Start wird an die Koordination gemeldet (`scripts/startkoordination.py`, Stelle `helfer`,
Rang 2: Hans 2026-11-24). Ab 80 % Last nach Einlass wartet er wie alle Stellen;
ohne Last keine Einschwingpause. Ausnahme oder Ticket.grund == 'fehler' laesst laut
 durch (JSON plus Diagnose-Zeile); Nebenfehler bei Einlass bleiben stderr-only.
Die Routine-Zeile des Kerns ("Einlass (...): Stelle helfer ...") bleibt stumm;
Wartehinweise erscheinen nach dem Einlass gesammelt als eine Diagnose-Zeile.
Settings seit Hans' Go 2026-11-24: 600 s Hook-Grenze + statusMessage (0921a1eab).
Nach Ablauf startet der Helfer weiterhin ungezaehlt (einzige Systemgrenze).
Wirkung vermutlich erst in neu gestarteten Sitzungen; Nachladen im Betrieb ungeprueft.

Selbsttest: tests/test_helferstart_erinnerung.py.
"""
import contextlib
import io
import json
import os
import re
import sys

PREFIX = "[helferstart_erinnerung]"

# Quelle: Plan §7 Nr. 3 / §8 (analog KS_SELBSTLAUF_STILL=1 in selbstlauf_melder.py).
KILL_SWITCH_ENV = "KS_HELFER_ERINNERUNG_AUS"

# Quelle: Plan §2 "Toleranz im Regex" (+ benannte Gruppe fuer den Weg-Grund; Weg-Grund ist
# immer Pflicht). Gross-/Kleinschreibung egal; Trenner Mittelpunkt oder senkrechter Strich.
# B.3: Pflichtfeld `Auftrag: bau|lesen|prüfen` zwischen Weg-Grund und `Modell:`.
BEGRUENDUNG_MUSTER = re.compile(
    r"(?i)Weg:\s*(?P<weg>.+?),\s*weil\s*(?P<weg_grund>.+?)\s*[·|]\s*"
    r"Auftrag:\s*(?P<auftrag>[A-Za-zÄÖÜäöüß]+)\s*[·|]\s*"
    r"Modell:\s*(?P<modell>[a-zA-Z0-9._/-]+)(?:,\s*weil\s*(?P<grund>.+))?"
)

# B.3: Altbriefe ohne Auftrag (alte Form `Weg: ..., weil ... · Modell: ...`) bekommen
# einen eigenen, benannten Text mit der neuen Musterzeile - keine Bruecke.
ALT_OHNE_AUFTRAG = re.compile(
    r"(?i)Weg:\s*.+?,\s*weil\s*.+?[·|]\s*Modell:"
)

# B.3: erlaubte Auftrags-Werte (ASCII-Schreibweise `pruefen` mitgezaehlt).
AUFTRAEGE = frozenset({"bau", "lesen", "prüfen", "pruefen"})

# Quelle: Plan §2 Kleinliste (Hans-genannte Modelle; regeln/feedback_papier_hintergrund_
# kleine_modelle_2026-10-10_set-r-6.md:14, AGENTS.md, Abschnitt Arbeitsmodus): Haiku, Luna, DeepSeek Flash,
# GLM Flash (5.3), Qwen Flash. Nacktes `flash`/`gemini` zaehlt NICHT (mehrdeutig, §7 Nr. 5).
_FLASH_FAMILIEN = ("deepseek", "glm", "qwen")

# Quelle: Plan §2 / §7 Nr. 5 Kurznamen-Liste fuer den Passungs-Abgleich (Fallback).
KURZNAMEN = ("haiku", "sonnet", "opus", "fable", "flash", "luna", "sol",
             "gemini", "deepseek", "glm", "qwen")

# Quelle: Plan §2 Eingabe-Normalisierung. Claude: prompt|description; Codex: Feld aus
# Messung 0.1 noch unbelegt -> Kandidaten prompt, message, description (Auftrag E1).
TEXTFELDER = {"claude": ("prompt", "description"),
              "codex": ("prompt", "message", "description"),
              # Antigravity 1.5.20 (E7.12d): PascalCase, Kleinschreibung als zweite Form.
              "antigravity": ("Prompt", "prompt", "Role", "role")}
# Quelle: Plan §2: Claude erwartet "Agent"; Codex "spawn_agent" oder "Agent".
ERLAUBTE_TOOLS = {"claude": ("Agent",), "codex": ("spawn_agent", "Agent"),
                  "antigravity": ("invoke_subagent",)}

# Einlass/Warten: die eine Routine-Zeile des Kerns bei einem normalen Helfer-Einlass
# (startkoordination.anfragen: "Einlass (<grund>[, keine Schwelle gesetzt]): Stelle helfer, Set <s>,
# gewartet <x> s."). Jede andere Zeile des Kerns (FEHLER, Export aus, Zaehlung nicht moeglich ...)
# ist keine Routine und geht in die Diagnose-Zeile.
EINLASS_ROUTINE = re.compile(
    r"^\[startkoordination\] Einlass \([a-z_]+(?:, keine Schwelle gesetzt)?\): "
    r"Stelle helfer, Set \S+, gewartet [0-9.]+ s\.$")

TEXT_MODELL_FEHLT = (
    "[KS-HELFERSTART-DISZIPLIN] Helfer-Start zurückgewiesen: Parameter 'model' fehlt beim "
    "Helfer-Aufruf (sonst erbt der Helfer unbemerkt das große Router-Modell; Kern, Abschnitt Arbeitsmodus). "
    "Bitte Modell setzen oder die Aufgabe über scripts/cli_adapter.py laufen lassen.")
TEXT_ZEILE_FEHLT = ("[KS-HELFERSTART-DISZIPLIN] Helfer-Start zurückgewiesen: "
                    "Begründungszeile fehlt im Auftrag.")
TEXT_AUFTRAG_FEHLT = (
    "[KS-HELFERSTART-DISZIPLIN] Helfer-Start zurückgewiesen: Feld 'Auftrag' fehlt in "
    "der Begründungszeile. Bitte die Zeile in dieser Form ergänzen: "
    "'Weg: nativ, weil <Grund> · Auftrag: bau|lesen|prüfen · Modell: <Modell>, weil <Grund>'.")
TEXT_AUFTRAG_UNBEKANNT = (
    "[KS-HELFERSTART-DISZIPLIN] Helfer-Start zurückgewiesen: Auftrag '{auftrag}' ist "
    "unbekannt (erlaubt: bau, lesen, prüfen). Bitte die Zeile in dieser Form ergänzen: "
    "'Weg: nativ, weil <Grund> · Auftrag: bau|lesen|prüfen · Modell: <Modell>, weil <Grund>'.")
TEXT_MISMATCH = (
    "[KS-HELFERSTART-DISZIPLIN] Helfer-Start zurückgewiesen: Modell in Begründungszeile "
    "('{prompt_modell}') stimmt nicht mit gesetztem Aufruf-Parameter 'model' "
    "('{call_model}') überein.")
TEXT_GRUND_FEHLT = (
    "[KS-HELFERSTART-DISZIPLIN] Helfer-Start zurückgewiesen: Modell '{call_model}' (nicht in "
    "der Kleinliste Haiku/Luna/DeepSeek-Flash/GLM-Flash/Qwen-Flash) erfordert eine Begründung "
    "in der Modell-Zeile ('Modell: {call_model}, weil <Grund>').")
# B.4: Modell + Karten-Schluessel + Freigabe-Tokens des Modells (leer = "keine") +
# Liste bau_freigegebene() als cli/modell, zur Laufzeit gelesen.
TEXT_FREIGABE = (
    "[KS-HELFERSTART-DISZIPLIN] Helfer-Start zurückgewiesen: Modell '{call_model}' hat "
    "keine Bau-Freigabe. Karten-Schlüssel: {cli}/{schluessel}. Karten-Freigaben des "
    "Modells: {tokens}. Freigegebene Bauer (cli/modell): {liste}. "
    "(Nur claude/* ist über den Agent-Aufruf erreichbar; die übrigen Bauer laufen über "
    "scripts/build.py/cli_adapter.py. Alias-Stand: {stand}.)")
# W13-B3: Lese-Ausfall ist kein Befund fehlender Bau-Freigabe.
TEXT_KARTE_UNLESBAR = (
    "helferstart_erinnerung ausgefallen: Bau-Freigabe ungeprueft ({ursache}); "
    "der Helfer startet. Karte reparieren und erneut pruefen.")
# Plan §2 "Hans' Erinnerungsblock" (Hans-Entscheid 2026-10-15), Musterzeile nach B.3.
ERINNERUNG_BLOCK = (
    "Bitte Auftrag um folgende Zeile ergänzen / korrigieren:\n"
    "'Weg: nativ, weil <Grund> · Auftrag: bau|lesen|prüfen · Modell: <Modell>, weil <Grund>'\n"
    "(Der Weg-Grund ist immer Pflicht; `Auftrag` nennt bau, lesen oder prüfen; nur der "
    "Modell-Grund entfällt bei Kleinliste-Modellen: Haiku, Luna, DeepSeek/GLM/Qwen Flash.)\n\n"
    "Erinnerung nach Hans-Entscheid (2026-10-15):\n"
    "1 – nativ nach Regeln begründet · 2 – Modellwahl angemessen\n"
    "- Weg: Bevorzugter Weg ist scripts/cli_adapter.py, für Datei-Bau scripts/build.py; der "
    "eingebaute Helfer des Werkzeugs ist ebenso erlaubt, sein Modell wird dabei immer "
    "ausdrücklich gesetzt (Kern, Abschnitt Arbeitsmodus, feedback_papier Z.23).\n"
    "- Modell: Einfache Aufgaben fahren mit kleinen, schnellen Modellen aus der Modell-Liste "
    "der Auswahl-Engine (Luna, Haiku, DeepSeek Flash, GLM Flash, Qwen Flash). Ein großes "
    "Modell für eine einfache Aufgabe braucht einen triftigen, benannten Grund und ist die "
    "seltene Ausnahme. Für Pläne, Konzepte, Regeltexte, Papier mit neuem Inhalt, Prüfung und "
    "Bau gilt unverändert die Auswahl-Engine mit ihren Freigaben (Kern, Abschnitt Arbeitsmodus, feedback_papier "
    "Z.14/16/23).")


def diagnose(text):
    """Eine Diagnose-Zeile auf stderr (nichts still)."""
    zeile = "%s %s\n" % (PREFIX, text)
    try:
        sys.stderr.write(zeile)
    except UnicodeEncodeError:
        try:
            sys.stderr.write(zeile.encode("ascii", errors="backslashreplace").decode("ascii"))
        except Exception:
            pass
    except Exception:
        pass


def ausnahme_ursache(exc):
    """Eigene Baustein-Fehler einzeilig; auch defektes __str__ verhindert nichts."""
    ursache = type(exc).__name__
    try:
        ursache += ": " + str(exc)
    except (Exception, SystemExit):
        pass  # Fehlerdarstellung an der Hook-Systemgrenze ist selbst unzuverlaessig.
    return " ".join(ursache.splitlines())


def ausfall_hinweis(meldungen, text):
    """Eigener Ausfall an der Hook-Grenze; keine Auftrags-Nutzlast."""
    diagnose(text)
    meldungen.append({"systemMessage": text, "hookSpecificOutput": {
        "hookEventName": "PreToolUse", "additionalContext": text}})


def _brief_pfad_kandidaten(text):
    """Lineare Abschnittssuche; Zitate/Fett erlauben Dateinamen mit Leerzeichen."""
    def randzeichen_entfernen(kandidat):
        kandidat = kandidat.strip().lstrip(",;!?:").rstrip(",;.!?:")
        return re.sub(r":\d+$", "", kandidat).rstrip(",;.!?:")

    trenner = ""
    for abschnitt in re.split(r'''([\r\n`"'„“”‚‘’»«<>\[\](){}*])''', text):
        if len(abschnitt) == 1 and abschnitt in '\r\n`"\'„“”‚‘’»«<>[](){}*':
            trenner = abschnitt
            continue
        if ".md" not in abschnitt.lower():
            continue
        # Ohne Zitat/Fett sind Leerzeichen weiterhin Wortgrenzen, auch in Klammern.
        ganz = randzeichen_entfernen(abschnitt)
        if trenner in '`"\'„“”‚‘’»«*' and trenner and ganz.lower().endswith(".md"):
            yield ganz
        for stueck in re.split(r"[\s,;]+", abschnitt):
            kandidat = randzeichen_entfernen(stueck)
            if kandidat.lower().endswith(".md"):
                yield kandidat


def abschnitts_hinweis(werkzeug, payload):
    """Nur nach bestandenem Einlass-Urteil: fehlende Form melden, nie sperren."""
    payload = normalisiere(werkzeug, payload)
    ti = payload.get("tool_input") or {}
    text = next((ti[f] for f in TEXTFELDER[werkzeug]
                 if isinstance(ti.get(f), str) and ti[f].strip()), "")
    m = BEGRUENDUNG_MUSTER.search(text)
    if not m or m.group("auftrag").lower() not in AUFTRAEGE:
        return  # etwa Codex-Durchlass mit unbekanntem Textfeld; kein Import
    bau = m.group("auftrag").lower() == "bau"
    try:
        scripts_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import brief_preflight
        fehlend = brief_preflight.fehlende_pflicht_sektionen(text)
        if not fehlend:
            return
        # Kein Zusammenkleben halber Briefe: eine Quelle muss alle Abschnitte tragen.
        basis = payload.get("cwd")
        if basis is not None and not isinstance(basis, str):
            raise ValueError("cwd ist kein Text")
        if not basis:
            pfade = payload.get("workspacePaths")
            if pfade is not None and not isinstance(pfade, list):
                raise ValueError("workspacePaths ist keine Liste")
            basis = pfade[0] if pfade else None
            if basis is not None and not isinstance(basis, str):
                raise ValueError("workspacePaths[0] ist kein Text")
        basis = basis or os.getcwd()
        gelesen = set()
        for pfad in _brief_pfad_kandidaten(text):
            if not os.path.isabs(pfad):
                pfad = os.path.join(basis, pfad)
            schluessel = os.path.normcase(os.path.abspath(pfad))
            if schluessel in gelesen:
                continue
            gelesen.add(schluessel)
            try:
                with open(pfad, encoding="utf-8") as f:
                    datei_text = f.read()
            except (OSError, UnicodeError):
                continue
            if not brief_preflight.fehlende_pflicht_sektionen(datei_text):
                return
        meldung = ("Pflicht-Abschnitte fehlen: %s. Der Helfer startet trotzdem."
                   % ", ".join(fehlend))
        if bau:
            meldung += (" Bitte python scripts/brief_preflight.py brief-skelett und "
                        "python scripts/brief_preflight.py self-check verwenden.")
    except (Exception, SystemExit) as exc:
        meldungen = []
        ausfall_hinweis(meldungen, "helferstart_erinnerung ausgefallen: Abschnitts-Pruefung "
                        "ungeprueft (%s); der Helfer startet trotzdem. Waechter reparieren "
                        "und erneut pruefen." % ausnahme_ursache(exc))
        return meldungen[0]
    meldung = " ".join(meldung.splitlines())
    if werkzeug == "claude":
        obj = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                      "additionalContext": meldung}}
        if bau:
            obj["systemMessage"] = meldung
        return obj
    else:
        # ASCII-Diagnose auch fuer Dateinamen ausserhalb Windows cp1252.
        diagnose(meldung.encode("ascii", errors="backslashreplace").decode("ascii"))
        # Gesund bleibt Codex stderr-only; bei weiterem Ausfall Teil des einen JSON.
        return {"nur_stderr": True, "hookSpecificOutput": {
            "hookEventName": "PreToolUse", "additionalContext": meldung}}


def ist_kleinliste(name):
    n = (name or "").lower()
    if "haiku" in n or "luna" in n:
        return True
    return "flash" in n and any(f in n for f in _FLASH_FAMILIEN)


def modelle_passen(a, b):
    """Gleiches Modell gemeint? Bevorzugt voller Name, Fallback Kurzname (Plan §2/§7 Nr. 5)."""
    a, b = (a or "").strip().lower(), (b or "").strip().lower()
    if not a or not b:
        return False
    if a == b or a.endswith("/" + b) or b.endswith("/" + a):
        return True
    return any(k in a and k in b for k in KURZNAMEN)


def bau_freigabe_deny(werkzeug, call_model):
    """B.1/B.4: (art, text) fuer den Zweig `Auftrag: bau`.

    `art`: None (Pass), deny (Fund), diag (nicht abfragbar), ausfall (Lese-Fehler).
    Die Karte wird erst hier geladen; unlesbar -> ausfall (lauter Durchlass).
    """
    # Der Hook liegt unter scripts/hooks/; `modellkarte` liegt eine Ebene
    # darueber. Nur hier (Auftrag: bau) wird der Pfad gesetzt und importiert.
    scripts_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        import modellkarte
        quelle = modellkarte.kategorie_quelle()
    except Exception as exc:  # Systemgrenze Modellkarte: Fehler ist kein Sperrbefund
        return "ausfall", TEXT_KARTE_UNLESBAR.format(ursache=ausnahme_ursache(exc))
    # Entscheidung 3: eine CLI, die die Karte nicht kennt (codex), wird laut
    # durchgelassen statt fail-closed - der Weg ist nicht abfragbar.
    if not any(cli == werkzeug for cli, _model in quelle):
        return "diag", ("Karte kennt %s nicht - Bau-Freigabe nicht abfragbar, "
                        "Durchlass (nicht fail-closed, sonst waere jeder %s-Bau-Helfer "
                        "gesperrt)" % (werkzeug, werkzeug))
    # Auch spaete Karten-Lesefehler sind Ausfaelle, keine fehlende Freigabe.
    try:
        schluessel = modellkarte.agent_alias(call_model)
        freigegeben = modellkarte.bau_freigegeben(werkzeug, schluessel)
    except Exception as exc:  # Systemgrenze Modellkarte: Urteil noch nicht bekannt
        return "ausfall", TEXT_KARTE_UNLESBAR.format(ursache=ausnahme_ursache(exc))
    if freigegeben:
        return None, None
    # Das Nein steht fest. Nur die Erlaeuterung der Abweisung ist noch lesbar zu machen.
    try:
        urteil = quelle.get((werkzeug, schluessel)) or {}
        tokens = ", ".join(sorted(urteil.get("freigabe", ()))) or "keine"
    except Exception as exc:
        diagnose("Karten-Freigaben nicht lesbar: %s" % ausnahme_ursache(exc))
        tokens = "nicht lesbar"
    try:
        liste = ", ".join("%s/%s" % (c, m)
                          for c, m in modellkarte.bau_freigegebene()) or "keine"
    except Exception as exc:
        diagnose("Freigegebene Bauer nicht lesbar: %s" % ausnahme_ursache(exc))
        liste = "nicht lesbar"
    try:
        stand = modellkarte.AGENT_ALIAS_STAND
    except Exception as exc:
        diagnose("Alias-Stand nicht lesbar: %s" % ausnahme_ursache(exc))
        stand = "nicht lesbar"
    return "deny", TEXT_FREIGABE.format(
        call_model=call_model, cli=werkzeug, schluessel=schluessel,
        tokens=tokens, liste=liste, stand=stand)


def normalisiere(werkzeug, payload):
    """Antigravity-Nutzlast auf die gemeinsame Form (tool_name/tool_input/agent_id); sonst unveraendert."""
    if werkzeug != "antigravity":
        return payload
    neu = dict(payload)
    aufruf = payload.get("toolCall")
    if isinstance(aufruf, dict):
        neu["tool_name"] = aufruf.get("name")
        neu["tool_input"] = aufruf.get("args")
    if payload.get("parentConversationId"):
        neu["agent_id"] = payload["parentConversationId"]
    return neu


def ist_helferstart(werkzeug, payload):
    """Echter Helfer-Start des Routers: richtiges Werkzeug und kein Unter-Agent."""
    payload = normalisiere(werkzeug, payload)
    return (payload.get("tool_name") in ERLAUBTE_TOOLS[werkzeug]
            and payload.get("agent_id") in (None, ""))


def einlass_helfer(payload):
    """Einlass fuer den Helfer-Start auf Rang 2; wartet bei Last, keine eigene Frist.

    Der Platz wird sofort wieder freigegeben (der Hook endet gleich, der Helfer ist kein
    Prozess dieses Hooks). Set-Kennung aus `payload["cwd"]` (Kern: `set_ordner`).
    Fehler: nutzlastfreier Ausfalltext fuer die gesammelte Ausgabe; Warten nur stderr.
    """
    cwd = payload.get("cwd")
    cwd = cwd if isinstance(cwd, str) and cwd.strip() else None
    puffer = io.StringIO()
    fehler = None
    einlass_fehler = False
    try:
        scripts_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        with contextlib.redirect_stderr(puffer):
            import startkoordination
            with startkoordination.einlass("helfer", None, set_ordner=cwd) as ticket:
                einlass_fehler = ticket.grund == "fehler"
                # Platz sofort wieder frei, Vorgriff bleibt bestehen.
    except Exception as exc:  # noqa: BLE001 - Systemgrenze, der Helfer startet trotzdem (Z3)
        fehler = ausnahme_ursache(exc)
    laut = [z.strip() for z in puffer.getvalue().splitlines()
            if z.strip() and not EINLASS_ROUTINE.match(z.strip())]
    if laut:
        diagnose("Einlass/Warten: %s - Einlass-Pruefung beendet" % " | ".join(laut))
    if fehler or einlass_fehler:
        ursache = fehler if fehler else "Ticket.grund=fehler"
        return ("helferstart_erinnerung ausgefallen: Einlass/Warten ungeprueft (%s) - "
                "Einlass-Pruefung beendet; der Helfer startet. Waechter reparieren "
                "und erneut pruefen." % ursache)


def pruefe(werkzeug, payload):
    """Rueckgabe: (None, None) = Pass, ("deny", text) = Abweisung, ("diag", text) = Fail-open."""
    payload = normalisiere(werkzeug, payload)
    tool_name = payload.get("tool_name")
    if tool_name not in ERLAUBTE_TOOLS[werkzeug]:
        return "diag", "fremdes Werkzeug tool_name=%r fuer --werkzeug %s - Durchlass" % (
            tool_name, werkzeug)
    if payload.get("agent_id") not in (None, ""):
        return None, None  # Unter-Agent: stiller Durchlass (Plan §7 Nr. 1)
    ti = payload.get("tool_input")
    if not isinstance(ti, dict):
        ti = {}
    if werkzeug == "antigravity":
        call_model = ti.get("Model") or ti.get("model")
    else:
        call_model = ti.get("model")
    call_model = call_model.strip() if isinstance(call_model, str) else ""
    if werkzeug == "antigravity" and call_model.lower() == "inherit":
        return "deny", TEXT_MODELL_FEHLT  # "inherit" erbt das Router-Modell wie ein fehlender Parameter
    if not call_model:
        return "deny", TEXT_MODELL_FEHLT
    text = ""
    for feld in TEXTFELDER[werkzeug]:
        wert = ti.get(feld)
        if isinstance(wert, str) and wert.strip():
            text = wert
            break
    if not text and werkzeug == "codex":
        return "diag", ("Codex: Auftragstext-Feld nicht ermittelbar (geprueft: %s; Keys: %s) - "
                        "Durchlass" % (", ".join(TEXTFELDER["codex"]), sorted(ti.keys())))
    m = BEGRUENDUNG_MUSTER.search(text)
    if not m or not m.group("weg_grund").strip():
        # B.3: Altzeile ohne Auftrag bekommt den eigenen Text, nicht "Zeile fehlt".
        if ALT_OHNE_AUFTRAG.search(text):
            return "deny", TEXT_AUFTRAG_FEHLT
        return "deny", TEXT_ZEILE_FEHLT
    auftrag = m.group("auftrag").strip().lower()
    if auftrag not in AUFTRAEGE:
        return "deny", TEXT_AUFTRAG_UNBEKANNT.format(auftrag=m.group("auftrag"))
    prompt_modell = m.group("modell")
    if not modelle_passen(prompt_modell, call_model):
        return "deny", TEXT_MISMATCH.format(prompt_modell=prompt_modell, call_model=call_model)
    grund = (m.group("grund") or "").strip()
    if not (ist_kleinliste(call_model) or ist_kleinliste(prompt_modell)) and not grund:
        return "deny", TEXT_GRUND_FEHLT.format(call_model=call_model)
    if auftrag == "bau":
        return bau_freigabe_deny(werkzeug, call_model)
    return None, None


def ausgabe_deny(werkzeug, text):
    voll = text + "\n\n" + ERINNERUNG_BLOCK
    if werkzeug == "claude":
        obj = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                      "permissionDecision": "deny",
                                      "permissionDecisionReason": voll}}
    elif werkzeug == "antigravity":
        obj = {"decision": "deny", "reason": voll}
    else:
        obj = {"decision": "block", "reason": voll}
    return json.dumps(obj, ensure_ascii=True)


def werkzeug_aus_argv(argv):
    for i, a in enumerate(argv):
        if a == "--werkzeug":
            return argv[i + 1] if i + 1 < len(argv) else None
        if a.startswith("--werkzeug="):
            return a.split("=", 1)[1]
    return None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    meldungen = []
    abgewiesen = False
    try:
        abgewiesen = _lauf(argv, meldungen)
    except Exception as exc:  # Hook-Systemgrenze, auch ein Defekt in _lauf selbst
        diagnose("Interne Ursache: %s" % ausnahme_ursache(exc))
        ausfall_hinweis(meldungen, "helferstart_erinnerung ausgefallen: Pruefung "
                        "ungeprueft (%s); der Helfer startet. Waechter reparieren "
                        "und erneut pruefen." % type(exc).__name__)
    if not abgewiesen:
        if werkzeug_aus_argv(argv) == "antigravity":
            # AGY verlangt auf jedem Durchlass allein dieses Urteil.
            obj = {"decision": "allow"}
        elif meldungen and not all(m.get("nur_stderr", False) for m in meldungen):
            text = "\n".join(m["hookSpecificOutput"]["additionalContext"] for m in meldungen)
            obj = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                          "additionalContext": text}}
            if any("systemMessage" in m for m in meldungen):
                obj["systemMessage"] = text
        else:
            return 0
        sys.stdout.write(json.dumps(obj, ensure_ascii=True) + "\n")
        sys.stdout.flush()
    return 0


def _lauf(argv, meldungen):
    """Pruefung samt Einlass; True nur, wenn eine Abweisung ausgegeben wurde."""
    try:
        if os.environ.get(KILL_SWITCH_ENV) == "1":
            diagnose("Kill-Switch %s=1 gesetzt - Durchlass" % KILL_SWITCH_ENV)
            return False
        werkzeug = werkzeug_aus_argv(argv)
        try:
            roh = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        except Exception as e:
            diagnose("Eingabe-Ursache: %s" % ausnahme_ursache(e))
            ausfall_hinweis(meldungen, "helferstart_erinnerung ausgefallen: stdin nicht lesbar "
                            "(%s), Pruefung ungeprueft; der Helfer startet. Waechter reparieren."
                            % type(e).__name__)
            return False
        if not roh.strip():
            ausfall_hinweis(meldungen, "helferstart_erinnerung ausgefallen: stdin leer, "
                            "Pruefung ungeprueft; der Helfer startet. Waechter reparieren.")
            return False
        try:
            payload = json.loads(roh)
        except ValueError as e:
            diagnose("Eingabe-Ursache: %s" % ausnahme_ursache(e))
            ausfall_hinweis(meldungen, "helferstart_erinnerung ausgefallen: Hook-JSON ungueltig "
                            "(%s), Pruefung ungeprueft; der Helfer startet. Waechter reparieren."
                            % type(e).__name__)
            return False
        if not isinstance(payload, dict):
            ausfall_hinweis(meldungen, "helferstart_erinnerung ausgefallen: Hook-JSON ist kein "
                            "Objekt, Pruefung ungeprueft; der Helfer startet. Waechter reparieren.")
            return False
        if werkzeug not in ERLAUBTE_TOOLS:
            ausfall_hinweis(meldungen, "helferstart_erinnerung ausgefallen: unbekanntes --werkzeug "
                            "oder Argument fehlt, Pruefung ungeprueft; der Helfer startet. "
                            "Waechter reparieren (erlaubt: claude|codex|antigravity).")
            return False
        art, text = pruefe(werkzeug, payload)
        if art in (None, "diag", "ausfall"):
            if art == "diag":
                diagnose(text)
            elif art == "ausfall":
                ausfall_hinweis(meldungen, text)
            if ist_helferstart(werkzeug, payload):
                hinweis = abschnitts_hinweis(werkzeug, payload)
                if hinweis is not None:
                    meldungen.append(hinweis)
                # Einlass Rang 2, wartet ab 80 % (GL-2e); nie nach einem deny.
                fehler = einlass_helfer(payload)
                if fehler:
                    ausfall_hinweis(meldungen, fehler)
            return False
        diagnose("Abweisung (%s): %s" % (werkzeug, text.split("zurückgewiesen: ", 1)[-1]))
        sys.stdout.write(ausgabe_deny(werkzeug, text) + "\n")
        sys.stdout.flush()
        return True
    except Exception as e:  # Systemgrenze: ein Hook-Defekt blockiert nie die Arbeit (§7 Nr. 4a)
        diagnose("Interne Ursache: %s" % ausnahme_ursache(e))
        ausfall_hinweis(meldungen, "helferstart_erinnerung ausgefallen: interner Fehler "
                        "(%s), Pruefung ungeprueft; der Helfer startet. Waechter reparieren."
                        % type(e).__name__)
        return False


if __name__ == "__main__":
    sys.exit(main())
