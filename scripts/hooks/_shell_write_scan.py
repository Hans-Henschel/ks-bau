#!/usr/bin/env python3
"""SYS-ENF-01 W-ENF-1c - Geteilter Shell-Schreib-Scanner (Ein-Werkzeug / DRY).

Reine Stdlib, kein Fremd-SDK. KEIN main(), KEINE Failure-Policy, KEIN Ziel-Praedikat fest
verdrahtet - das ist bewusst NUR der Scanner (Tokenizer + Ziel-Bestimmung pro Kommando-Familie).

WARUM DIESES MODUL (W-ENF-1c, 2026-07-01): der in Codex-Runden R1-R4 gehaertete Scanner
(Multiline · nested cmd/powershell · PS -Name:Wert · Aliase sc/ac/clc · mkdir/md · Archiv-
Erzeuger · timeout-Dauer · _depth 25) liegt EINMAL hier; Hooks sind duenne Adapter, die ihn
per Ziel-Praedikat parametrisieren. Naechste Haertung wirkt automatisch fuer jeden Konsumenten.

KONSUMENT (duenner Wrapper mit eigener Failure-Policy + main()):
- mainfolder_protect_block.py -> Shell-Zweig ueber `checks/mainfolder.pruefe_shell`; Ziel: nackter
                              Hauptordner 01_Agent. is_file_target = is_path_target = is_main_path
                              (KEINE .md-Einschraenkung).
Der fruehere zweite Konsument persona_write_block.py ist entfernt (W-SPERRABRISS-E3A1).

ZWEI ZIEL-PRAEDIKATE (Codex-Auflage W-ENF-1c: NICHT ein einziges is_target kollabieren):
- is_file_target(path)  -> Redirect-Ziel + sed/perl -i.
- is_path_target(path)  -> Loeschen/Verschieben/Kopier-Ziel/PS-Writer/Download/dd/Archiv.
  Getrennt, damit ein Konsument Redirect-Ziele enger fassen kann als Loesch-/Verschiebe-Ziele.
- is_archive_create_target / is_archive_extract_target -> default = is_path_target;
  getrennt parametrisierbar, falls eine Domaene die Archiv-Erzeugung anders klassifizieren will
  als das Entpacken.

ERKANNTE SCHREIB-VEKTOREN (Familien):
- Output-Redirect `>` `>>` `>|` `&>` `&>>` `>&` mit Ziel = geschuetzt (is_file_target).
- ANY_ARG_DESTROYERS (mv/rm/unlink/shred/truncate/del/rd/tee/touch/*-item/mkdir/md ...):
  JEDES geschuetzte Arg -> block (verschieben/loeschen/umbenennen/anlegen; `rm -rf <dir>`).
- DEST_WRITERS (cp/rsync/install/copy-item ...): nur das ZIEL (-t / -Destination / letztes
  Positions-Arg). QUELLE lesen/sichern ist harmlos.
- PS_FILE_WRITERS (set-content/add-content/clear-content/out-file/tee-object + Aliase sc/ac/clc
  + export-csv/-clixml): nur das ZIEL (-Path/-LiteralPath/-FilePath oder erstes Positions-Arg;
  -Value-Inhalt blockt NICHT).
- INPLACE_EDITORS (sed/perl): nur mit In-Place-Flag (`-i`...) UND geschuetztem Arg (is_file_target).
- DOWNLOAD_WRITERS (curl -o/-D/--output · wget -O/-o/-a/--output-document/-P · iwr/irm -OutFile):
  Schreib-/Ziel-Verzeichnis-Flags -> Ziel = geschuetzt. Lese-/Upload-Flags (curl -T/-d @file/-K,
  wget -i) bleiben bewusst aussen vor (kein FP).
- ARCHIVE_EXTRACTORS (tar -x -C / unzip -d / 7z x -o / Expand-Archive -DestinationPath):
  Entpacken IN ein geschuetztes Verzeichnis. tar nur im Extract-Modus (-c liest nur).
- ARCHIVE_CREATORS (tar -cf / zip / jar / Compress-Archive): ein Archiv IN das geschuetzte Ziel
  SCHREIBEN (Output-Datei).
- dd: `of=<ziel>`.
- Nested Shell (bash/sh -c · cmd /c · powershell -Command): das eingebettete Kommando wird
  rekursiv gescannt (Rest-Tokens nach -Command//c werden als EIN Kommando gejoint).
- Multiline: Newlines sind echte Segmentgrenzen; pro Zeile scannen, Heredoc-Bodies ueberspringen.

BEKANNTE GRENZEN (dokumentiert, "Guardrail, kein Tresor"; akzeptierter Rest laut Bauplan
W-ENF-1b/-2/-1c) - gelten fuer jeden Konsumenten:
- Beliebiges Python/Node-Skript mit internem open(), Heredoc-Inhalt, obfuskierte/variable Pfade
  ($var, glob, eval, $(...), .NET [IO.File]::Write) werden NICHT gefangen.
- git-Subkommandos (git rm/mv/checkout/reset ...) sind in KEINER Schreiber-Menge -> laufen durch
  (legitimer Versionskontroll-/Transportweg). ABER ein Redirect `git ... > <ziel>` WIRD erkannt.
- Weitere Bulk-Tools (cpio/ditto/robocopy/xcopy, install -D), interaktive Editoren (vim/nano),
  exotische Arg-Reihenfolgen (`-Value X path`), Symlinks/.. (keine realpath-Aufloesung) - NICHT
  abgedeckt.
- Exotische Wrapper-Wert-Optionen (`timeout -s KILL`, `nice -n 5` ...) koennen das echte Kommando
  verschleiern - nur `-u/--user/-g/--group` + Dauer-Werte (`5s`) werden uebersprungen; pro-Wrapper-
  Wert-Optionen waeren Whack-a-Mole.
- Absurd tiefe Interpreter-Ketten (>max_depth) laufen am _depth-Backstop fail-open durch - reine
  Obfuskation, gleiche Klasse wie `python -c open()`.
- Mehrere Heredocs in EINER Kommando-Zeile: der Body des 2./n. Heredocs kann konservativ
  mit-gescannt werden (seltener Fehl-Block, kein Bypass).
- Die PowerShell-Datei-Schreiber-Flaeche ist prinzipiell OFFEN: gaengige Cmdlets sind drin, aber
  weitere `Export-*`/`ConvertTo-*`/Drittanbieter-Cmdlets mit eigenem Datei-Output NICHT
  erschoepfend - gleiche Guardrail-Grenze wie beliebige Skript-Schreiber.
- inline-`#`-Kommentar (nur .sh) / einfache Anfuehrungszeichen im Wert werden von shlex behandelt;
  bare relativer Schreib ohne expliziten geschuetzten Pfad wird NICHT erkannt (kein cwd-Resolve im
  Shell-Kanal - der Edit/Write/MultiEdit-Hook faengt cwd-relative Faelle). Bewusste Arbeitsteilung.

Herkunft: gespiegelt/gehaertet vom frueheren mainfolder_write_block.py (geloescht in E4N; W-ENF-2, Codex R1-R4), das
wiederum von einem frueheren Geheimnis-Lese-Hook stammte (Haus-Stil "mirror-with-attribution").
Selbsttest: scripts/hooks/tests/test_shell_write_scan.sh.
"""
import re
import shlex

