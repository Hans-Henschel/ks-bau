#!/usr/bin/env python3
"""W-PI-1B-EF-ENTWURF (Ef2a), Runde 2 - KS-Pi-Gate-Adapter (duenne Uebersetzungsschicht).

Ort: <repo>/scripts/hooks/pi_gate_adapter.py (neue Hook-Datei, Plan Z. 214).

================================================================================
AUFRUF-VERTRAG (vom .pi/extensions/ks_gate.js gebaut): stdin = EIN JSON-Objekt
  {"tool": "<pi-tool-name>", "args": {...}, "cwd": "<absoluter pfad>"}

AUSGABE-VERTRAG (Runde 1, Einwand 1): der Adapter schreibt GENAU EIN JSON-Objekt auf
stdout - ein ausdrueckliches Urteil, kein blosses Exit 0:
  {"erlaubt": true, "grund": null}         -> Exit 0   (nur DIESES Feld true erlaubt)
  {"erlaubt": false, "grund": "<text>"}    -> Exit 2   (Block, Grund auf stdout + stderr)
  kein/ kaputtes JSON                      -> Exit 2   (Fail-closed; ks_gate.js blockt)
ks_gate.js laesst NUR bei Exit 0 UND geparstem `erlaubt === true` durch. Ein Exit 0
ohne verwertbares Urteil genuegt NICHT (Auftrag Runde 1, Punkt 1).

Geprueft werden die pi-Werkzeuge write, edit, bash, powershell, read (E0 M3). Input-Felder
(installiertes Paket, belegt):
  write:  {path, content}                             (dist/core/tools/write.d.ts:5-6)
  edit:   {path, edits: [{oldText, newText}, ...]}    (dist/core/tools/edit.d.ts:6-9)
  bash / powershell: {command}                        (bash.d.ts:7, powershell.d.ts:10)
  read:   {path}                                      (read.d.ts:7)
Die Such-Werkzeuge grep/find/ls schickt ks_gate.js nicht mehr hierher: Suchen sind frei
(W-SPERRABRISS-E1A, Hans-Entscheid 2026-10-24). Ein trotzdem ankommender Name faellt durch
`pruefe` auf "erlaubt".

================================================================================
WURZEL-FIX statt Pflaster (Runde 1, Einwand 1) - WARUM DIREKTER KERN-AUFRUF:
Der wiederverwendete OpenCode-Adapter (scripts/hooks/opencode_gate_adapter.py) schluckt
Fehler SELBST (Import- und Laufzeit-Fehler pro Zusatzgurt werden zu `None` bzw. einer leeren
Scanner-Liste - "nicht geprueft" sieht dort aus wie "erlaubt"; bewusste OC-Doktrin: fail-open,
weil weitere Kanaele daneben liegen). Fuer den Pi-Weg ist das der gemeldete Fehler (Audit-
Runde 0, NO-GO Punkt 1): Pi hat KEINEN zweiten Kanal.

Dieser Adapter ruft deshalb NICHT die OC-Huellen-Funktionen _check_* auf, sondern
laedt die Pruef-Module DIREKT (checks/mainfolder, checks/git_stash, checks/secret,
checks/prozess_ende: direkte Namens-Beendigung; Fehler blockieren, fail-closed).
Ein Fehler beim Laden oder im Lauf schlaegt hier durch und wird zu einem benannten
BLOCK - nie zu einem stillen Durchlassen. Verworfen wurde die Alternative (b) "fail-closed-
Schalter im geteilten opencode_gate_adapter.py als Diff": groesserer Radius, gleicher Zweck.
Begruendung + verworfener Weg: plan/_runtime/pi_entwurf/ef/diffs/option-b-verworfen.md.

REUSE, KEIN PARALLELWEG (regeln/feedback_legitime_abhaengigkeit_voraussetzen_...): die
eigentliche Erkennungslogik ist unveraendert die der BESTEHENDEN Kerne - hier importiert,
nicht kopiert und nicht neu formuliert (Klebecode-Ausnahme WFB-FVE-01):
  checks/mainfolder.pruefe_edit/pruefe_shell               -> Hauptordner-Schreib-Sperre
                                                              (beide Stufen, SYS-SPERRABRISS-01 E4)
  checks/git_stash.uses_git_stash                        -> Stash-Sperre
  checks/git_verwerfen.verwerfen_grund                   -> Verlust ungesicherter Arbeit
    (lazy nur bei git+Verb; eigener Ausfall blockiert nur diesen Pruefaufruf)
  checks/secret._is_secret/_basename/_split + Tabellen   -> Schluessel-Dateien (read/Shell) und
                                                              Shell-Tokenisierung (find-Aktion)
KEINE Ziel-Regex in DIESER Datei. Der Persona-Schutz (checks/persona) ist entfernt
(W-SPERRABRISS-E3A1, Hans-Massstab 2026-10-23: mechanische Sperre ohne Nutzen). Der Geheimnis-
Such-Teil (grep/find/ls-Werkzeuge) ist entfernt (W-SPERRABRISS-E1A: Suchen sind frei).
W-PRF-Z1 E1 prueft Shell-Pfadliterale wieder gegen dieselbe Geheimnis-Klassifikation
wie read; keine eigene Geheimnis-Musterliste und kein Lesen der Zieldateien.

GEBLIEBEN aus der Shell-Suche (Router-Entscheid E1A, Hauptordner-Schutz gehoert zu "bleibt"):
`find` MIT Aktion (-exec/-execdir/-ok/-okdir/-delete/-fprint/-fprint0/-fprintf/-fls) kann
ausfuehren, loeschen oder schreiben. Startpfade ueber _baum_grund (Arbeitsordner, dessen
Vorfahre, Git-Stamm, Verknuepfung, ausserhalb des Worktrees, Hauptordner im Baum -> Block),
der Befehl hinter -exec/-ok wird als eigener Shell-Befehl voll geprueft (er laeuft im cwd),
-fprint*-/-fls-Ausgabedateien gegen das Hauptordner-Praedikat. `-printf`/`-print` bleiben
erlaubt. Klammer-Ausdruecke (`\\(`, `'('`) und `\\;` werden zum find-Ausdruck zusammengezogen.
Huellen (env/sudo/xargs/nice/time ...) und Nested-Shells (bash/sh -c, cmd /c, powershell/pwsh
-c/-Command) werden aufgeloest.
RESTGRENZE (benannt): Aufzaehl-Pipelines (`find ... | xargs rm`), Aufzaehler in `$( ... )`,
Schleifen/Variablen, Zwischendateien und andere Aufzaehler (`fd -x`, `git ls-files | xargs`)
prueft dieser Adapter nicht mehr - die Pipeline-Regel war Inhaltslese-Schutz und ist mit dem
Geheimnis-Teil gefallen; direkte Schreibziele im Hauptordner faengt checks/mainfolder.

FAILURE-POLICY (dieser Datei, fail-CLOSED, abweichend von OC und laut benannt):
  * beim Start geladener Kern nicht ladbar -> JEDE relevante Aktion blockt mit Grund.
  * Verwerfen-Kern nicht ladbar -> nur git+Verb-Treffer blockt (lazy Import).
  * irgendeine Pruefung wirft           -> Block mit benanntem Grund (kein `None`-Fallback).
  * Shell-Befehl nicht tokenisierbar    -> Block (nicht geprueft != erlaubt).
EXIT-KONVENTION: 0 = Urteil "erlaubt:true", 2 = Urteil "erlaubt:false"/nicht pruefbar.

TROCKENTEST ohne Pi: scripts/hooks/tests/test_pi_gate_adapter.sh.
Pfad-Pruefung der find-Aktion: Suchpfade strikt aufloesen, jede Verknuepfung im Pfad und im
Baum blocken, ebenso ausserhalb des Worktrees/unaufloesbar. Nur Metadaten, nie Datei-Inhalte
lesen. Worktree = erster Vorfahr mit .git oder AGENTS.md + scripts/wurzeln.py; fuer synthetische, nicht-Git-
Arbeitsraeume die angegebene cwd. Werte: _WALK_LIMIT=20000 (abgenommener R2-Entscheid;
groessere Baeume blocken), Shell-Tiefe=3 (R2-Entscheid; tiefere Huellen blocken). Git-Bash-/
Cygwin-Pfade /<lw>/... werden VOR der Pruefung in <LW>:/... uebersetzt (W-PI-GATE-FIX-1).
Keine zirkulaeren Imports: dieser Adapter -> checks/*, nie zurueck.
"""
import json
import os
import re
import sys

