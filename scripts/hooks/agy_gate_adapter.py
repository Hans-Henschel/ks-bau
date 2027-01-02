#!/usr/bin/env python3
"""SYS-OPENHANDS-01 E7.12d - Antigravity PreToolUse-Gate-Adapter (duenne Uebersetzungsschicht).

Ruft AUSSCHLIESSLICH die bestehenden Pruef-Kerne unter checks/ auf (kein eigenes Ziel-Muster hier):
  - run_command  -> checks.mainfolder.pruefe_shell + checks.git_stash.evaluate
    + checks.git_verwerfen.verwerfen_grund (lazy bei git+Verb; Ausfall laeuft laut durch)
  - EDIT_WERKZEUGE (write_file, edit_file, write_to_file, replace_file_content,
    multi_replace_file_content, sed_file, notebook_edit) -> checks.mainfolder.pruefe_edit
  - LESE_WERKZEUGE (read_file, view_file) -> checks.secret._is_secret (wie pi_gate_adapter.py)

Zwei Datei-Werkzeugsaetze: agy 1.5.20 nennt je nach Modell read_file/write_file/edit_file
(gemini-4-neon) oder view_file/write_to_file/... (gemini-3.8-flash, Live-Probe `init.tools`,
_runtime/2984_live_probe.jsonl:1).

Vertrag (Antigravity 1.5.20, customizations/docs/hooks.md + Vor-Messung M29, 2026-11-30):
  stdin  {"toolCall": {"id", "name", "args"}, "stepIdx", "cwd", "workspacePaths", ...}
  stdout {"decision": "allow"} bzw. {"decision": "deny", "reason": "..."} - IMMER Exit 0, ASCII.
Argument-Namen: PascalCase (`CommandLine`, `Path`, `TargetFile`, `AbsolutePath`), kleiner
Anfangsbuchstabe als zweite Form (Systemgrenze fremdes Werkzeug). Dazu `NotebookPath`,
`notebook_path`, `FilePath`, `file_path`: das Argument-Schema von notebook_edit ist nicht
gemessen (`init.tools` nennt nur den Namen); ein anderes Feld endet im fail-closed deny.
Traegt ein Aufruf mehrere Pfad-Felder, wird JEDES geprueft (ein harmloses Feld verdeckt kein
gesperrtes).

Der Prozess-cwd ist der Ordner von hooks.json (`.agents/`): Importe haengen an __file__, der
Basis-Pfad kommt aus der Nutzlast (`cwd`, sonst erstes `workspacePaths`-Element, sonst getcwd).

Fehler-Politik:
  * Datei-Kanal (EDIT_WERKZEUGE) und Lese-Kanal (LESE_WERKZEUGE): fail-closed - fehlender Pfad,
    Import- oder Prueffehler -> deny.
  * Shell-Kanal (run_command): fail-open je Pruefung mit stderr-Zeile (wie Claude- und
    Codex-Shell-Kanal: er feuert vor JEDEM Shell-Aufruf).
  * Unlesbare Nutzlast oder fehlender toolCall -> deny (der Aufruf ist nicht pruefbar; der
    Matcher schickt nur die Pruef-Werkzeuge hierher).
  * Unbekanntes Werkzeug -> allow.

Pruefer-Modus (Ticket #3126 E1c): ist die Umgebung `KS_AGY_PRUEFER` gesetzt (nicht leer),
gilt fuer run_command statt der Bestandspruefung eine Positivliste fester Formen
(`_pruefe_pruefer_befehl`): git log|show|diff|status|grep|blame mit Schalter-Positivliste,
rg/findstr mit Muster und mindestens einer Datei (kein Ordner, kein Ordner-Lauf), dir, type.
Jedes Wort nur aus `[A-Za-z0-9_./\\-]` (kein Komma/Plus, #3126 R3; damit sind Shell-Sonderzeichen, Anfuehrungszeichen,
Platzhalter `* ? [ ]`, `=`-Schalter wie `--output=`, 8.3-Kurznamen mit `~` und Doppelpunkte
fuer Laufwerk/Datenstrom ausgeschlossen); Pfad-Worte relativ, ohne `..`, kein Geheimnis
(`checks.secret._is_secret`, Endungen .env/.key/.pem) - geprueft nach Abschneiden
abschliessender Punkte/Leerzeichen und, wenn vorhanden, am aufgeloesten langen Namen, der im
Arbeitsordner bleiben muss. git diff/show/blame und Patch-/Stat-Ausgabe nur mit
`--no-ext-diff --no-textconv` (sonst kann git ein konfiguriertes Fremdprogramm starten).
Jeder Fehler und ein fehlendes/leeres CommandLine -> deny. Ohne den
Schalter bleibt das Verhalten unveraendert. Grund (E1a, agy 1.5.23): der Pruefer-Lauf traegt
`command(*)`, der Schutz liegt allein hier.

Treue-Modus (Ticket #6477 E1): ist `KS_AGY_TREUE_PAPIERE` in der Umgebung vorhanden (auch
leer), gilt zuerst und allein er: nur `read_file`/`view_file` auf genau die dort als
JSON-Liste absoluter Pfade genannten Dateien. Jedes andere und jedes unbekannte Werkzeug,
jeder fehlende Pfad, eine leere oder kaputte Liste und jeder Fehler -> deny.

Zeitgrenze: 45 s in .agents/hooks.json (Quelle: laengster gemessener Rechner-Haenger 28,0 s
unter 311.667 Haken-Aufrufen, 28.12. bis 02.01., #6530, dazu Reserve; Konsequenz: in einem
Haenger Wartezeit statt Ausfall; bei Ueberschreitung laesst agy den Aufruf durch, dann gelten
die --settings-Sperren).
"""
import json
import os
import re
import sys
import threading
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