# --- Tokenizer-Konstanten -------------------------------------------------------------------
WRAPPERS = frozenset({
    "sudo", "doas", "env", "xargs", "nice", "ionice", "time", "nohup", "command",
    "stdbuf", "timeout", "setsid", "taskset", "chrt",
})
VALUE_WRAPPER_OPTS = frozenset({"-u", "--user", "-g", "--group"})  # Wrapper-Opt mit Wert-Argument
SHELL_INTERPRETERS = frozenset({
    "bash", "sh", "zsh", "dash", "ash", "ksh", "fish",
    "pwsh", "powershell", "pwsh.exe", "powershell.exe", "cmd", "cmd.exe",
})
OPERATORS = frozenset({";", ";;", "|", "||", "&&", "&", "|&", "(", ")", "{", "}", "\n"})
REDIRECTS = frozenset({">", ">>", ">|", "&>", "&>>", ">&"})  # Output-Redirects (schreiben)

_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_UNIX_CMD_FLAG = re.compile(r"^-[a-z]*c$")
_INPLACE_FLAG = re.compile(r"^-[A-Za-z]*i")  # -i, -i.bak, -pi, -ni (sed/perl in-place)
_DURATION = re.compile(r"^\d+(\.\d+)?[smhdSMHD]?$")  # timeout-Dauer 5 / 5s / 1.5h (Codex-R2)