_HIER = os.path.dirname(os.path.abspath(__file__))


# pi-Werkzeuge, die ueberhaupt geprueft werden (ks_gate.js schickt nur diese Namen).
_PRUEFWERKZEUGE = ("write", "edit", "bash", "powershell", "read")

_WILDCARD = ("*", "?", "[")


def _hooks_ordner():
    """Ort des ordentlichen scripts/hooks/: erst neben dieser Datei, dann walk-up.
    Die geerbte Grenze 8 stammt aus R2; kein Fund -> jede Aktion blockiert."""
    if os.path.isfile(os.path.join(_HIER, "opencode_gate_adapter.py")):
        return _HIER
    bauer = _HIER
    for _ in range(8):
        kandidat = os.path.join(bauer, "scripts", "hooks", "opencode_gate_adapter.py")
        if os.path.isfile(kandidat):
            return os.path.join(bauer, "scripts", "hooks")
        elternteil = os.path.dirname(bauer)
        if elternteil == bauer:
            break
        bauer = elternteil
    return None


# ---------------------------------------------------------------------------
# Kern-Laden: EINMAL beim Start, JEDER Fehler wird gemerkt und blockt spaeter jede
# relevante Aktion. Bewusst KEIN try/except-Schlucken pro Kern (das war der OC-Fehler).
# ---------------------------------------------------------------------------
_KERN = {
    "mainfolder": None,
    "is_main_target": None,
    "is_main_path": None,
    "uses_git_stash": None,
    "beendet_nach_namen": None,
    "secret": None,
}
_KERN_FEHLER = None


def _kerne_laden():
    global _KERN_FEHLER
    hooks = _hooks_ordner()
    if hooks is None:
        _KERN_FEHLER = ("Pruef-Kerne von %s aus nicht auffindbar" % _HIER)
        return
    if hooks not in sys.path:
        sys.path.insert(0, hooks)
    try:
        from checks import mainfolder as mainfolder_mod
        from checks.mainfolder import is_main_target, is_main_path
        from checks.git_stash import uses_git_stash
        from checks.prozess_ende import beendet_nach_namen
        from checks import secret as secret_mod
    except Exception as exc:  # noqa: BLE001 - jeder Ladefehler blockt (fail-closed)
        _KERN_FEHLER = "Pruef-Kern nicht ladbar (%s: %s)" % (type(exc).__name__, exc)
        return
    for pflicht in ("_is_secret", "_basename", "_split", "_is_cmd_flag", "_ASSIGN",
                    "WRAPPERS", "SHELL_INTERPRETERS", "OPERATORS"):
        if not hasattr(secret_mod, pflicht):
            _KERN_FEHLER = "checks.secret ohne erwartetes Mitglied '%s'" % pflicht
            return
    _KERN.update(
        mainfolder=mainfolder_mod,
        is_main_target=is_main_target,
        is_main_path=is_main_path,
        uses_git_stash=uses_git_stash,
        beendet_nach_namen=beendet_nach_namen,
        secret=secret_mod,
    )