SHELL_WERKZEUG = "run_command"
EDIT_WERKZEUGE = ("write_file", "edit_file", "write_to_file", "replace_file_content",
                  "multi_replace_file_content", "sed_file", "notebook_edit")
LESE_WERKZEUGE = ("read_file", "view_file")
PFAD_FELDER = ("Path", "path", "TargetFile", "targetFile", "AbsolutePath", "absolutePath",
               "NotebookPath", "notebook_path", "FilePath", "file_path")


def _log(text):
    """Eine ASCII-Zeile auf stderr; wirft nie (auch das Umwandeln ist gekapselt)."""
    try:
        zeile = str(text).replace("\n", " ").encode("ascii", "backslashreplace").decode("ascii")
        sys.stderr.write("[agy_gate_adapter] %s\n" % zeile)
    except Exception:
        pass


def _basis(payload):
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd:
        return cwd
    pfade = payload.get("workspacePaths")
    if isinstance(pfade, list) and pfade and isinstance(pfade[0], str) and pfade[0]:
        return pfade[0]
    return os.getcwd()


def _shell_cwd(args, base):
    """Host-Felder Cwd/cwd (wie die Pfad-Felder), relativ zur Nutzlast-Basis."""
    cwd = args.get("Cwd") or args.get("cwd")
    if isinstance(cwd, str) and cwd:
        return os.path.normpath(os.path.join(base, cwd))
    return base


def _pruefe_shell(args, base):
    befehl = args.get("CommandLine") or args.get("command") or ""
    if not isinstance(befehl, str) or not befehl:
        _log("run_command ohne lesbares CommandLine-Feld (Felder: %s) - nichts geprueft, Durchlass"
             % sorted(args))
        return None
    try:
        from checks import mainfolder
        urteil = mainfolder.pruefe_shell(befehl, base)
        if urteil.blockiert:
            return urteil.grund
    except Exception as exc:  # noqa: BLE001 - Shell-Kanal fail-open, laut
        _log("Hauptordner-Shell-Pruefung ausgefallen (%s: %s) - Durchlass" % (type(exc).__name__, exc))
    try:
        from checks import git_stash
        blockiert, grund = git_stash.evaluate(befehl)
        if blockiert:
            return "Git-Stash (git stash) blockiert: %s" % grund
    except Exception as exc:  # noqa: BLE001 - Shell-Kanal fail-open, laut
        _log("Stash-Pruefung ausgefallen (%s: %s) - Durchlass" % (type(exc).__name__, exc))
    lower = befehl.lower()
    if "git" in lower and any(verb in lower for verb in (
        "reset", "clean", "checkout", "switch", "restore", "worktree",
    )):
        try:
            from checks.git_verwerfen import verwerfen_grund
            return verwerfen_grund(befehl, _shell_cwd(args, base),
                                   "powershell" if sys.platform == "win32" else "bash")
        except Exception as exc:  # noqa: BLE001 - Zusatzkern: fail-open, laut.
            _log(f"Verwerfen-Pruefung ausgefallen ({type(exc).__name__}: {exc}) - "
                 "Verlust ungesicherter Arbeit ungeprueft, Aktion laeuft durch. Waechter reparieren.")
    return None