# --- Schreib-Kommando-Mengen (Basename, lower) ----------------------------------------------
ANY_ARG_DESTROYERS = frozenset({          # jedes geschuetzte Arg = zerstoertes/angelegtes Ziel
    "mv", "rm", "unlink", "shred", "truncate", "del", "erase", "rd", "rmdir", "tee", "touch",
    "move-item", "move", "mi", "remove-item", "ri", "rename-item", "ren", "rename", "rni",
    "new-item", "ni", "mkdir", "md",  # mkdir/md = Verzeichnis IM Ziel anlegen (Codex-R3)
})
DEST_WRITERS = frozenset({"cp", "rsync", "install", "copy-item", "copy", "cpi"})  # nur ZIEL
PS_FILE_WRITERS = frozenset({
    "set-content", "add-content", "clear-content", "out-file", "tee-object",
    "sc", "ac", "clc",  # PowerShell-Aliase (Codex-R1): sc/ac/clc = Set/Add/Clear-Content
    "export-csv", "export-clixml",  # gaengige PS-Datei-Exporter (Codex-R4; -Path-Ziel via _ps_target)
})
INPLACE_EDITORS = frozenset({"sed", "perl"})
DOWNLOAD_WRITERS = frozenset({"curl", "wget", "invoke-webrequest", "iwr",
                              "invoke-restmethod", "irm"})  # IRM hat -OutFile wie IWR (Codex-R4)
_DL_WRITE_LONG = {
    "curl": ("--output", "--dump-header"),
    "wget": ("--output-document", "--output-file", "--append-output"),
}
_DL_WRITE_SHORT = {            # case-sensitive Kurzflags mit Datei-Wert
    "curl": ("-o", "-D"),
    "wget": ("-O", "-o", "-a"),   # -O Output, -o Logfile, -a Append-Log (alle schreiben in die Datei)
}
_DL_DIR_LONG = {"curl": ("--output-dir",), "wget": ("--directory-prefix",)}
_DL_DIR_SHORT = {"wget": ("-P",)}   # wget -P DIR / -PDIR
ARCHIVE_EXTRACTORS = frozenset({"tar", "unzip", "7z", "7za", "7zr", "expand-archive"})
ARCHIVE_CREATORS = frozenset({"tar", "zip", "jar", "compress-archive"})  # Archiv-Erzeugung (Codex-R3)
_PS_PATHFLAGS = frozenset({"-path", "-literalpath", "-filepath"})
_PS_VALUEFLAGS = frozenset({"-value", "-body", "-inputobject", "-encoding", "-stream"})

_PS_COLON_FLAG = re.compile(r"^(-[A-Za-z][A-Za-z0-9-]*):(.+)$")
# NUR echte PowerShell-Ziel-Parameter colon-splitten - sonst zerlegt die Regex auch ein
# Unix-Cluster mit Laufwerk wie `tar -f<LW>:/...` faelschlich in `-f<LW>` + `/...` (Codex-R4).
_PS_COLON_PARAMS = frozenset({
    "-path", "-literalpath", "-filepath", "-destination", "-dest",
    "-outfile", "-destinationpath", "-target",
})


# --- Reine Tokenizer-/Ziel-Extraktions-Helfer (KEIN Praedikat noetig) -----------------------

def _basename(token):
    t = token.replace("\\", "/").rstrip("/")
    return t.rsplit("/", 1)[-1] if t else ""


def _is_cmd_flag(tok, interp):
    t = tok.lower()
    if interp in ("cmd", "cmd.exe"):
        return t in ("/c", "/k")
    if interp in ("pwsh", "powershell", "pwsh.exe", "powershell.exe"):
        return t in ("-c", "-command", "-com", "-comm", "-comma", "-comman")
    return _UNIX_CMD_FLAG.match(t) is not None