_kerne_laden()


# ---------------------------------------------------------------------------
# Hilfen
# ---------------------------------------------------------------------------
def _datei_pfad(args):
    if not isinstance(args, dict):
        return None
    for key in ("path", "filePath", "file_path"):
        v = args.get(key)
        if isinstance(v, str) and v:
            return v
    return None


def _secret_treffer(wert, cwd=None):
    """Schluessel-Datei-Klassifikation durch den KERN selbst (checks.secret._is_secret: voller
    Dateiname gegen die SSOT-Namensregex, Platzhalter-Ausnahme ebenfalls nur bei vollem
    Namen). Keine eigene Projektion. `wert` ist ein Pfad (read) -> Name = Basename."""
    if not isinstance(wert, str) or not wert:
        return None
    secret = _KERN["secret"]
    name = secret._basename(wert)
    if name and secret._is_secret(wert, cwd):
        return name
    return None


def _shell_secret_grund(command, cwd):
    """Pfadliterale aus Shell-Tokens gegen die read-Klassifikation pruefen.

    Der geteilte Lexer erhaelt Windows-Backslashes und entfernt aeussere Quotes;
    Operatoren (auch Umleitungen ohne Leerraum) werden getrennt. Zuweisungs-/Options-
    Werte sowie inline zitierte Befehle werden ebenfalls betrachtet. Keine Expansion:
    dynamisch zusammengesetzte Pfade, Variablen, Globs und Skriptinhalte sind damit
    nicht allgemein abgesichert. Auch ein bloss erwaehntes Geheimnis-Literal blockt.
    """
    secret = _KERN["secret"]
    offen = [command]
    while offen:
        text = offen.pop()
        tokens = secret._split(text)
        if tokens is None:
            return "Shell-Befehl nicht tokenisierbar -> blockiert (fail-closed)."
        for token in tokens:
            kandidat = token
            if "=" in kandidat:
                kandidat = kandidat.split("=", 1)[1]
            elif kandidat.startswith("-") and ":" in kandidat:
                kandidat = kandidat.split(":", 1)[1]
            kandidat = kandidat.strip("\"'")
            if _secret_treffer(kandidat, cwd):
                return ("Lesen von '%s' per Shell ist geblockt (Geheimnisschutz, "
                        "checks.secret nach deny_policy.json). Keine Geheimnisse "
                        "lesen/kopieren (P0)." % kandidat)
            # Nur echte, kuerzere Untertexte erneut zerlegen: keine Tiefen-Kappe.
            if any(z.isspace() for z in kandidat) and len(kandidat) < len(text):
                offen.append(kandidat)
    return None


def _ist_dir(pfad):
    try:
        return os.path.isdir(pfad)
    except OSError:
        return False


def _ist_datei(pfad):
    try:
        return os.path.isfile(pfad)
    except OSError:
        return False


# W-PI-GATE-FIX-1 - Git-Bash-/Cygwin-Pfad-Uebersetzung. /<lw>/... (z.B. /g/scripts,
# /c/Users/<Name>/...) und /cygdrive/<lw>/... bezeichnen unter Git Bash/Cygwin dieselbe
# Datei wie "<LW>:/...". Ohne Uebersetzung laeuft der Komponenten-Lauf unter '\g\...'
# in den Wurzelbereich des AKTUELLEN Laufwerks und scheitert dort - erlaubte Suchen
# im eigenen Worktree blockierten, und resolvierbare ausserhalb-Pfade bekamen
# "nicht aufloesbar" statt "ausserhalb des Worktrees" (Punkt 3).
_GITBASH_PFAD = re.compile(r"^/(?:cygdrive/)?([a-zA-Z])((?:/.*)?)$")


def _pfad_nach_windows(pfad):
    """/<lw>/rest bzw. /cygdrive/<lw>/rest -> <LW>:/rest, alles andere unveraendert.
    Reine Umschreibung des PRUEFWerts (Metadaten); es wird nichts gelesen.
    Restgrenze: eine echte Windows-Power-Shell-Eingabe wie "/c/..." laesst sich auf
    diesem Weg nicht vom Git-Bash-Lesen unterscheiden - sie bekommt nach der
    Uebersetzung dieselbe Lesart wie Git Bash."""
    m = _GITBASH_PFAD.match(pfad) if isinstance(pfad, str) else None
    if not m:
        return pfad
    return "%s:%s" % (m.group(1).upper(), m.group(2) or "/")