PRUEFER_ENV = "KS_AGY_PRUEFER"
# Ohne `~`: 8.3-Kurznamen (`ENV~1` = `.env`) waeren sonst ein Alias an der Geheimnis-Pruefung
# vorbei (#3126 R2); ohne `:`: keine Laufwerke und keine NTFS-Datenstroeme (`::$DATA`).
# #3126 R3: auch ohne `,` (PowerShell-Array: `type a,b` = zwei Pfade) und ohne `+`. Die Menge
# ist so eng, dass fuer PowerShell UND cmd jedes Wort genau ein Argument ist: kein Komma-Array,
# kein Splatting (`@`), kein Subausdruck/Variable (`$ ( )`), keine Skriptbloecke/Hashtabellen
# (`{ }`), keine Here-Strings/Anfuehrungszeichen/Backtick, kein `#`, kein `=`/`:`-Wert, keine
# Wildcards (`* ? [ ]`). Parameter (`-Path`, `-LiteralPath`, `-Recurse`) nur aus den Positivlisten.
_WORT = re.compile(r"^[A-Za-z0-9_./\\-]+$")
GIT_UNTERBEFEHLE = ("log", "show", "diff", "status", "grep", "blame")
GIT_OHNE_HELFER = ("--no-ext-diff", "--no-textconv")
GIT_SCHALTER = ("-n", "-p", "-i", "-l", "-w", "-s", "-F", "-e", "--", "--stat", "--oneline",
                "--name-only", "--name-status", "--cached", "--staged", "--short",
                "--porcelain", "--patch", "--follow", "--graph", "--decorate", "--no-color",
                "--ignore-case", "--line-number", "--count", "--files-with-matches"
                ) + GIT_OHNE_HELFER
# Inhalts-Vergleich -> git kann ein konfiguriertes externes Diff- oder Textconv-Programm
# starten (diff.external, diff.<treiber>.textconv; textconv ist bei diff/log/show/blame
# Standard). Dann muessen beide Abschalter im Befehl stehen.
GIT_DIFF_IMMER = ("diff", "show", "blame")
GIT_DIFF_SCHALTER = ("-p", "--patch", "--stat")
RG_SCHALTER = ("-n", "-i", "-l", "-c", "-w", "-F", "-S", "--line-number", "--ignore-case",
               "--files-with-matches", "--count", "--word-regexp", "--fixed-strings",
               "--smart-case", "--no-heading")
FINDSTR_SCHALTER = ("/i", "/n", "/r", "/l", "/b", "/e", "/x", "/v", "/m")
DIR_SCHALTER = ("/b", "/w", "/s", "/a")
SCHALTER_JE_PROGRAMM = {"git": GIT_SCHALTER, "rg": RG_SCHALTER, "findstr": FINDSTR_SCHALTER,
                        "dir": DIR_SCHALTER, "type": ()}
GEHEIM_ENDUNGEN = (".key", ".pem")


def _langer_name(pfad):
    """Vorhandener Pfad -> langer, aufgeloester Name (8.3-Kurznamen, Junctions/Links);
    sonst None. Windows: GetLongPathNameW; ueberall: realpath."""
    if not os.path.lexists(pfad):
        return None
    if os.name == "nt":
        import ctypes
        puffer = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetLongPathNameW(pfad, puffer, len(puffer)):
            pfad = puffer.value
    return os.path.realpath(pfad)


def _ist_geheim(pfad, base):
    from checks import secret
    teile = [t.rstrip(". ") for t in pfad.replace("\\", "/").split("/")]
    name = teile[-1].lower()  # Windows: `probe.key.` / `probe.pem ` = `probe.key` / `probe.pem`
    return (secret._is_secret("/".join(teile), cwd=base) or name.startswith(".env")
            or name.endswith(GEHEIM_ENDUNGEN))