def _split(command):
    try:
        lex = shlex.shlex(command, posix=False, punctuation_chars=True)
        lex.whitespace_split = True
        toks = list(lex)
    except ValueError:
        return None
    out = []
    for t in toks:
        t = t.strip()
        if len(t) >= 2 and t[0] in "\"'" and t[-1] == t[0]:
            t = t[1:-1]
        if t:
            out.append(t)
    return out


def _dest_target(args):
    """ZIEL eines Kopier-Kommandos: -t Zielverzeichnis / -Destination / letztes Positions-Arg."""
    low = [a.lower() for a in args]
    for k, a in enumerate(args):
        if low[k] in ("-t", "--target-directory", "-destination", "-dest") and k + 1 < len(args):
            return args[k + 1]
        if low[k].startswith("--target-directory="):
            return a.split("=", 1)[1]
    pos = [a for a in args if not a.startswith("-")]
    return pos[-1] if pos else None


def _ps_target(args):
    """ZIEL eines PowerShell-Datei-Writers: -Path/-LiteralPath/-FilePath oder erstes Positions-Arg
    (NICHT der -Value-Inhalt)."""
    for k, a in enumerate(args):
        if a.lower() in _PS_PATHFLAGS and k + 1 < len(args):
            return args[k + 1]
    skip = False
    for a in args:
        if skip:
            skip = False
            continue
        la = a.lower()
        if la in _PS_VALUEFLAGS:
            skip = True
            continue
        if a.startswith("-"):
            continue
        return a
    return None


def _expand_ps_colon(args):
    """PowerShell `-Name:Wert`-Syntax in `-Name`, `Wert` aufspalten (Codex-R1: `-Path:<ziel>`
    wurde sonst als opaker Flag-Token uebersehen). NUR fuer bekannte Ziel-Parameter (Codex-R4:
    sonst zerlegt es `tar -f<LW>:/...`); Laufwerks-`:` im Wert bleibt erhalten."""
    out = []
    for a in args:
        mt = _PS_COLON_FLAG.match(a)
        if mt and mt.group(1).lower() in _PS_COLON_PARAMS:
            out.append(mt.group(1))
            out.append(mt.group(2))
        else:
            out.append(a)
    return out