def _pfad_grund(pfad, cwd):
    """Nur Metadaten: keine Verknuepfung, strikt aufloesbar, im eigenen Worktree.
    Auch Vorfahren pruefen (Junctions, Datei-Symlinks, dangling links). Vor normpath
    Komponenten ablaufen, damit link/../datei nicht unbemerkt normalisiert wird."""
    if not isinstance(pfad, str) or not pfad or any(z in pfad for z in _WILDCARD):
        return "Pfad nicht eindeutig bestimmbar -> blockiert (fail-closed)."
    pfad = _pfad_nach_windows(pfad)  # W-PI-GATE-FIX-1: /<lw>/... -> <LW>:/...
    try:
        basis = os.path.abspath(cwd or os.getcwd())
        stamm = basis
        while not (os.path.exists(os.path.join(stamm, ".git")) or
                   (os.path.isfile(os.path.join(stamm, "AGENTS.md")) and
                    os.path.isfile(os.path.join(stamm, "scripts", "wurzeln.py")))):
            eltern = os.path.dirname(stamm)
            if eltern == stamm:
                stamm = basis  # synthetischer Arbeitsraum ohne Repository-Markierung
                break
            stamm = eltern
        roh = pfad if os.path.isabs(pfad) else os.path.join(basis, pfad)
        lauf = os.path.splitdrive(roh)[0] + os.sep
        rest = os.path.splitdrive(roh)[1].replace("\\", "/").lstrip("/")
        for teil in rest.split("/"):
            if not teil or teil == ".":
                continue
            lauf = os.path.join(lauf, teil)
            real = os.path.realpath(lauf, strict=True)
            if os.path.islink(lauf) or (hasattr(os.path, "isjunction") and os.path.isjunction(lauf)) or \
                    os.path.normcase(real) != os.path.normcase(os.path.abspath(lauf)):
                return "Pfad ist/enthaelt eine Verknuepfung (Symlink/Junction) -> blockiert."
        real = os.path.realpath(roh, strict=True)
        grenze = os.path.realpath(stamm, strict=True)
        try:
            gleiche_wurzel = (os.path.normcase(os.path.commonpath([real, grenze]))
                              == os.path.normcase(grenze))
        except ValueError:
            # commonpath wirft bei verschiedenen Laufwerken (C: vs. G:) - das ist IMMER
            # "ausserhalb", nicht "nicht aufloesbar" (W-PI-GATE-FIX-1 Punkt 3).
            gleiche_wurzel = False
        if not gleiche_wurzel:
            return "Aufgeloestes Ziel liegt ausserhalb des Worktrees -> blockiert."
    except (OSError, ValueError, RuntimeError) as exc:
        return "Pfad nicht aufloesbar (%s) -> blockiert (fail-closed)." % type(exc).__name__
    return None


# Obergrenze fuer das Durchlaufen eines Such-Zielordners (Eintraege). Wert: abgenommener
# R2-Entscheid; Konsequenz: groesserer Baum -> Block (fail-closed), nie Durchlass.
_WALK_LIMIT = 20000


def _walk_fehler(exc):
    raise exc


def _schreibziel(pfad, cwd):
    """True, wenn `pfad` (roh, absolut oder aufgeloest) ein Hauptordner-Segment traegt -
    dasselbe Kern-Praedikat wie die Hauptordner-Pruefung (checks.mainfolder.is_main_path)."""
    pfad = _pfad_nach_windows(pfad)  # W-PI-GATE-FIX-1: /<lw>/... -> <LW>:/...
    absolut = pfad if os.path.isabs(pfad) else os.path.join(cwd or os.getcwd(), pfad)
    for kandidat in (pfad, absolut, os.path.realpath(absolut)):
        if _KERN["is_main_path"](kandidat):
            return True
    return False


def _ordner_grund(ziel, cwd):
    """None, wenn `ziel` ein GEZIELTER Ordner ohne Hauptordner-Eintrag ist; sonst Grund.
    Gezielt = weder Arbeitsordner noch dessen Vorfahre noch ein Git-Stamm. Verknuepfungen im
    Baum und Hauptordner-Eintraege im Baum blocken (find-Aktion kann loeschen/ausfuehren)."""
    try:
        real = os.path.realpath(ziel)
        basis = os.path.realpath(cwd or os.getcwd())
        if os.path.normcase(basis) == os.path.normcase(real) or \
                os.path.normcase(basis).startswith(os.path.normcase(real).rstrip("\\/") + os.sep):
            return "Suchziel ist Arbeitsordner oder dessen Vorfahre (ganzer Baum)"
        if os.path.exists(os.path.join(real, ".git")):
            return "Suchziel ist ein Git-Stamm (ganzer Baum)"
        zaehler = 0
        for wurzel, ordner, dateien in os.walk(real, followlinks=False, onerror=_walk_fehler):
            for n in list(ordner) + list(dateien):
                zaehler += 1
                if zaehler > _WALK_LIMIT:
                    return "Suchordner hat mehr als %d Eintraege (nicht ueberschaubar)" % _WALK_LIMIT
                if _schreibziel(os.path.join(wurzel, n), cwd):
                    return "Suchordner enthaelt Hauptordner-Ziel '%s'" % n
                grund = _pfad_grund(os.path.join(wurzel, n), cwd)
                if grund:
                    return grund
    except OSError as exc:
        return "Suchordner nicht durchlaufbar (%s)" % type(exc).__name__
    return None


