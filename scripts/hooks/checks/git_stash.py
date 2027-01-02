#!/usr/bin/env python3
"""W-Disz-StashGuard-1 - Erkennungs-Kern fuer `git stash` (Shell-Kanal).

Hintergrund (2026-07-19, echter Vorfall): `git stash` legt Aenderungen in EINEM
Ref-Stapel (`refs/stash`) ab, der von ALLEN Git-Worktrees dieses Repos GETEILT wird
(nicht pro Worktree isoliert). Drei parallele Baustellen kollidierten dadurch am
selben Tag - eine (Set-B) verlor unwiederbringlich mehrere Stunden Bau-Arbeit. Eine
reine Text-Warnung hatte das bereits im Mai nicht verhindert (siehe Bauplan). Dieser
Kern ist der Erkennungs-Baustein fuer den technischen Riegel: `uses_git_stash(command)`
erkennt jede Form eines Stash-SCHREIB-Aufrufs (push/save/pop/apply/drop/clear/branch/
create/store/export/import bzw. Subcommand-loser Default = push-Alias), laesst
Lese-/Hilfe-Zugriffe (`list`, `show`, `-h`/`--help`) ausdruecklich durch.

1:1-Architektur-Vorbild: checks/secret.py (Tokenisierung via shlex, Wrapper-/
Interpreter-Durchschau, `evaluate()`-Reason-Wrapper). Die Grundbausteine
(`OPERATORS`, `WRAPPERS`, `SHELL_INTERPRETERS`, `_is_cmd_flag`, `_ASSIGN`) werden von
dort IMPORTIERT statt kopiert (Ein-Werkzeug-Prinzip). `_split` (Tokenizer) wird
DAGEGEN lokal neu implementiert - Grund: Codex-Gegencheck Fund 1 (s.u.), secret.py
selbst wird bewusst NICHT angefasst (geteilte Datei, Fix dort ausserhalb dieser Welle).

Abweichungen vom Vorbild (Codex-Pre-Auflagen, 2026-07-19, Verdikt STOP, 10 Punkte):

  2. Wrapper-Options-Arity: secret.py ueberspringt bei Wrappern blind jede Option
     (`-x`) und jeden numerischen Wert - das reisst bei einer wertragenden Option mit
     nicht-numerischem Wert (`sudo -u root ...`, `env -u FOO ...`): der Wert wuerde
     faelschlich als Kommando gelesen. `WRAPPER_OPT_ARITY` schliesst diese Luecke
     GEZIELT fuer `sudo` und `env` (die vom Bauplan geforderten Faelle). `env -S`/
     `--split-string` geht noch weiter: der Wert IST ein auszufuehrendes
     Sub-Kommando, nicht nur ein zu ueberspringender Options-Wert -> wird rekursiv
     erneut durch `uses_git_stash` geschickt (Codex-Gegencheck Fund 3, s.u.). Alle
     anderen WRAPPERS (xargs/nice/ionice/time/nohup/command/stdbuf/timeout/setsid/
     taskset/chrt/doas) bleiben auf der alten Heuristik (Flag oder Zahl ueberspringen)
     - dokumentierte, bewusste Guardrail-Grenze (z.B. `xargs -I {} git stash` mit
     nicht-numerischem `{}`-Wert nach `-I` ist NICHT abgedeckt).
  3. Git-Globaloptionen: `git -C <pfad> stash ...` / `git --git-dir=<pfad> stash ...`
     werden VOR der Subcommand-Suche explizit uebersprungen (mit Wertigkeit) -
     sonst Bypass (`-C /pfad` verschluckt das echte Subcommand) UND Fehlalarm
     (`git -C stash status` haette ohne Wert-Skip "stash" faelschlich als
     Subcommand gelesen).
  6. Kommando-/Argument-Trennung: nach einem ANDEREN Git-Subcommand (`git show
     refs/stash`, `git log --grep=stash`, `git config alias.x stash`) wird ein
     spaeteres Wort "stash" NICHT erneut als Stash-Aufruf gewertet - das Segment
     wird nach der ersten Subcommand-Entscheidung nicht zurueckgesetzt.
  7. Alias-Aufloesung ist NICHT unterstuetzt (dokumentierte Luecke, kein stiller
     Bypass-Fix): `git -c alias.x=stash x` definiert einen Alias und ruft ihn im
     selben Atemzug auf - dieser Kern kann `-c`-Definitionen nicht mit spaeter
     aufgerufenen Custom-Subcommands verknuepfen und liefert dafuer bewusst False
     (durchlassen). $(...)-Command-Substitution ist dagegen ABGEDECKT, weil "(" laut
     Tokenizer bereits ein eigenes Kommando-Segment eroeffnet (kein Sonderfall
     noetig). `eval ...` und PowerShell `Invoke-Expression`/`iex ...` sind
     zusaetzlich zum Vorbild abgedeckt (EVAL_LIKE-Rekursion, s.u.).

CODEX-GEGENCHECK 2. RUNDE (2026-07-19, gegen Commit 4a51f05a) - 5 geschlossene
Bypass-Luecken, hier dauerhaft dokumentiert (nicht nur im Commit-Text):

  1. Mehrzeilige Befehle ("echo ok\\ngit stash"): `shlex` behandelt `\\n` per
     Default als reines Whitespace und verschluckt es VOR jeder Tokenisierung -
     der schon vorhandene `OPERATORS`-Eintrag "\\n" wurde dadurch nie produziert.
     Fix: lokales `_split` registriert "\\n" als eigenes `punctuation_chars`-Zeichen
     UND entfernt es aus `lex.whitespace`, damit es als eigener Token/Operator
     erscheint (identisch zu ";"). Quotierte mehrzeilige Strings bleiben intakt
     (shlex' Quote-Tracking hat Vorrang vor punctuation_chars).
  2. Vorangestellte Shell-Umleitung ("`>/tmp/out git stash`", "`<input git stash`"):
     der Haupt-Loop kannte nur Wrapper/Operatoren, nicht Redirect-Tokens - ">" bzw.
     dessen Ziel-Token wurden faelschlich als Kommandowort gelesen, das echte "git"
     danach nie geprueft. Fix: `REDIRECT_TOKENS` werden VOR jeder expect_cmd-Logik
     erkannt und uebersprungen (Operator + sein Ziel-Token), OHNE `expect_cmd`
     zurueckzusetzen - das naechste echte Wort bleibt Kandidat fuer das Kommando.
  3. `env -S`/`--split-string` ("env -S 'git stash'"): stand in `WRAPPER_OPT_ARITY`,
     wurde aber nur als Wert VERWORFEN statt rekursiv geprueft - `-S`/`--split-string`
     ist bei `env` ein STARTER fuer ein neues Shell-Kommando, kein harmloser
     Optionswert. Fix: `env`+`-S`/`--split-string` ist jetzt ein eigener
     "value-flag-recurse"/"attached-recurse"-Pfad, der den Wert erneut durch
     `uses_git_stash` schickt. Die angehaengte Form (`--split-string='...'`) noetigt
     zusaetzlich eine gezielte Vor-Normalisierung (`_ENV_SPLIT_ATTACHED_RE`), weil
     `shlex` (posix=False) ein Anfuehrungszeichen MITTEN im Token nicht als
     Quote-Start erkennt - das "=" wird dafuer durch ein Leerzeichen ersetzt (aus
     `--split-string='x'` wird `--split-string 'x'`, danach greift der normale
     value-flag-recurse-Pfad). Nur fuer exakt `-S=`/`--split-string=` aktiv, kein
     breiter Eingriff in andere `=`-Optionen.
  4. Interpreterdurchstieg zu flach ("cmd /c git stash", "pwsh -Command git stash",
     "eval git stash" - jeweils UNQUOTIERT): der alte Code nahm nach dem
     Interpreter-Flag genau EIN Folge-Token als Sub-Befehl. Bei quotierten Formen
     ("bash -lc \"git stash\"") ist das ausreichend (ein Token durch die
     Quote-Klammer), bei unquotierten Formen zerfallen "git" und "stash" aber in
     ZWEI separate Tokens, von denen nur "git" prueft wurde - "stash" blieb
     unbeachtet, `uses_git_stash("git")` liefert False. Fix: `_join_segment`
     verbindet ALLE Folge-Tokens bis zum naechsten OPERATOR (oder Listenende) zu
     einem rekonstruierten String, bevor rekursiv geprueft wird - deckt sowohl die
     quotierte (ein Token, Join ist ein No-Op) als auch die unquotierte Form ab.
     Restgrenze (ehrlich benannt, nicht geschlossen): `bash -c` nimmt in echter
     POSIX-Semantik nur EIN Wort als Skript (weitere Worte werden zu $0/$1/...),
     waehrend `cmd /c`/`pwsh -Command` den GESAMTEN Rest als Skript lesen - dieser
     Kern behandelt beide Faelle gleich (alles bis zum Operator), was fuer `bash -c`
     technisch ueber-inklusiv, aber NIE unter-inklusiv ist (Bias: lieber ein
     harmloses False-Positive-Risiko als eine uebersehene Stash-Ausfuehrung).

CODEX-GEGENCHECK 3. RUNDE (2026-07-19, gegen Commit 4d565f27) - Hans-bestaetigte
Entscheidung: NUR die 2 echten Fehlalarm-Bugs (blockieren faelschlich legitime
Arbeit) technisch geschlossen. Die restlichen 5 Funde sind bewusst NICHT
geschlossen - gleiche "Guardrail, kein Tresor"-Haltung wie checks/secret.py: der
Riegel soll VERSEHENTLICHES `git stash` verhindern, nicht gezielte Umgehung
abwehren. Alle 5 sind Bypass-Risiken (unter-inklusiv), keine Fehlalarme.

  GESCHLOSSEN (Fehlalarm-Bugs):
  1. Heredoc-Fehlalarm: Text-INHALT eines Heredocs (`cat <<'EOF'` ... Text der
     zufaellig "git stash" enthaelt ... `EOF`) wurde als Befehl geprueft und
     blockiert, obwohl es reiner, NICHT ausgefuehrter Text ist (z.B. haette ein
     Bau-Helfer nie wieder eine Datei mit dem Beispieltext "git stash" schreiben
     koennen - genau diese Bauplan-Doku waere betroffen gewesen). Fix:
     `_strip_heredoc_bodies()` erkennt "<<"/"<<-" + Delimiter-Token VOR der
     Kommando-Erkennung und entfernt den kompletten Koerper (inkl. der
     schliessenden Delimiter-Zeile) aus der Token-Liste, bevor irgendeine
     Stash-Pruefung laeuft - zustandsbehaftet (verfolgt die offene Delimiter-Liste
     zeilenweise), nicht blind weiterlesend. Ein ECHTER `git stash`-Aufruf NACH
     einem abgeschlossenen Heredoc bleibt weiterhin erkannt (eigener Test).
  2. `_join_segment()` zerstoerte Anfuehrungszeichen-Grenzen bei POSIX-Shells:
     `bash -c 'exit 17' '; git stash'` - das zweite Argument ist bei echter
     Bash-Ausfuehrung NUR `$0` (Skriptname fuer Fehlermeldungen, wird nie
     ausgefuehrt), wurde aber vom pauschalen "alles bis zum Operator"-Join
     faelschlich mit ins gepruefte Kommando gezogen. Fix: `POSIX_SHELL_SINGLE_ARG`
     (bash/sh/zsh/dash/ash/ksh/fish) nimmt nur noch das EINE Folge-Token nach
     `-c`/`-lc`/... (echte POSIX-Semantik: `-c` verbraucht genau EIN Argument,
     alles danach sind $0/$1/...-Positionsparameter). `WINDOWS_SHELL_JOIN_REST`
     (cmd/cmd.exe, pwsh/powershell) behaelt den Fund-4-Join bei - dort liest die
     REALE Windows-Semantik tatsaechlich den gesamten Rest als eine Kommandozeile.
     Nebeneffekt (korrekt, kein neuer Bug): das 2.-Runde-Testbeispiel
     "bash -c git stash pop" (unquotiert) wird jetzt korrekt als NICHT blockiert
     bewertet - echte Bash wuerde hier nur "git" (ohne Argumente) als Skript
     ausfuehren, "stash"/"pop" werden zu $0/$1 und nie interpretiert.

  DOKUMENTIERT, NICHT GESCHLOSSEN (akzeptierte Bypass-Grenzen):
  3. Redirect DIREKT im Git-Aufruf (`git >/dev/null stash`): `_git_stash_verdict()`
     kennt keine Redirect-Tokens INNERHALB der Git-Argumentliste (nur der
     aeussere Loop kennt `REDIRECT_TOKENS`, s. Fund 2/2. Runde) - ein ">"
     zwischen "git" und "stash" wird faelschlich als (unbekanntes) Subcommand
     gelesen -> `False` (durchlassen), obwohl "stash" danach real ausgefuehrt
     wuerde. Akzeptierter Bypass.
  4. Unvollstaendige Redirect-Token-Liste: `REDIRECT_TOKENS` deckt `<`, `<<`
     (Heredoc, s.o.), `>`, `>>`, `>|`, `&>`, `&>>` ab - NICHT `<<<` (Herestring),
     `<>`, `<&`, `>&` (Deskriptor-Duplikation). Vor dem Kommandowort verwendet
     bleiben diese unerkannt Bypass-Kandidaten wie der urspruengliche Fund 2.
  5. `env -S'git stash'` OHNE `=`-Trenner (GNU-env-Kurzform, Option+Wert direkt
     aneinander ohne Leerzeichen/Gleichheitszeichen): `_ENV_SPLIT_ATTACHED_RE`
     erkennt nur die `=`-Form (`-S=`/`--split-string=`). Die getoken-lose
     Kurzform wird nicht erkannt -> Wert landet als Teil des Options-Tokens und
     wird nicht rekursiv geprueft.
  6. Backslash-Zeilenfortsetzung (`echo` + Backslash + Zeilenumbruch + `git
     stash`): in
     echter POSIX-Semantik ist das EINE logische Zeile ("echo git stash" -
     reiner Text-Print, "git"/"stash" sind Argumente von `echo`, keine
     Ausfuehrung). Dieser Kern behandelt den Zeilenumbruch trotz Backslash als
     Trenner (Fund 1/2. Runde kennt keine Escape-Ausnahme) -> zwei Segmente,
     das zweite ("git stash") wird eigenstaendig geprueft und BLOCKIERT. Bewusst
     akzeptierter Fehler-Bias: fuehrt zu Ueber- statt Unter-Erkennung (ein
     seltener False-Positive ist tolerierbar, eine uebersehene Stash-Ausfuehrung
     nicht).
  7. Rekursionstiefe (`eval eval eval eval git stash` bei Tiefe 4 nicht mehr
     geprueft, `_depth > 3`) + potenziell quadratische Laufzeit bei sehr vielen
     Interpreter-/Wrapper-Flags in einem Kommando: geerbte, bewusste
     Guardrail-Grenze (identisch zu `checks/secret.py`s Rekursions-Deckel) -
     kein neuer Fund, keine neue Entscheidung noetig.

FAILURE-POLICY-HINWEIS (bleibt Sache des Adapters, wie bei secret.py): dieser Kern
wirft nicht (unbalancierte Quotes -> `_split` liefert None -> False); die
exit-0-bei-Exception-Garantie liegt in der Hook-main() von stash_block.py.
"""
import re
import shlex