class ShellWriteScan:
    """Parametrisierter Shell-Schreib-Scanner. Die Ziel-Klassifikation kommt per Callback rein,
    damit persona (prompts/) und mainfolder (01_Agent) DENSELBEN Scanner nutzen - ein Werkzeug,
    eine Haertung. Die vier Praedikate sind Callables path->bool.

    Beide heutigen Hooks nutzen fuer Archiv-Erzeugung/-Entpacken das Pfad-Praedikat -> die
    beiden Archiv-Callbacks defaulten auf is_path_target."""

    def __init__(self, *, is_file_target, is_path_target,
                 is_archive_create_target=None, is_archive_extract_target=None, max_depth=25):
        self.is_file_target = is_file_target
        self.is_path_target = is_path_target
        self.is_archive_create_target = is_archive_create_target or is_path_target
        self.is_archive_extract_target = is_archive_extract_target or is_path_target
        self.max_depth = max_depth

    # --- Ziel-Bestimmung pro Kommando-Familie (nutzt die Praedikate) ------------------------

    def _download_target(self, cmdword, args):
        """Erstes geschuetztes Schreib-Ziel eines Download-Tools (Output/Logfile/Header/Ziel-
        Verzeichnis), NICHT die Lese-/Upload-Flags. None = kein geschuetztes Ziel.
        Sammelt ALLE Ziel-Kandidaten, damit Kombis (`-P dir` + `-O file`) beide geprueft werden."""
        cands = []
        if cmdword in ("invoke-webrequest", "iwr", "invoke-restmethod", "irm"):
            for k, a in enumerate(args):
                if a.lower() == "-outfile" and k + 1 < len(args):
                    cands.append(args[k + 1])
        else:
            longs = _DL_WRITE_LONG.get(cmdword, ()) + _DL_DIR_LONG.get(cmdword, ())
            dir_shorts = _DL_DIR_SHORT.get(cmdword, ())
            short_chars = tuple(s[1] for s in _DL_WRITE_SHORT.get(cmdword, ()))
            for k, a in enumerate(args):
                nxt = args[k + 1] if k + 1 < len(args) else None
                if a in longs and nxt:                       # --output/--output-dir/... FILE
                    cands.append(nxt)
                for lf in longs:
                    if a.startswith(lf + "="):               # --output=FILE / --output-dir=DIR
                        cands.append(a.split("=", 1)[1])
                for sf in dir_shorts:                        # wget -P DIR / -PDIR
                    if a == sf and nxt:
                        cands.append(nxt)
                    elif a.startswith(sf) and len(a) > len(sf):
                        cands.append(a[len(sf):])
                # Kurzflag-Cluster (case-sensitiv): -o FILE · -oFILE · -sSLo FILE · -qO FILE.
                if len(a) >= 2 and a[0] == "-" and a[1] != "-":
                    for ci in range(1, len(a)):
                        if a[ci] in short_chars:
                            rest = a[ci + 1:]
                            cands.append(rest if rest else nxt)
                            break
        for t in cands:
            if t and self.is_path_target(t):
                return t
        return None

    def _archive_extracts(self, cmdword, args):
        """True, wenn ein Archiv-Extraktor in ein geschuetztes Verzeichnis entpackt."""
        pred = self.is_archive_extract_target
        if cmdword == "tar":
            # nur EXTRACT-Modus schreibt ins Verzeichnis (-x / --extract / kombiniert -xzf);
            # CREATE (-c) mit -C LIEST nur -> kein Block (Erzeugung deckt _archive_creates).
            extract = any(a == "--extract" or (a.startswith("-") and not a.startswith("--") and "x" in a)
                          for a in args)
            if args and not args[0].startswith("-") and "x" in args[0]:  # dashlose Syntax: tar xf / xzf
                extract = True
            if not extract:
                return False
            for k, a in enumerate(args):
                if a in ("-C", "--directory") and k + 1 < len(args) and pred(args[k + 1]):
                    return True
                if a.startswith("--directory=") and pred(a.split("=", 1)[1]):
                    return True
            return False
        if cmdword == "unzip":                              # immer Extract; -d ZIELVERZEICHNIS
            for k, a in enumerate(args):
                if a == "-d" and k + 1 < len(args) and pred(args[k + 1]):
                    return True
                if a.startswith("-d") and len(a) > 2 and pred(a[2:]):
                    return True
            return False
        if cmdword in ("7z", "7za", "7zr"):                 # `7z x archive -oZIEL` (x/e = extract)
            if not any(a in ("x", "e") for a in args):
                return False
            return any(a.startswith("-o") and len(a) > 2 and pred(a[2:]) for a in args)
        if cmdword == "expand-archive":                     # PowerShell -DestinationPath ZIEL
            for k, a in enumerate(args):
                if a.lower() == "-destinationpath" and k + 1 < len(args) and pred(args[k + 1]):
                    return True
            return False
        return False

    def _archive_creates(self, cmdword, args):
        """True, wenn ein Archiv-Tool ein Archiv IN das geschuetzte Ziel SCHREIBT (Output; Codex-R3).
        args sind bereits colon-expandiert."""
        pred = self.is_archive_create_target
        low = [a.lower() for a in args]
        if cmdword == "compress-archive":
            for k, a in enumerate(args):
                if low[k] == "-destinationpath" and k + 1 < len(args) and pred(args[k + 1]):
                    return True
            if "-destinationpath" not in low:  # positional: Compress-Archive <src> <dest>
                pos = [a for a in args if not a.startswith("-")]
                return bool(pos) and pred(pos[-1])
            return False
        if cmdword == "tar":  # CREATE-Modus (-c / dashloses c) + Archiv-Datei (-f/-cf/-czf) nach Ziel
            dashless = bool(args) and not args[0].startswith("-") and "c" in args[0].lower()
            create = dashless or any(
                a == "--create" or (a.startswith("-") and not a.startswith("--") and "c" in a)
                for a in args)
            if not create:
                return False
            # Archiv-Datei = Token NACH dem Flag-Cluster/Wort, das 'f' enthaelt (tar -cf FILE / cf FILE).
            for k, a in enumerate(args):
                la = a.lower()
                cluster_has_f = (a.startswith("-") and not a.startswith("--") and "f" in la) or \
                                (k == 0 and dashless and "f" in la)
                if cluster_has_f:
                    attached = a[la.index("f") + 1:]      # -fPATH / -czfPATH: Wert klebt am Cluster
                    if attached:
                        if pred(attached):
                            return True
                    elif k + 1 < len(args) and pred(args[k + 1]):  # -cf PATH: Wert = naechstes Token
                        return True
                if la == "--file" and k + 1 < len(args) and pred(args[k + 1]):
                    return True
                if la.startswith("--file=") and pred(a.split("=", 1)[1]):
                    return True
            return False
        if cmdword == "zip":  # zip <output.zip> <inputs...> -> erstes Positions-Arg = Output
            pos = [a for a in args if not a.startswith("-")]
            return bool(pos) and pred(pos[0])
        if cmdword == "jar":
            if "--create" in low or "-c" in low:  # moderne Long-Option-Syntax: jar --create --file X
                for k, a in enumerate(args):
                    if low[k] in ("--file", "-f") and k + 1 < len(args) and pred(args[k + 1]):
                        return True
                    if low[k].startswith("--file=") and pred(a.split("=", 1)[1]):
                        return True
            pos = [a for a in args if not a.startswith("-")]  # altes Schema: jar cf <output.jar> <inputs>
            if pos and "c" in pos[0].lower():
                return len(pos) >= 2 and pred(pos[1])
            return False
        return False

    def _segment_writes(self, cmdword, args):
        """True, wenn dieses Kommando-Segment ein geschuetztes Ziel schreibt/zerstoert/anlegt.
        git-Subkommandos sind in KEINER Menge -> laufen durch (legitimer Transport)."""
        if cmdword is None:
            return False
        args = _expand_ps_colon(args)  # PowerShell -Name:Wert normalisieren (vor Ziel-Bestimmung)
        if cmdword in ANY_ARG_DESTROYERS:
            return any(self.is_path_target(a) for a in args)
        if cmdword in DEST_WRITERS:
            t = _dest_target(args)
            return bool(t) and self.is_path_target(t)
        if cmdword in PS_FILE_WRITERS:
            t = _ps_target(args)
            return bool(t) and self.is_path_target(t)
        if cmdword in INPLACE_EDITORS:
            return any(_INPLACE_FLAG.match(a) for a in args) and any(self.is_file_target(a) for a in args)
        if cmdword in DOWNLOAD_WRITERS:
            t = self._download_target(cmdword, args)
            return bool(t) and self.is_path_target(t)
        if cmdword == "dd":
            return any(a.lower().startswith("of=") and self.is_path_target(a[3:]) for a in args)
        if cmdword in ARCHIVE_EXTRACTORS and self._archive_extracts(cmdword, args):
            return True
        if cmdword in ARCHIVE_CREATORS and self._archive_creates(cmdword, args):
            return True
        return False

    def writes(self, command, _depth=0):
        """True, wenn der Shell-Befehl ein geschuetztes Ziel schreibt/ueberschreibt/verschiebt/
        loescht/anlegt."""
        # Runaway-Backstop hoch genug, dass realistische Verschachtelung NIE anschlaegt; tiefer als
        # noetig wuerde nur durch echte Interpreter-Flags im Input erreicht (laengenbeschraenkt).
        # 25 statt 3 (Codex-R2: `powershell -Command`x4 rutschte bei >3 fail-open durch).
        if _depth > self.max_depth:
            return False
        # Newlines sind echte Segmentgrenzen (shlex frisst sie als Whitespace -> die 2. Zeile wuerde
        # sonst Argument der 1. werden; Codex-R1). Pro Zeile scannen, ABER Heredoc-Bodies
        # ueberspringen (Codex-R2: `cat > x <<EOF ... EOF`-Inhalt ist kein Befehl -> sonst Fehl-Block).
        if "\n" in command or "\r" in command:
            lines = command.replace("\r\n", "\n").replace("\r", "\n").split("\n")
            scan = []
            hd = re.compile(r"<<-?\s*[\"']?([A-Za-z_][A-Za-z0-9_]*)")
            k = 0
            while k < len(lines):
                ln = lines[k]
                scan.append(ln)  # die Kommando-Zeile selbst (inkl. Redirect-Ziel) WIRD gescannt
                mt = hd.search(ln)
                if mt:
                    delim = mt.group(1)
                    k += 1
                    while k < len(lines) and lines[k].strip() != delim:
                        k += 1  # Heredoc-Body NICHT scannen (Inhalt, kein auszufuehrender Befehl)
                k += 1
            return any(self.writes(ln, _depth) for ln in scan if ln.strip())
        tokens = _split(command)
        if not tokens:
            return False
        cmdword = None
        seg_args = []
        expect_cmd = True
        skip_opts = False
        pending_wrapper_value = False
        pending_redirect = False
        n = len(tokens)
        i = 0
        while i < n:
            tok = tokens[i]
            if pending_redirect:                      # Token nach `>`/`>>`/`>&`/... = Schreib-Ziel
                pending_redirect = False
                if not tok.startswith("<") and self.is_file_target(tok):
                    return True
                i += 1
                continue
            if tok in REDIRECTS:
                pending_redirect = True
                i += 1
                continue
            if tok == "<":                            # Input-Redirect: Lese-Datei -> ueberspringen
                i += 2
                continue
            if tok == "<<":
                i += 1
                continue
            if tok in OPERATORS:                      # Segment-Grenze: aktuelles Segment auswerten
                if self._segment_writes(cmdword, seg_args):
                    return True
                cmdword = None
                seg_args = []
                expect_cmd = True
                skip_opts = False
                pending_wrapper_value = False
                i += 1
                continue
            if expect_cmd:
                if _ASSIGN.match(tok):                # VAR=wert-Praefix ueberspringen
                    i += 1
                    continue
                if skip_opts:
                    if pending_wrapper_value:         # Wert von -u/--user/-g/--group ueberspringen
                        pending_wrapper_value = False
                        i += 1
                        continue
                    if tok.startswith("-") or _DURATION.match(tok):  # `timeout 5s` (Codex-R2) / Ziffer
                        if tok.lower() in VALUE_WRAPPER_OPTS:
                            pending_wrapper_value = True
                        i += 1
                        continue
                    # sonst: echtes Kommando nach dem Wrapper -> faellt durch
                base = _basename(tok).lower()
                if base in WRAPPERS:
                    skip_opts = True
                    i += 1
                    continue
                skip_opts = False
                cmdword = base
                expect_cmd = False
                if base in SHELL_INTERPRETERS:        # Nested Shell: -c/-Command-Argument verfolgen
                    rest = tokens[i + 1:]
                    joiners = ("cmd", "cmd.exe", "pwsh", "powershell", "pwsh.exe", "powershell.exe")
                    for j, arg in enumerate(rest):
                        if _is_cmd_flag(arg, base) and j + 1 < len(rest):
                            # cmd/powershell: die Rest-Tokens nach -Command//c sind EIN Kommando
                            # (Codex 2026-06-30; vorher nur erstes Token -> `powershell -Command
                            # Set-Content <ziel>` rutschte durch). POSIX sh -c: gequotetes Einzel-Arg.
                            nested = " ".join(rest[j + 1:]) if base in joiners else rest[j + 1]
                            if self.writes(nested, _depth + 1):
                                return True
                            break
                i += 1
                continue
            seg_args.append(tok)                      # Argument-Token des aktuellen Segments
            i += 1
        return self._segment_writes(cmdword, seg_args)


def writes_protected_shell(command, *, is_file_target, is_path_target,
                           is_archive_create_target=None, is_archive_extract_target=None,
                           max_depth=25):
    """Bequeme Fassade: einen Scanner mit den gegebenen Praedikaten bauen + command pruefen.
    Fuer wiederholte Aufrufe mit denselben Praedikaten lohnt eine ShellWriteScan-Instanz."""
    return ShellWriteScan(
        is_file_target=is_file_target,
        is_path_target=is_path_target,
        is_archive_create_target=is_archive_create_target,
        is_archive_extract_target=is_archive_extract_target,
        max_depth=max_depth,
    ).writes(command)