def _baum_grund(pfad, cwd, was):
    """Grund, warum eine find-Aktion ueber `pfad` blockt (oder None: Einzeldatei bzw. gezielter
    Ordner ohne Hauptordner-Reichweite). Die Aktion kann ausfuehren/loeschen/schreiben."""
    if not isinstance(pfad, str) or not pfad:
        return ("%s ohne Pfad (rekursiv ab Arbeitsordner) -> blockiert: die Aktion koennte "
                "bis in den Hauptordner reichen." % was)
    if any(z in pfad for z in _WILDCARD):
        return ("%s mit Platzhalter '%s' -> blockiert: die Menge der erreichten "
                "Dateien ist nicht bestimmbar (fail-closed)." % (was, pfad))
    pfad = _pfad_nach_windows(pfad)  # W-PI-GATE-FIX-1: /<lw>/... -> <LW>:/...
    grund = _pfad_grund(pfad, cwd)
    if grund:
        return "%s: %s" % (was, grund)
    if _schreibziel(pfad, cwd):
        return ("%s: Ziel '%s' ist Hauptordner -> blockiert (Hauptordner-Schutz)."
                % (was, pfad))
    ziel = pfad if os.path.isabs(pfad) else os.path.join(cwd or os.getcwd(), pfad)
    if _ist_datei(ziel):
        return None
    if _ist_dir(ziel):
        grund = _ordner_grund(ziel, cwd)
        if grund:
            return ("%s ueber Ordner '%s' -> blockiert: %s (Hauptordner-Schutz)."
                    % (was, pfad, grund))
        return None
    return ("%s: Ziel '%s' nicht als Datei oder Ordner bestimmbar -> blockiert "
            "(fail-closed)." % (was, pfad))


# --- Shell: Programmname normalisieren, Huellen aufloesen ----------------------------
_PROG_ENDUNGEN = (".exe", ".cmd", ".bat")
_ZAHLWERT = re.compile(r"^(?:\d+(?:\.\d+)?[smhd]?|0x[0-9a-f]+)$", re.IGNORECASE)
# Optionen je Huelle, die EIN Folgetoken als Wert nehmen (klein geschrieben verglichen).
_HUELLE_WERT_OPT = {
    "env": {"-u", "--unset", "-c", "--chdir", "-a", "--argv0"},
    "sudo": {"-u", "-g", "-h", "-p", "-r", "-t", "-c", "-d", "--user", "--group"},
    "doas": {"-u", "-c"},
    "nice": {"-n", "--adjustment"},
    "ionice": {"-c", "-n", "-p", "--class", "--classdata"},
    "xargs": {"-n", "-i", "-l", "-p", "-d", "-e", "-s", "-a", "--max-args",
              "--delimiter", "--arg-file"},
    "timeout": {"-s", "-k", "--signal", "--kill-after"},
    "stdbuf": set(), "time": set(), "nohup": set(), "command": set(), "setsid": set(),
    "taskset": set(), "chrt": set(),
}
_ENV_STRING_OPT = {"-s", "--split-string"}
_PS_FAMILIE = frozenset({"pwsh", "powershell"})
_PS_ENCODED = frozenset({"-e", "-ec", "-enc", "-encodedcommand", "-encodedarguments"})
_PS_DATEI = frozenset({"-f", "-file"})
# R1: find-Aktionen, die ausfuehren, loeschen oder in eine Datei schreiben (GNU/BSD find).
_FIND_AUSFUEHREN = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
_FIND_DATEI_AUSGABE = frozenset({"-fprint", "-fprint0", "-fprintf", "-fls"})
_FIND_AKTIONEN = _FIND_AUSFUEHREN | _FIND_DATEI_AUSGABE | {"-delete"}
_FIND_EXEC_ENDE = frozenset({";", "+", "\\", "\\;", "\\+"})
_KLAMMERN = frozenset({"(", ")"})


def _prog(tok):
    """Programmname normalisiert: Pfad weg, .exe/.cmd/.bat weg, klein geschrieben."""
    name = tok.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
    for endung in _PROG_ENDUNGEN:
        if name.endswith(endung):
            return name[:-len(endung)]
    return name


def _befehl_aufloesen(seg):
    """Eine Kommando-Reihe von Zuweisungen (VAR=...) und Huellen (env/sudo/xargs/nice/time...)
    befreien. Returns (prog|None, rest, huellen). Sonderfall: `env -S "<befehl>"` ->
    ("<env-split>", [befehl], huellen). Huellen-Mengen sind die des Kerns
    (checks.secret.WRAPPERS), keine eigene Liste; `huellen` zeigt z.B. ein `xargs` an."""
    secret = _KERN["secret"]
    huelle = None
    huellen = []
    i = 0
    while i < len(seg):
        tok = seg[i]
        if secret._ASSIGN.match(tok):
            i += 1
            continue
        if huelle is not None:
            lo = tok.lower()
            if tok.startswith("-"):
                if huelle == "env" and lo in _ENV_STRING_OPT and i + 1 < len(seg):
                    return "<env-split>", [seg[i + 1]], huellen
                i += 2 if lo in _HUELLE_WERT_OPT.get(huelle, ()) else 1
                continue
            if _ZAHLWERT.match(tok):
                i += 1
                continue
        prog = _prog(tok)
        if prog in secret.WRAPPERS:
            huelle = prog
            huellen.append(prog)
            i += 1
            continue
        return prog, seg[i + 1:], huellen
    return None, [], huellen

def _segmente(command):
    """Kommando-Reihen samt der Operatoren DAVOR: [(ops_tuple, tokens), ...]. Die Operatoren
    werden gebraucht, um Pipes (`|`) und Unterausdruecke (`$(`/`(`) zu erkennen."""
    secret = _KERN["secret"]
    tokens = secret._split(command)
    if not tokens:
        return None
    segmente, ops, cur = [], [], []
    for tok in tokens:
        if tok in secret.OPERATORS:
            if cur:
                segmente.append((tuple(ops), cur))
                ops, cur = [], []
            ops.append(tok)
        else:
            cur.append(tok)
    if cur:
        segmente.append((tuple(ops), cur))
    return segmente