def _pruefer_pfad(wort, base):
    """Grund, wenn `wort` als Pfad nicht zulaessig ist, sonst None."""
    teile = wort.replace("\\", "/").split("/")
    if wort.startswith(("/", "\\", "~")) or os.path.isabs(wort) or ".." in teile \
            or any(c in wort for c in ":~"):
        return "Pfad '%s' nicht relativ/innen" % wort
    if _ist_geheim(wort, base):
        return "Pfad '%s' ist ein Geheimnis" % wort
    lang = _langer_name(os.path.join(base, wort))
    if lang is not None:
        innen = os.path.normcase(_langer_name(base) or os.path.realpath(base))
        lang_n = os.path.normcase(lang)
        if lang_n != innen and not lang_n.startswith(innen.rstrip("\\/") + os.sep):
            return "Pfad '%s' zeigt aus dem Arbeitsordner hinaus (%s)" % (wort, lang)
        if _ist_geheim(os.path.relpath(lang, _langer_name(base) or base), base) \
                or _ist_geheim(lang, base):
            return "Pfad '%s' ist ein Geheimnis (langer Name %s)" % (wort, lang)
    return None


def _pruefe_pruefer_befehl(befehl, base):
    """Positivliste fester Befehlsformen (Pruefer-Modus); Grund fuer deny oder None."""
    if re.search(r"[^\x20-\x7e]", befehl):  # Zeilenumbruch, Tab, Nicht-ASCII: sonst schluckt split()
        return "Steuer- oder Nicht-ASCII-Zeichen im Befehl"
    worte = befehl.split(" ")
    worte = [w for w in worte if w]
    if not worte or any(not _WORT.match(w) for w in worte):
        return "unzulaessige Zeichen oder leerer Befehl"
    prog, rest = worte[0].lower(), worte[1:]
    if prog not in SCHALTER_JE_PROGRAMM:
        return "Programm '%s' nicht in der Positivliste" % worte[0]
    if prog == "git":
        if not rest or rest[0] not in GIT_UNTERBEFEHLE:
            return "git-Unterbefehl nicht in der Positivliste"
        unter, rest = rest[0], rest[1:]
        optionen = rest[:rest.index("--")] if "--" in rest else rest
        vergleich = unter in GIT_DIFF_IMMER or any(w in GIT_DIFF_SCHALTER for w in optionen)
        if vergleich and not all(s in optionen for s in GIT_OHNE_HELFER):
            return ("git %s mit Inhalts-Vergleich nur mit --no-ext-diff --no-textconv "
                    "(Form: git %s --no-ext-diff --no-textconv ...)" % (unter, unter))
    zeichen = "/" if prog in ("findstr", "dir") else "-"  # Windows-Schalter gross/klein egal
    frei = []
    for wort in rest:
        if zeichen == "/" and wort.startswith("-"):
            return "PowerShell-Parameter '%s' nicht in der Positivliste" % wort
        if not wort.startswith(zeichen):
            frei.append(wort)
        elif (wort.lower() if zeichen == "/" else wort) not in SCHALTER_JE_PROGRAMM[prog] \
                and not (prog == "git" and re.match(r"^-\d+$", wort)):
            return "Schalter '%s' nicht in der Positivliste" % wort
    if prog in ("rg", "findstr"):
        # erstes freies Wort = Muster; danach nur Dateien (kein Ordner-Lauf ueber Geheimnisse)
        if len(frei) < 2:
            return "%s braucht Muster und mindestens eine Datei" % prog
        frei = frei[1:]
        if any(os.path.isdir(os.path.join(base, w)) for w in frei):
            return "%s nur auf Dateien, nicht auf Ordner" % prog
    if prog == "type" and not frei:
        return "type ohne Datei"
    for wort in frei:
        grund = _pruefer_pfad(wort, base)
        if grund:
            return grund
    return None


def _pruefe_shell_pruefer(args, base):
    """Pruefer-Modus: jeder Fehler und jedes fehlende CommandLine ist deny."""
    befehl = args.get("CommandLine") or args.get("command")
    if not isinstance(befehl, str) or not befehl.strip():
        return "Pruefer-Modus: run_command ohne lesbares CommandLine - blockiert (fail-closed)."
    try:
        grund = _pruefe_pruefer_befehl(befehl, base)
    except Exception as exc:  # noqa: BLE001 - Pruefer-Modus fail-closed
        grund = "Pruefung fehlgeschlagen (%s)" % type(exc).__name__
    if grund:
        return ("Pruefer-Modus (KS_AGY_PRUEFER): Befehl nicht in der Positivliste fester "
                "Lese-Formen: %s - blockiert." % grund)
    return None


def _pfade(args):
    """Alle lesbaren Pfad-Felder des Aufrufs; leer = Ziel unbestimmbar."""
    werte = (args.get(feld) for feld in PFAD_FELDER)
    return [w for w in werte if isinstance(w, str) and w.strip()]