from .secret import (  # noqa: F401 - Ein-Werkzeug-Prinzip: geteilte Grundbausteine
    _ASSIGN,
    _is_cmd_flag,
    OPERATORS,
    SHELL_INTERPRETERS,
    WRAPPERS,
)

GIT_BASENAMES = frozenset({"git", "git.exe"})

# Stash-Subcommands, die den geteilten Ref-Stapel SCHREIBEND veraendern -> blockiert.
# "push"/"save" fehlend (Subcommand-los) zaehlt ebenfalls als push-Alias -> blockiert.
STASH_WRITE_SUBCOMMANDS = frozenset({
    "push", "save", "pop", "apply", "drop", "clear",
    "branch", "create", "store", "export", "import",
})
# Reine Stash-Diagnose bleibt erlaubt (Codex-Auflage 4).
STASH_READ_SUBCOMMANDS = frozenset({"list", "show"})
STASH_HELP_FLAGS = frozenset({"-h", "--help"})

# Git-Globaloptionen VOR dem Subcommand mit eigenem Wert-Token (Codex-Auflage 3).
GIT_GLOBAL_OPTS_WITH_VALUE = frozenset({
    "-C", "-c", "--git-dir", "--work-tree", "--namespace",
    "--super-prefix", "--config-env", "--exec-path", "--attr-source",
})
# Git-Globaloptionen ohne eigenes Wert-Token (reine Flags).
GIT_GLOBAL_OPTS_NO_VALUE = frozenset({
    "-p", "-P", "--paginate", "--no-pager", "--bare", "--no-replace-objects",
    "--literal-pathspecs", "--glob-pathspecs", "--noglob-pathspecs",
    "--icase-pathspecs", "--no-optional-locks", "--no-advice", "--no-lazy-fetch",
    "-v", "--version", "--html-path", "--man-path", "--info-path",
})
# -h/--help VOR dem Subcommand ("git --help stash") ist ein Hilfe-Aufruf, fuehrt
# "stash" NIE aus - eigener Fruehzeit-Check, s.u.
GIT_HELP_FLAGS = frozenset({"-h", "--help"})