def _zusammen(tokens):
    """Tokens wieder zu EINEM Befehlstext; Tokens mit Leerraum bleiben ein Token."""
    teile = []
    for t in tokens:
        if not any(z.isspace() for z in t):
            teile.append(t)
        elif "'" not in t:
            teile.append("'%s'" % t)
        else:
            teile.append('"%s"' % t)
    return " ".join(teile)

def _find_ausdruck(segmente, i):
    """Ausdruck des find-Aufrufs in Segment i: dessen Rest plus Folge-Segmente, die nur durch
    Klammern (`'('`, `\\(`) oder einen mit Backslash maskierten Operator (`\\;`) abgetrennt
    sind. Returns (tokens, letzter_index). Die Operatoren bleiben als Tokens erhalten."""
    _prog_, toks, _h = _befehl_aufloesen(segmente[i][1])
    toks = list(toks)
    j = i
    while j + 1 < len(segmente):
        ops_n, seg_n = segmente[j + 1]
        maskiert = bool(toks) and toks[-1] == "\\"
        if not (maskiert or (ops_n and set(ops_n) <= _KLAMMERN)):
            break
        toks += list(ops_n) + list(seg_n)
        j += 1
    return toks, j


def _find_startpfade(toks):
    """Startpfade VOR dem ersten Ausdruck (-type/-name/(/!/...); Muster sind keine Pfade."""
    start = 0
    while start < len(toks) and toks[start] in ("-H", "-L", "-P", "--"):
        start += 1
    pfade = []
    for token in toks[start:]:
        if token.startswith("-") or token in ("(", "!", ")", "\\", ","):
            break
        pfade.append(token)
    return pfade


def _find_aktion_grund(toks, pfade, cwd, depth):
    """find mit Aktion -> wie Inhaltssuche im Baum (inkl. Schreib-Reichweite); Befehl hinter
    -exec/-ok voll pruefen; Ausgabedatei von -fprint*/-fls gegen den Hauptordner."""
    aktion = next((t for t in toks if t in _FIND_AKTIONEN), None)
    if aktion is None:
        return None
    for k, t in enumerate(toks):
        if t in _FIND_AUSFUEHREN:
            innen = []
            for u in toks[k + 1:]:
                if u in _FIND_EXEC_ENDE:
                    break
                innen.append(u)
            if not innen:
                return ("Shell-find '%s' ohne Befehl -> nicht bestimmbar, blockiert "
                        "(fail-closed)." % t)
            grund = _shell_urteil(_zusammen(innen), cwd, depth + 1)
            if grund:
                return "Shell-find '%s' fuehrt aus: %s" % (t, grund)
        if t in _FIND_DATEI_AUSGABE:
            if k + 1 >= len(toks):
                return ("Shell-find '%s' ohne Ausgabedatei -> nicht bestimmbar, blockiert "
                        "(fail-closed)." % t)
            if _schreibziel(toks[k + 1], cwd):
                return ("Shell-find '%s' schreibt nach '%s' (Hauptordner) "
                        "-> blockiert." % (t, toks[k + 1]))
    for p in pfade:
        grund = _baum_grund(p, cwd, "Shell-find mit Aktion '%s'" % aktion)
        if grund:
            return grund
    return None


def _shell_find_aktion(command, cwd, _depth=0):
    """Shell-`find` mit Aktion (-exec/-delete/-fprint ...) wird auf Hauptordner-Reichweite geprueft.
    Der Programmname wird normalisiert (`find.exe`, Pfad davor), Huellen (env, sudo, xargs, nice,
    time ...) und Nested-Shells (bash/sh -c, cmd /c, powershell/pwsh -c|-Command) werden
    aufgeloest. Inhaltssuchen und Aufzaehl-Pipelines prueft der Adapter nicht mehr (E1A)."""
    secret = _KERN["secret"]
    if _depth > 3:
        return "Shell-Verschachtelung tiefer als 3 -> nicht geprueft, blockiert (fail-closed)."
    try:
        segmente = _segmente(command)
    except Exception:  # noqa: BLE001
        segmente = None
    if segmente is None:
        return "Shell-Befehl nicht tokenisierbar -> nicht geprueft, blockiert (fail-closed)."
    find_bis = -1       # Segmente bis hierher gehoeren zum Ausdruck eines find-Aufrufs
    for idx, (_ops, seg) in enumerate(segmente):
        if idx <= find_bis:
            continue
        prog, rest, _huellen = _befehl_aufloesen(seg)
        if prog is None:
            continue
        if prog == "<env-split>":
            grund = _shell_find_aktion(rest[0], cwd, _depth + 1)
            if grund:
                return grund
            continue
        if prog in secret.SHELL_INTERPRETERS:
            familie_ps = prog in _PS_FAMILIE
            gefunden = False
            for j, arg in enumerate(rest):
                lo = arg.lower()
                if familie_ps and (lo in _PS_ENCODED or lo in _PS_DATEI):
                    return ("Shell '%s' mit %s (kodierter Befehl bzw. Skriptdatei) -> Inhalt "
                            "nicht pruefbar, blockiert (fail-closed)." % (prog, arg))
                if secret._is_cmd_flag(arg, prog) and j + 1 < len(rest):
                    gefunden = True
                    grund = _shell_find_aktion(" ".join(rest[j + 1:]), cwd, _depth + 1)
                    if grund:
                        return grund
            if familie_ps and not gefunden:
                rest2 = [t for t in rest if not t.startswith("-")]
                if rest2:
                    grund = _shell_find_aktion(" ".join(rest2), cwd, _depth + 1)
                    if grund:
                        return grund
            continue
        if prog == "find":
            # nur die Startpfade VOR dem ersten Ausdruck (-type/-name/...) sind Suchwurzeln
            ausdruck, ende = _find_ausdruck(segmente, idx)
            find_bis = max(find_bis, ende)
            pfade = _find_startpfade(ausdruck) or ["."]  # find ohne Pfad = Arbeitsordner
            grund = _find_aktion_grund(ausdruck, pfade, cwd, _depth)
            if grund:
                return grund
    return None