def _ohne_pfad(werkzeug):
    return ("%s ohne lesbares Pfad-Feld (%s) - Ziel unbestimmbar, blockiert (fail-closed)."
            % (werkzeug, ", ".join(PFAD_FELDER)))


def _pruefe_edit(werkzeug, args, base):
    pfade = _pfade(args)
    if not pfade:
        return _ohne_pfad(werkzeug)
    try:
        from checks import mainfolder
        for pfad in pfade:
            urteil = mainfolder.pruefe_edit(pfad, base)
            if urteil.blockiert:
                return urteil.grund
        return None
    except Exception as exc:  # noqa: BLE001 - Datei-Kanal fail-closed
        return ("Hauptordner-Pruefung (%s) fehlgeschlagen (%s: %s) - blockiert (fail-closed)."
                % (werkzeug, type(exc).__name__, exc))


def _pruefe_lesen(werkzeug, args, base):
    pfade = _pfade(args)
    if not pfade:
        return _ohne_pfad(werkzeug)
    try:
        from checks import secret
        for pfad in pfade:
            if secret._is_secret(pfad, cwd=base):
                return ("Lesen von '%s' ist geblockt (Geheimnisschutz, checks.secret nach "
                        "deny_policy.json). Keine Geheimnisse lesen/kopieren (P0)." % pfad)
        return None
    except Exception as exc:  # noqa: BLE001 - Lese-Kanal fail-closed (P0)
        return ("Geheimnis-Pruefung (%s) fehlgeschlagen (%s: %s) - blockiert (fail-closed)."
                % (werkzeug, type(exc).__name__, exc))


TREUE_ENV = "KS_AGY_TREUE_PAPIERE"


def _pruefe_treue(werkzeug, args, base):
    """Treue-Modus: nur Lesen der genannten Papiere; jeder Fehler ist deny."""
    try:
        if werkzeug not in LESE_WERKZEUGE:
            raise ValueError("Werkzeug '%s' nicht erlaubt" % werkzeug)
        papiere = json.loads(os.environ[TREUE_ENV])
        if not (isinstance(papiere, list) and len(papiere) == 2
                and all(isinstance(p, str) and os.path.isabs(p) for p in papiere)):
            raise ValueError("Papierliste nicht aus genau zwei absoluten Pfaden")
        # normcase: unter Windows ohne Gross-/Kleinschreibung.
        erlaubt = {os.path.normcase(os.path.realpath(p)) for p in papiere}
        if len(erlaubt) != 2:
            raise ValueError("zweimal dasselbe Papier")
        ziele = [args[feld] for feld in PFAD_FELDER if feld in args]
        if not ziele:
            raise ValueError("kein Pfad-Feld")
        for ziel in ziele:
            if not (isinstance(ziel, str) and ziel.strip()) or os.path.normcase(
                    os.path.realpath(os.path.join(base, ziel))) not in erlaubt:
                raise ValueError("Pfad %r ist keines der Papiere" % (ziel,))
        return None
    except Exception as exc:  # noqa: BLE001 - Treue-Modus fail-closed
        return "Treue-Modus (%s): %s: %s - blockiert." % (TREUE_ENV, type(exc).__name__, exc)


def pruefe(payload):
    """Grund (str) fuer ein deny, sonst None."""
    aufruf = payload.get("toolCall")
    if not isinstance(aufruf, dict) or not isinstance(aufruf.get("name"), str) or not aufruf["name"]:
        return "Hook-Eingabe ohne toolCall.name - Aufruf nicht pruefbar, blockiert (fail-closed)."
    werkzeug = aufruf["name"]
    args = aufruf.get("args")
    if not isinstance(args, dict):
        args = {}  # Systemgrenze: die Werkzeug-Zweige unten behandeln das fehlende Feld je Kanal
    base = _basis(payload)
    if TREUE_ENV in os.environ:
        return _pruefe_treue(werkzeug, args, base)
    if werkzeug == SHELL_WERKZEUG and os.environ.get(PRUEFER_ENV):
        return _pruefe_shell_pruefer(args, base)
    if werkzeug == SHELL_WERKZEUG:
        return _pruefe_shell(args, base)
    if werkzeug in EDIT_WERKZEUGE:
        return _pruefe_edit(werkzeug, args, base)
    if werkzeug in LESE_WERKZEUGE:
        return _pruefe_lesen(werkzeug, args, base)
    return None