# Wrapper-Optionen mit eigenem Wert-Token (Codex-Auflage 2). "env" bekommt zwei
# Sonder-Optionen (-S/--split-string), deren Wert ein SUB-KOMMANDO ist, kein
# harmloser Options-Wert (Codex-Gegencheck Fund 3) - s. ENV_RECURSE_OPTS unten.
WRAPPER_OPT_ARITY = {
    "sudo": frozenset({
        "-u", "--user", "-g", "--group", "-h", "--host", "-p", "--prompt",
        "-C", "--close-from", "-R", "--chroot", "-r", "--role", "-t", "--type",
        "-T", "--command-timeout", "-U", "--other-user",
    }),
    "env": frozenset({"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}),
}
# Teilmenge von WRAPPER_OPT_ARITY["env"], deren Wert REKURSIV geprueft wird statt
# nur uebersprungen zu werden (Codex-Gegencheck Fund 3).
ENV_RECURSE_OPTS = frozenset({"-S", "--split-string"})
# Vor-Normalisierung fuer die ANGEHAENGTE Form ("--split-string='git stash pop'"):
# shlex (posix=False) erkennt ein Anfuehrungszeichen MITTEN im Token nicht als
# Quote-Start, das "=" wird deshalb gezielt durch ein Leerzeichen ersetzt, bevor
# tokenisiert wird ("--split-string='x'" -> "--split-string 'x'"). Nur fuer exakt
# diese zwei Optionsnamen aktiv - kein genereller Eingriff in andere "="-Optionen.
_ENV_SPLIT_ATTACHED_RE = re.compile(r"(?:(?<=\s)|^)(--split-string|-S)=(['\"])")

# Eval-artige Kommandos: ihr Rest-String ist ein kompletter Sub-Befehl, ohne dass
# ein -c/-Command-Flag noetig ist (Codex-Auflage 7). Diese nehmen (wie echtes Bash
# `eval`) ALLE Folge-Woerter als EIN zu verbindendes Kommando (_join_segment).
EVAL_LIKE = frozenset({"eval", "invoke-expression", "iex"})

# Codex-Gegencheck 3. Runde Fund 2: POSIX-Shells verbrauchen bei `-c`/`-lc`/...
# laut Spezifikation NUR EIN Folge-Argument als Skript - alles danach sind reine
# Positionsparameter ($0/$1/...), die NIE ausgefuehrt werden. Windows-Interpreter
# lesen dagegen (reale Semantik) den GESAMTEN Rest als eine Kommandozeile - fuer
# die bleibt der Fund-4-Join (2. Runde) korrekt.
POSIX_SHELL_SINGLE_ARG = frozenset({"bash", "sh", "zsh", "dash", "ash", "ksh", "fish"})
WINDOWS_SHELL_JOIN_REST = frozenset({
    "pwsh", "powershell", "pwsh.exe", "powershell.exe", "cmd", "cmd.exe",
})

# Shell-Umleitungen: Operator + EIN Ziel-Token werden ueberall im Kommando
# uebersprungen, OHNE die Kommandowort-Suche zu stoeren (Codex-Gegencheck Fund 2).
# "<<" (Heredoc) hat als naechstes Token einen Delimiter statt einer Datei - gleiche
# Behandlung (ueberspringen), der Heredoc-Koerper selbst ist ausserhalb des Scopes.
REDIRECT_TOKENS = frozenset({"<", "<<", ">", ">>", ">|", "&>", "&>>"})


def _basename(token):
    """Letztes Pfad-Segment; behandelt / und \\ als Trenner (1:1 secret.py)."""
    t = token.replace("\\", "/").rstrip("/")
    if not t:
        return ""
    return t.rsplit("/", 1)[-1]


def _split(command):
    """Operator-/quote-bewusste Tokenisierung; Backslash bleibt (Windows-Pfade).

    ABWEICHUNG von checks/secret.py:_split (Codex-Gegencheck Fund 1): das Vorbild
    laesst Zeilenumbrueche als reines shlex-Whitespace verschwinden - ein
    mehrzeiliger Befehl wie "echo ok\\ngit stash" tokenisiert dort OHNE
    Befehls-Trenner, der laengst vorhandene OPERATORS-Eintrag "\\n" wird nie
    produziert (stiller Bypass). Hier wird "\\n" EXPLIZIT aus `lex.whitespace`
    entfernt und stattdessen als `punctuation_chars`-Zeichen registriert, damit es
    als eigener Operator-Token erscheint - identisch zum Verhalten von ";".
    (secret.py selbst wird bewusst NICHT angefasst - geteilte Datei, Fix dort ist
    ausserhalb dieser Welle.)
    """
    try:
        lex = shlex.shlex(command, posix=False, punctuation_chars="();<>|&\n")
        lex.whitespace_split = True
        lex.whitespace = lex.whitespace.replace("\n", "")
        toks = list(lex)
    except ValueError:
        return None  # unbalancierte Quotes -> Aufrufer faellt fail-open
    out = []
    for t in toks:
        if t == "\n":
            out.append(t)  # Operator-Token NICHT durch strip() verlieren
            continue
        t = t.strip()
        if len(t) >= 2 and t[0] in "\"'" and t[-1] == t[0]:
            t = t[1:-1]  # umschliessende Quotes weg (posix=False laesst sie stehen)
        if t:
            out.append(t)
    return out


def _join_segment(tokens):
    """Verbindet Tokens bis zum naechsten OPERATOR (oder Listenende) zu einem
    rekonstruierten Kommando-String - fuer unquotierte Interpreter-/Eval-Reste
    (Codex-Gegencheck Fund 4: ein einzelnes Folge-Token reicht nicht, "cmd /c git
    stash" und "eval git stash" sind sonst zwei separate, je harmlos wirkende
    Tokens)."""
    out = []
    for t in tokens:
        if t in OPERATORS:
            break
        out.append(t)
    return " ".join(out)


def _strip_heredoc_bodies(tokens):
    """Entfernt Heredoc-Koerper (reiner, NICHT ausgefuehrter Text) aus der
    Token-Liste, BEVOR irgendeine Stash-Pruefung laeuft (Codex-Gegencheck 3.
    Runde, Fund 1 - Fehlalarm-Bug). Erkennt "<<"/"<<-" + Delimiter-Token; alles
    bis zur naechsten Zeile, die NUR aus dem Delimiter besteht, wird als Text
    verworfen (inkl. der Delimiter-Zeile selbst, ANALOG zur echten Shell: diese
    Zeile wird auch dort nicht ausgefuehrt). Zustandsbehaftet ueber eine
    Delimiter-Warteliste (mehrere Heredocs auf einer Zeile moeglich), nicht
    blind zeilenweise. Fehlt der schliessende Delimiter (unbalancierter/
    abgeschnittener Heredoc), wird der Rest ab dort verworfen - fail-open
    bezogen auf den GESAMT-Fund (kein Absturz, aber auch keine weitere Pruefung
    in einem kaputten Fragment; ein bewusst konservativer Rest-Verzicht, kein
    neuer Bypass, weil dieser Fall real nie ausfuehrbaren Code enthaelt)."""
    out = []
    i = 0
    n = len(tokens)
    pending_delims = []
    while i < n:
        tok = tokens[i]
        if tok == "\n" and pending_delims:
            out.append(tok)
            i += 1
            for delim in pending_delims:
                while i < n:
                    line_start = i
                    while i < n and tokens[i] != "\n":
                        i += 1
                    line_tokens = tokens[line_start:i]
                    if i < n:
                        i += 1  # das Zeilenende-Token selbst mitverbrauchen
                    if line_tokens == [delim]:
                        break  # Delimiter-Zeile gefunden - dieser Heredoc ist zuende
                    if i >= n:
                        break  # kein schliessender Delimiter - Rest verworfen
            pending_delims = []
            continue
        if tok in ("<<", "<<-") and i + 1 < n:
            delim = tokens[i + 1]
            out.append(tok)
            out.append(delim)
            pending_delims.append(delim)
            i += 2
            continue
        out.append(tok)
        i += 1
    return out


def _git_stash_verdict(tokens, start):
    """Ausgehend von tokens[start] == 'git'(-Basename): True, wenn dies ein
    Stash-SCHREIB-Aufruf ist. Ueberspringt Git-Globaloptionen samt Wertigkeit
    (Auflage 3) und trifft die Subcommand-Entscheidung EINMAL (Auflage 6)."""
    n = len(tokens)
    i = start + 1
    while i < n:
        tok = tokens[i]
        if tok in OPERATORS:
            return False  # Segment endet vor jedem Subcommand
        if tok in GIT_HELP_FLAGS:
            return False  # "git --help [stash]" fuehrt stash nicht aus
        if tok in GIT_GLOBAL_OPTS_WITH_VALUE or any(
            tok.startswith(opt + "=") for opt in GIT_GLOBAL_OPTS_WITH_VALUE
        ):
            i += 1 if "=" in tok else 2  # --opt=wert = 1 Token, "-C pfad" = 2
            continue
        if tok in GIT_GLOBAL_OPTS_NO_VALUE:
            i += 1
            continue
        if tok.startswith("-"):
            # Unbekannte Globaloption: defensiv als wertlose Flag behandeln und
            # weitersuchen statt vorschnell False zu liefern.
            i += 1
            continue
        sub = tok.lower()
        if sub != "stash":
            return False  # anderer Subcommand -> "stash" spaeter im Segment zaehlt nicht
        nxt = None
        if i + 1 < n and tokens[i + 1] not in OPERATORS:
            nxt = tokens[i + 1].lower()
        if nxt in STASH_HELP_FLAGS or nxt in STASH_READ_SUBCOMMANDS:
            return False
        # Subcommand-los (push-Alias), unbekanntes Wort oder explizites WRITE-Verb.
        return True
    return False  # "git" ohne jedes weitere Token


def _wrapper_opt_kind(wrapper, tok):
    """Klassifiziert tok waehrend des Wrapper-Options-Ueberspringens.
    'value-flag'         = Option verbraucht ein SEPARATES Folge-Token (verworfen),
    'value-flag-recurse'  = wie value-flag, aber das Folge-Token ist ein
                            AUSZUFUEHRENDES Sub-Kommando (env -S/--split-string),
    'attached'            = Option+Wert in einem Token (--unset=NAME, verworfen),
    'attached-recurse'    = wie attached, Wert-Teil ist ein Sub-Kommando,
    'flag'                = Option/Zahl ohne separates Wert-Token,
    None                  = tok ist KEINE Option mehr -> das echte Kommando."""
    if tok.isdigit():
        return "flag"  # alte Heuristik: numerischer Options-Wert (z.B. "nice -n 5")
    if not tok.startswith("-"):
        return None
    arity = WRAPPER_OPT_ARITY.get(wrapper)
    if not arity:
        return "flag"  # kein Arity-Wissen -> alte Heuristik (jede Option ueberspringen)
    name = tok.split("=", 1)[0]
    if name not in arity:
        return "flag"
    recurse = wrapper == "env" and name in ENV_RECURSE_OPTS
    if "=" in tok:
        return "attached-recurse" if recurse else "attached"
    return "value-flag-recurse" if recurse else "value-flag"


def uses_git_stash(command, _depth=0):
    """True, wenn der Shell-Befehl einen Stash-SCHREIB-Aufruf (repo-weit geteilter
    Ref-Stapel) enthaelt - direkt, per Wrapper (sudo/env/...), per verschachtelter
    Shell (bash -lc/pwsh -Command/cmd /c/...) oder per eval/Invoke-Expression."""
    if _depth > 3:
        return False  # Rekursions-Stop (Guardrail, wie secret.py)
    command = _ENV_SPLIT_ATTACHED_RE.sub(r"\1 \2", command)  # Fund 3 (2. Runde)
    tokens = _split(command)
    if not tokens:
        return False
    tokens = _strip_heredoc_bodies(tokens)  # Fund 1 (3. Runde) - Text, kein Befehl
    if not tokens:
        return False
    expect_cmd = True
    skip_opts = False
    wrapper = None
    pending_wrapper_value = False
    pending_wrapper_value_recurse = False
    pending_redirect_target = False
    for i, tok in enumerate(tokens):
        if pending_redirect_target:
            pending_redirect_target = False
            continue  # Ziel-Token einer Umleitung (Datei/Heredoc-Delimiter) weg
        if pending_wrapper_value:
            pending_wrapper_value = False
            continue  # Wert-Token einer Wrapper-Option (z.B. "root" nach "-u") weg
        if pending_wrapper_value_recurse:
            pending_wrapper_value_recurse = False
            if uses_git_stash(tok, _depth + 1):  # Fund 3: env -S <wert> rekursiv
                return True
            continue
        if tok in REDIRECT_TOKENS:
            # Fund 2: Umleitung VOR dem Kommandowort ("> /tmp/out git stash") darf
            # weder Operator-Token noch expect_cmd beeinflussen - nur ihr Ziel
            # (naechstes Token) wird uebersprungen, das echte Kommando bleibt dran.
            pending_redirect_target = True
            continue
        if (
            tok.isdigit()
            and i + 1 < len(tokens)
            and tokens[i + 1] in REDIRECT_TOKENS
        ):
            # Datei-Deskriptor-Praefix eines Redirects ("2>err", "2" + ">" sind bei
            # shlex getrennte Tokens): kein Kommandowort, naechstes Token ist der
            # eigentliche Redirect-Operator (der obige Zweig behandelt ihn).
            continue
        if tok in OPERATORS:
            expect_cmd = True
            skip_opts = False
            wrapper = None
            continue
        if not expect_cmd:
            continue  # Argument-Token dieses Segments - fuer git_stash irrelevant
        if _ASSIGN.match(tok):
            continue  # VAR=wert-Praefix ueberspringen
        if skip_opts:
            kind = _wrapper_opt_kind(wrapper, tok)
            if kind == "value-flag":
                pending_wrapper_value = True
                continue
            if kind == "value-flag-recurse":
                pending_wrapper_value_recurse = True
                continue
            if kind == "attached-recurse":
                value = tok.split("=", 1)[1]
                if uses_git_stash(value, _depth + 1):
                    return True
                continue
            if kind in ("flag", "attached"):
                continue
            skip_opts = False  # tok ist das echte Kommando, nicht mehr Wrapper-Option
        base = _basename(tok).lower()
        if base in WRAPPERS:
            wrapper = base
            skip_opts = True
            continue
        skip_opts = False
        wrapper = None
        expect_cmd = False
        if base in GIT_BASENAMES:
            if _git_stash_verdict(tokens, i):
                return True
            continue
        if base in EVAL_LIKE:
            joined = _join_segment(tokens[i + 1:])  # Fund 4: alle Reste, nicht nur 1
            if joined and uses_git_stash(joined, _depth + 1):
                return True
            continue
        if base in SHELL_INTERPRETERS:
            rest = tokens[i + 1:]
            for j, arg in enumerate(rest):
                if _is_cmd_flag(arg, base) and j + 1 < len(rest):
                    if base in POSIX_SHELL_SINGLE_ARG:
                        # Fund 2 (3. Runde): POSIX "-c" verbraucht NUR das eine
                        # Folge-Token als Skript, weitere Woerter sind $0/$1/...
                        candidate = rest[j + 1]
                    else:
                        candidate = _join_segment(rest[j + 1:])  # Fund 4 (2. Runde)
                    if candidate and uses_git_stash(candidate, _depth + 1):
                        return True
            continue
    return False


def evaluate(command):
    """Reason-Wrapper (blocked: bool, reason: str) - einheitlicher Vertrag fuer den
    neutralen Kern ks_gate (Stufe 3), analog den frueheren Reason-Wrappern der Kerne. Der Claude-Hook
    (stash_block.py) nutzt seine eigene stderr-Meldung mit derselben Root-Cause."""
    if uses_git_stash(command):
        return True, (
            "Der Stash-Stapel (refs/stash) ist repo-weit ueber ALLE Git-Worktrees "
            "geteilt, nicht pro Baustelle isoliert -> blockiert. Alternativen: "
            "git diff / git show HEAD:<pfad> / Commit oder Branch / manuelle Sicherung."
        )
    return False, ""