def _shell_urteil(command, cwd, _depth=0, shell="bash"):
    """Voller Shell-Pruefsatz (Hauptordner, Stash, Namens-Ende, find, Verwerfen), fail-closed.
    Returns Grund|None. Auch fuer den Befehl hinter `find -exec` (R1)."""
    try:
        # Hauptordner am Shell-Kanal: derselbe Pruef-Kern wie der Claude-Hook (SYS-SPERRABRISS-01 E4).
        urteil = _KERN["mainfolder"].pruefe_shell(command, cwd)
    except Exception as exc:  # noqa: BLE001
        return ("Hauptordner-Shell-Pruefung fehlgeschlagen (%s) - blockiert (fail-closed)."
                % type(exc).__name__)
    if urteil.blockiert:
        return urteil.grund
    try:
        if _KERN["uses_git_stash"](command):
            return ("Shell-Befehl wuerde eine Git-Stash-Operation ausfuehren -> "
                    "blockiert (refs/stash ist repo-weit geteilt; kein git stash "
                    "in keiner Form).")
    except Exception as exc:  # noqa: BLE001
        return ("Stash-Pruefung fehlgeschlagen (%s) - blockiert (fail-closed)."
                % type(exc).__name__)
    try:
        grund = _KERN["beendet_nach_namen"](command)
        if grund:
            return grund
    except Exception as exc:  # noqa: BLE001 - jeder Kernfehler blockiert
        return ("Prozess-Ende-Pruefung fehlgeschlagen (%s) - blockiert (fail-closed)."
                % type(exc).__name__)
    try:
        grund = _shell_find_aktion(command, cwd, _depth=_depth)
        if grund:
            return grund
    except Exception as exc:  # noqa: BLE001
        return ("Shell-find-Pruefung fehlgeschlagen (%s) - blockiert (fail-closed)."
                % type(exc).__name__)
    lower = command.lower()
    # find -exec hat keinen bestimmbaren Arbeitsordner: nur den ganzen Befehl
    # an den Verwerfen-Kern geben, nie den herausgeloesten inneren Befehl.
    if _depth == 0 and "git" in lower and any(verb in lower for verb in (
        "reset", "clean", "checkout", "switch", "restore", "worktree",
    )):
        try:
            from checks.git_verwerfen import verwerfen_grund
            return verwerfen_grund(command, cwd, shell)
        except Exception as exc:  # noqa: BLE001 - Pi hat keinen zweiten Kanal.
            return (f"Verwerfen-Pruefung fehlgeschlagen ({type(exc).__name__}) "
                    "- blockiert (fail-closed).")
    return None


# ---------------------------------------------------------------------------
# Begrenztes Papierprofil: nur der Adapter setzt diese Kind-Umgebung.
# Ohne Variable bleibt der bisherige Gate-Vertrag unveraendert.
# ---------------------------------------------------------------------------
def papier_lese_grund(pfad, cwd, allowlist):
    """Dateien exakt, stand-Verzeichnisse rekursiv; nur Metadaten, fail-closed.

    Reale Ziele vergleichen (auch Junctions/Symlinks und ..), unter Windows
    normcase verwenden. Ein gleichnamiger Nachbarordner ist kein Nachfahre.
    """
    try:
        grenzen = json.loads(allowlist)
        if (not isinstance(grenzen, dict) or set(grenzen) != {"files", "directories"}
                or not isinstance(grenzen["files"], list) or not grenzen["files"]
                or not isinstance(grenzen["directories"], list)):
            raise ValueError("ungueltige Allowlist")

        def real(wert):
            if not isinstance(wert, str) or not wert or "\x00" in wert:
                raise ValueError("ungueltiger Pfad")
            wert = _pfad_nach_windows(wert)
            if os.name == "nt":
                # ADS und Device-Namensraeume sind keine Papierpfade.
                if wert.startswith(("\\\\?\\", "\\\\.\\")) or ":" in os.path.splitdrive(wert)[1]:
                    raise ValueError("Device-/Stream-Pfad")
            wert = wert if os.path.isabs(wert) else os.path.join(cwd or os.getcwd(), wert)
            return os.path.normcase(os.path.realpath(wert, strict=True))

        ziel = real(pfad)
        dateien = [real(p) for p in grenzen["files"]]
        ordner = [real(p) for p in grenzen["directories"]]
        if not os.path.isfile(ziel):
            raise ValueError("kein lesbares Dateiziel")
        if ziel in dateien:
            return None
        for grenze in ordner:
            if not os.path.isdir(grenze):
                raise ValueError("stand ist kein Verzeichnis")
            try:
                if os.path.commonpath([ziel, grenze]) == grenze:
                    return None
            except ValueError:  # verschiedene Laufwerke -> ausserhalb
                continue
        return "Pi-Papier-Lesegrenze: Pfad '%s' ausserhalb der Allowlist -> blockiert." % pfad
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        return "Pi-Papier-Lesegrenze: Allowlist/Ziel nicht pruefbar (%s) -> blockiert (fail-closed)." % type(exc).__name__