ORTE_ABLAGE = "agy_orte_hinweise.json"
# 24 h (BAUCH, W-F-Brief): liegen gebliebene Texte verschwinden beim naechsten
# Schreiben, statt spaeter in einer wiederverwendeten conversationId aufzutauchen.
ORTE_ALTER_S = 24 * 60 * 60
# 5 s; Quelle W-F-Brief / ks_gate.js. Ablauf: Durchlass ohne Orts-Hinweis.
ORTE_SEKUNDEN = 5


def _orte_vormerken(payload):
    """Nach allow, ausserhalb des fail-closed-Zweigs; niemals Befehlstext ablegen."""
    def schreiben():
        try:
            from checks.orte_hinweis import hinweis
            import ablage_zustand
            call = payload.get("toolCall") or {}
            tool, args = call.get("name"), call.get("args") or {}
            basis = _basis(payload)
            if tool == SHELL_WERKZEUG:
                # Installiertes agy.EXE, Schema Byte 263963497: json:"Cwd",
                # "The current working directory for the command" (S2 #5431).
                # Auch Verwerfen nutzt diesen Ordner; Hauptordner behaelt seine Basis.
                basis = _shell_cwd(args, basis)
                # Gemessene Host-Shell, nicht der Werkzeugname (Abnahme #5431).
                name = "PowerShell" if sys.platform == "win32" else "Bash"
                aufrufe = [(name, {"command": args.get("CommandLine") or args.get("command")})]
            elif tool in EDIT_WERKZEUGE:
                aufrufe = [("Write", {"file_path": p}) for p in dict.fromkeys(_pfade(args))]
            else:
                return
            texte = []
            for name, eingabe in aufrufe:
                text = hinweis(name, eingabe, basis,
                               session_id=payload["conversationId"],
                               agent_id=payload.get("parentConversationId"))
                if isinstance(text, str) and text.strip() and text not in texte:
                    texte.append(text)
            if not texte:
                return  # Kein Treffer: auch keine leere Ablage/Schreibung erzeugen.
            jetzt = time.time()

            def aendern(eintraege):
                if abgelaufen.is_set():
                    return None  # aendere: None bedeutet nicht schreiben.
                eintraege = {k: v for k, v in eintraege.items()
                             if isinstance(v, dict) and isinstance(v.get("zeit"), (int, float))
                             and jetzt - v["zeit"] <= ORTE_ALTER_S}
                if texte and not abgelaufen.is_set():
                    alt = eintraege.get(payload["conversationId"], {}).get("texte", [])
                    alt = [t for t in alt if isinstance(t, str)] if isinstance(alt, list) else []
                    eintraege[payload["conversationId"]] = {
                        "zeit": jetzt, "texte": list(dict.fromkeys(alt + texte))}
                return eintraege

            if not abgelaufen.is_set():
                ablage_zustand.aendere(ORTE_ABLAGE, aendern, timeout=ORTE_SEKUNDEN)
        except BaseException:
            pass

    try:
        if os.environ.get(PRUEFER_ENV) or not payload.get("conversationId"):
            return
        call = payload.get("toolCall") or {}
        if call.get("name") not in (SHELL_WERKZEUG, *EDIT_WERKZEUGE):
            return
        abgelaufen = threading.Event()
        lauf = threading.Thread(target=schreiben, daemon=True)
        lauf.start()
        lauf.join(ORTE_SEKUNDEN)
        abgelaufen.set()
    except BaseException:
        pass


def main():
    try:
        # Bytes selbst als UTF-8 dekodieren (Windows-Codepage wuerde Nicht-ASCII verfaelschen, #2477).
        roh = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(roh)
        if not isinstance(payload, dict):
            raise ValueError("Hook-Eingabe ist kein JSON-Objekt")
        grund = pruefe(payload)
    except Exception as exc:  # noqa: BLE001 - nie still durchlassen
        _log("Adapter-Urteil fehlgeschlagen: %s: %s" % (type(exc).__name__, exc))
        grund = ("KS-Gate: Hook-Eingabe nicht pruefbar (%s) - blockiert (fail-closed)."
                 % type(exc).__name__)
    urteil = {"decision": "deny", "reason": grund} if grund else {"decision": "allow"}
    if not grund:
        # Eigener BaseException-Guard: Orts-Fehler duerfen nie ins fail-closed oben gelangen.
        try:
            _orte_vormerken(payload)
        except BaseException:
            pass
    sys.stdout.write(json.dumps(urteil, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