# ---------------------------------------------------------------------------
# Urteil
# ---------------------------------------------------------------------------
def pruefe(tool, args, cwd):
    """Reines Urteil (fuer Trockentest/Fehlerfall-Proben direkt aufrufbar).
    Returns (erlaubt: bool, grund: str|None)."""
    if _KERN_FEHLER:
        return False, ("KS-Pi-Gate: %s -> Aktion NICHT geprueft, blockiert (fail-closed)."
                       % _KERN_FEHLER)
    if not isinstance(args, dict):
        args = {}

    if tool == "write":
        pfad = _datei_pfad(args)
        if not isinstance(pfad, str) or not pfad:
            return False, "write ohne 'path' - Ziel unbestimmbar, blockiert (fail-closed)."
        inhalt = args.get("content")
        if not isinstance(inhalt, str):
            return False, "write ohne 'content' - Zielinhalt unbestimmbar, blockiert (fail-closed)."
        return _mainfolder_urteil(pfad, cwd, "write")

    if tool == "edit":
        pfad = _datei_pfad(args)
        if not isinstance(pfad, str) or not pfad:
            return False, "edit ohne 'path' - Ziel unbestimmbar, blockiert (fail-closed)."
        edits = args.get("edits") if isinstance(args.get("edits"), list) else None
        if not edits:
            return False, "edit ohne 'edits'-Eintraege - Zielinhalt unbestimmbar, blockiert (fail-closed)."
        return _mainfolder_urteil(pfad, cwd, "edit")

    if tool in ("bash", "powershell"):
        command = args.get("command")
        if not isinstance(command, str) or not command.strip():
            return False, "Shell-Aufruf ohne 'command' - Ziel unbestimmbar, blockiert (fail-closed)."
        try:
            grund = _shell_secret_grund(command, cwd)
        except Exception as exc:  # noqa: BLE001 - wie read: nie ungeprueft durchlassen
            return False, ("Geheimnis-Klassifikation (Shell) fehlgeschlagen (%s) - blockiert "
                           "(fail-closed, P0)." % type(exc).__name__)
        if grund:
            return False, grund
        grund = _shell_urteil(command, cwd, shell=tool)
        if grund:
            return False, grund
        return True, None

    if tool == "read":
        pfad = _datei_pfad(args)
        if not isinstance(pfad, str) or not pfad:
            return False, "read ohne 'path'-Feld - Ziel unbestimmbar, blockiert (fail-closed)."
        if "KS_PI_READ_ALLOWLIST" in os.environ:
            grund = papier_lese_grund(pfad, cwd, os.environ["KS_PI_READ_ALLOWLIST"])
            if grund:
                return False, grund
        try:
            treffer = _secret_treffer(pfad, cwd)
        except Exception as exc:  # noqa: BLE001
            return False, ("Geheimnis-Klassifikation (read) fehlgeschlagen (%s) - blockiert "
                           "(fail-closed, P0)." % type(exc).__name__)
        if treffer:
            return False, ("Lesen von '%s' ist geblockt (Geheimnisschutz, checks.secret nach "
                           "deny_policy.json). Keine Geheimnisse lesen/kopieren (P0)." % pfad)
        return True, None

    return True, None


def _mainfolder_urteil(pfad, cwd, was):
    """Hauptordner-Prüfung (Stufe 1 + fremde Set-Arbeitskopie) ueber den einen Pruef-Kern.
    Pi hat keinen zweiten Kanal -> jeder Ausfall blockt (fail-closed)."""
    try:
        urteil = _KERN["mainfolder"].pruefe_edit(pfad, cwd)
    except Exception as exc:  # noqa: BLE001
        return False, ("Hauptordner-Pruefung (%s) fehlgeschlagen (%s) - blockiert "
                       "(fail-closed)." % (was, type(exc).__name__))
    if urteil.blockiert:
        return False, urteil.grund
    return True, None


def _urteil_schreiben(erlaubt, grund):
    try:
        sys.stdout.write(json.dumps({"erlaubt": bool(erlaubt),
                                     "grund": (grund if not erlaubt else None)}) + "\n")
    except Exception:  # noqa: BLE001
        pass
    if not erlaubt:
        sys.stderr.write("KS-Pi-Gate (dieselben Kern-Muster wie am OC-Kanal): "
                         + (grund or "blockiert") + "\n")
        return 2
    return 0


def main():
    try:
        # Hook-JSON ist UTF-8; sys.stdin.read() nutzt unter Windows cp1252 und verfaelscht Nicht-ASCII (#2477). Bytes selbst dekodieren.
        roh = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(roh) if roh.strip() else {}
    except Exception:  # noqa: BLE001
        return _urteil_schreiben(False, "Payload nicht lesbar - Aktion wurde nicht geprueft, "
                                        "blockiert (fail-closed).")
    if not isinstance(payload, dict):
        return _urteil_schreiben(False, "Payload kein Objekt - blockiert (fail-closed).")
    tool = str(payload.get("tool") or "").strip().lower()
    args = payload.get("args") if isinstance(payload.get("args"), dict) else {}
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    try:
        erlaubt, grund = pruefe(tool, args, cwd)
    except Exception as exc:  # noqa: BLE001 - letzte Reissleine: nie still durchlassen
        erlaubt, grund = False, ("Adapter-Urteil fehlgeschlagen (%s) - blockiert (fail-closed)."
                                 % type(exc).__name__)
    return _urteil_schreiben(erlaubt, grund)


if __name__ == "__main__":
    sys.exit(main())
