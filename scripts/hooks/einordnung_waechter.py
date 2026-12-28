#!/usr/bin/env python3
"""W-RG-4 / RB-E11 (#2916): Mitschrift der drei Muster; ein SICHERER Treffer sperrt ueber die Hook-Ausgabe.

E1-E9: BAUPLAN_SYS-DECISION-LAYER-01.md, Sperre: BAUPLAN_SYS-DECISION-LAYER-01_RB.md Teil 6. Keine Befehle/Inhalte
im Log. Gesund Exit 0; eigener Ausfall Exit 4 nach datensparsamer Mitschrift (Wurzel-Import: 3).
#5640: die Huelle entscheidet bei Ausfall: Loeschbefehl sperren, sonst laut durchlassen.
Unklare Ziele, Tafel- und Go-Pruefung im gesunden Betrieb bleiben unveraendert.
"""
from collections import Counter
import contextlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

# RB #2916 (Ticket-Punkt 2): der Waechter prueft und schreibt nur diese drei Muster (Hauptplan W-RG-4).
DREI_MUSTER = ("loeschen", "kern_regel_pfad", "ziel_karte_feld")
# RB #2916 (Hans 2026-11-27): ein SICHERER Treffer dieser Muster sperrt; Halt je Regel.
SPERR_HALT = {"loeschen": "Halt (2) Loeschung", "ziel_karte_feld": "Ziel-Karten-Feld",
              "kern_regel_pfad": "Halt (4) Kern/Regeln/Hooks"}
# Tafel-Lesung | Wert 4 s je Lesung (Tafel, Ticket) | Quelle: RB-Plan Teil 10, Hook-Timeout 10 s | Folge: ohne
# Antwort gilt die Tafel als nicht lesbar -> `an` -> Sperre.
TAFEL_ZEIT = 4
# Anzeige im Sperr-Grund | Wert 20 Pfade | Quelle: RB-Plan Teil 10 (gesetzt) | Folge: weitere als "und n weitere".
GRUND_PFADE_MAX = 20
# #1729: belegter Hans-Entscheid fuer eine Ziel-Karten-Aenderung. Form der Zeile im Papier:
# `Ziel-Karten-Go: <JJJJ-MM-TT> sha:<12 hex> „<Hans-Wortlaut>“ <Kommentar-Link>` (Anfuehrung auch "..."); der Link ist
# der Fundort-Link der Halte-Tafel (https://github.com/<owner>/<repo>/issues|pull/<nr>#issuecomment-<nr>). `sha:` ist der
# Fingerabdruck des NEUEN Ziel-Karten-Blocks (ohne Go-Zeilen): die Zeile gilt nur fuer genau diese Fassung.
GO_ZEILE = re.compile(r'^Ziel-Karten-Go:\s+\d{4}-\d{2}-\d{2}\s+sha:([0-9a-f]{12})\s+[„"](.+)[“"]\s+'
                      r'https://github\.com/([^/\s]+)/([^/\s]+)/(?:issues|pull)/(\d+)#issuecomment-(\d+)\s*$', re.M)
# Zaun-Zeile eines Markdown-Code-Blocks (``` oder ~~~, jede Einrueckung); Gruppe 2 = Rest der Zeile.
ZAUN_ZEILE = re.compile(r'^\s*(`{3,}|~{3,})(.*)$')
# Sperr-Wege je Muster (Runde 5, R4-E2): jedes Muster nennt nur den Weg, der es wirklich oeffnet. `loeschen` hat
# keinen Beleg-Weg (Loeschungs-Tor), `kern_regel_pfad` oeffnet allein die Halte-Tafel-Stellung h4, `ziel_karte_feld`
# die Go-Zeile samt Kommentar-Lesung. Kein Muster sagt, Hans fuehre selbst aus.
SPERR_WEG = {
    "loeschen": ("Löschung sperrt der Wächter immer, auch nach einem Ja von Hans im Chat (Löschungs-Tor, Halt (2)). "
                 "Zuerst verschieben statt löschen (`git mv`/`mv`): das geht ohne Frage und ohne Handgriff"
                 ", außer bei Kern-, Regel- und Hook-Pfaden: dort gilt auch fürs Verschieben `h4`. "
                 "Reicht das nicht und ist echtes Löschen nötig, eine Handgriff-Zeile an Hans ablegen "
                 "(python scripts/halte_tafel.py handgriff --ticket <nr> --handgriff '<Befehl>' "
                 "--vorbereitet '<was bereitliegt>' --warum '<Halt (2) und Pfad>' --fester-halt loeschung) und mit allem anderen weiterarbeiten."),
    "kern_regel_pfad": ("Kern-/Regel-/Hook-Pfad: zuerst `python scripts/halte_tafel.py zeigen <nr>` prüfen. "
                        "Der Pfad bleibt gesperrt, solange die Halte-Tafel `h4` für dieses Ticket `an` sagt; "
                        "bei `semi` oder `aus` läuft die Aktion, sofern kein anderes Muster sie sperrt. "
                        "Meldet `zeigen` dabei „nicht lesbar“, gilt das angezeigte `an` nur ersatzweise: "
                        "nicht Hans fragen, sondern die Aktion später wiederholen. "
                        "Steht sie auf `semi` oder `aus` und die Sperre kommt trotzdem, war die Tafel gerade nicht lesbar "
                        "(später wiederholen), oder der Ordner hat keinen Ticket-Zweig (im Ticket-Ordner arbeiten)."
                        " Kein Handgriff: Steht sie wirklich auf `an`, Hans im Chat fragen, ob er `h4` für dieses Ticket auf "
                        "`semi` oder `aus` stellt (Pfad, Änderung und Wirkung nennen). Nur wenn er genau diese Stellung "
                        "nennt oder bestätigt (ein allgemeines Ja zur Änderung genügt nicht): "
                        "`python scripts/halte_tafel.py setzen h4=<semi|aus> --ticket <nr> --wortlaut '<Hans-Wortlaut>' "
                        "--fundort Chat`. Danach zuerst den Entwurf (Diff) zeigen und die Protokoll-Zeile schreiben "
                        "(`python scripts/halte_tafel.py protokoll --ticket <nr> --schluessel h4 --stellung <semi|aus> "
                        "--frage '<…>' --wahl '<…>' --grund '<…>' --rueckholweg '<…>' "
                        "--gegencheck '<Grund + Lauf-Kennung + Urteile>'`), erst dann die Aktion wiederholen. "
                        "Bis dahin mit allem anderen weiterarbeiten."),
    "ziel_karte_feld": ("Ziel-Karten-Feld bleibt gesperrt, bis die Änderung im Ziel-Karten-Block genau eine neue "
                        "Zeile `Ziel-Karten-Go: <JJJJ-MM-TT> sha:<12 hex> „<Hans-Wortlaut>“ <Kommentar-Link>` mitbringt "
                        "und ihr `sha:<12 hex>` samt Wortlaut im verlinkten Issue-Kommentar belegt ist (mindestens "
                        "%d Zeichen Wortlaut, als ganze Wörter; Stand: %s)."
                        " Kein Handgriff: Hans im Chat nach der Abnahme genau dieser Fassung fragen und sein Wort mit "
                        "dem `sha:` als Kommentar am Ticket festhalten. Dann die Aktion wiederholen und die Zeile in "
                        "derselben Änderung mitgeben wie den geänderten Ziel-Karten-Block; die Zeile allein vorab "
                        "einzutragen sperrt erneut."),
}
# Wortlaut-Mindestlaenge | Wert 2 Zeichen | Quelle: eigene Wahl (#1729, Runde 5) | Folge: auch ein kurzes
# echtes "Ja" belegt, wenn der Kommentar es samt `sha:` traegt -> Durchlass; ein Ein-Zeichen-Wortlaut sperrt.
# Die Bindung an die Fassung traegt der `sha:` in Zeile und Kommentar, nicht die Laenge des Wortlauts.
GO_WORT_MIN = 2
# Kommentar-Lesung | Wert 3 s, hoechstens ein Aufruf je Pruefung | Quelle: Hook-Timeout 10 s (.claude/settings.json, die
# Haelle einordnung_waechter.sh hat keinen eigenen Timer) | Folge: keine Antwort = nicht belegt -> Sperre. Laeuft der
# Hook ueber 10 s, bricht ihn Claude Code ab und die Aktion laeuft durch (Grenze der Haelle, im Plan ausgewiesen).
GO_ZEIT = 3
# Gesamtbudget der Pruefungen mit Netz | Wert 8 s | Quelle: Hook-Timeout 10 s (.claude/settings.json) minus 2 s Reserve fuer
# Start und Git-Aufrufe (Reserve ungemessen, BAUCH) | Folge: die Kommentar-Lesung bekommt nur die Restzeit nach der
# Tafel-Lesung (kern_regel_pfad, bis 2 x TAFEL_ZEIT = 8 s); bleibt weniger als 1 s, wird nicht gelesen = nicht belegt = Sperre.
GESAMT_ZEIT = 8
_START = [None]   # main() setzt den Startzeitpunkt (monotonic); Tests setzen ihn selbst.
_ZIEL_NEU = {}    # alter und neuer Text der Ziel-Karten-Aenderung; nie in die Lage (die Lage geht ins Protokoll).


def _git(cwd, *args):
    # E8: kein eigener Git-Timer. Einzige Betriebsgrenze: Hook-timeout 10 s
    # (Settings, wie helferstart_erinnerung); Abschuss kann eine Zeile verlieren.
    return subprocess.run(["git", "-C", str(cwd), *args], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8")


def _relativ(ziel, cwd, root):
    ziel = ziel.replace("\\", "/")
    absolut = Path(os.path.abspath(os.path.join(str(cwd), ziel)))
    try:
        return absolut.relative_to(root).as_posix()
    except ValueError:  # E6: ausserhalb der Repo-Wurzel bleibt der gegebene Pfad.
        return ziel


# E6: Ziel-Parameter (der Wert IST ein Pfad) gegen Inhalts-/Nicht-Pfad-Parameter
# (der Wert darf nie ins Protokoll). Quelle: PowerShell-Parameter von New-/Move-/
# Remove-/Rename-Item, Abruf 2026-11-06 (learn.microsoft.com, Common Parameters).
_PS_ZIEL_FLAGS = frozenset({
    "-path", "-literalpath", "-filepath", "-name", "-destination", "-dest",
    "-newname", "-target", "-outfile", "-destinationpath",
})
_PS_WERT_FLAGS = frozenset({
    "-value", "-body", "-inputobject", "-itemtype", "-encoding", "-stream",
    "-credential", "-filter", "-include", "-exclude", "-erroraction",
    "-errorvariable", "-outvariable", "-outbuffer", "-warningaction",
    "-warningvariable", "-informationaction", "-informationvariable",
    "-pipelinevariable", "-progressaction",
})
# Bekannte Schalter ohne Wert. Unbekannte Optionen werden wie Wert-Optionen
# behandelt (ihr Folgetoken bleibt unprotokolliert) - konservativ gegen
# Inhalts-Leaks, nicht als vollstaendiges PowerShell-Parsing.
_PS_SCHALTER = frozenset({
    "-force", "-whatif", "-confirm", "-verbose", "-debug", "-recurse",
    "-passthru", "-nonewwindow", "-wait", "-asjob", "-usetransaction",
})
# Diese Cmdlets tragen mindestens einen Inhalts-/Nicht-Pfad-Parameter; fuer sie
# werden die Ziele einzeln gelesen statt "jedes Argument ist ein Ziel".
_PS_MEHRWERT_CMDLETS = frozenset({
    "new-item", "ni", "move-item", "mi", "remove-item", "ri", "rename-item", "rni",
})


def _ps_ziele(args):
    """Nur echte Pfad-Ziele einer PowerShell-Cmdlet-Zeile.

    Werte von Inhalts-/Nicht-Pfad-Parametern (z. B. `-Value 'docs/rules/x'`)
    werden uebersprungen, damit kein Dateiinhalt ins Protokoll gelangt. Werte
    von Ziel-Parametern und freie Positionsargumente sind Ziele. Unbekannte
    Optionen gelten als Schalter ohne Wert (konservativ: ihr Wert bleibt
    unprotokolliert).
    """
    ziele = []
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        low = arg.lower()
        if low in _PS_ZIEL_FLAGS:
            if i < len(args):
                ziele.append(args[i])
                i += 1
            continue
        if low in _PS_WERT_FLAGS:
            i += 1
            continue
        if arg.startswith("-"):
            if low not in _PS_SCHALTER:
                i += 1  # unbekannte Option: ihren Wert nie als Ziel ausgeben
            continue
        ziele.append(arg)
    return ziele


def _editor_ziele(cmdword, args):
    """Nur Dateioperanden, nie Programme/Optionswerte an den Sammler geben.

    Quellen: GNU sed manual, Command-Line Options; perldoc perlrun,
    Command Switches (Abruf 2026-11-06). Unbekannte Optionen sind eine
    Luecke des Segments (ohne Nutzlast im Protokoll), kein geratenes Ziel.
    Der gemeinsame Schutz-Scanner bleibt unveraendert: dessen konservative
    Block-Kandidaten sind nicht als datensparsame Protokoll-Ziele geeignet.
    """
    inplace = False
    programm = False
    operanden = []
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--":
            operanden.extend(args[i:])
            break
        if not arg.startswith("-") or arg == "-":
            operanden.append(arg)
            if cmdword == "perl":  # Perl beendet Optionslesen am Programm/ARGV.
                operanden.extend(args[i:])
                break
            continue
        if cmdword == "sed" and arg.startswith("--"):
            name, gleich, _ = arg.partition("=")
            if name == "--in-place":
                inplace = True
            elif name in {"--expression", "--file", "--line-length"}:
                if name != "--line-length":
                    programm = True
                if not gleich:
                    if i == len(args):
                        raise ValueError("Editor-Optionswert fehlt")
                    i += 1
            elif arg not in {"--quiet", "--silent", "--debug", "--posix", "--binary",
                             "--follow-symlinks", "--regexp-extended", "--separate",
                             "--sandbox", "--unbuffered", "--null-data", "--zero-terminated"}:
                raise ValueError("Editor-Option unbekannt")
            continue
        cluster = arg[1:]
        j = 0
        while j < len(cluster):
            flag = cluster[j]
            j += 1
            if flag == "i":  # Rest ist optionale Backup-Endung, kein Ziel/Programm.
                inplace = True
                break
            wert_flags = "efl" if cmdword == "sed" else "eEIMmF"
            if flag in wert_flags:
                if flag in ("e", "E") or (cmdword == "sed" and flag == "f"):
                    programm = True
                if j == len(cluster):
                    if i == len(args):
                        raise ValueError("Editor-Optionswert fehlt")
                    i += 1
                break  # Rest des Clusters ist der Wert (z.B. -ePROGRAMM).
            if cmdword == "perl" and flag in "0l":
                while j < len(cluster) and cluster[j] in "01234567":
                    j += 1
                continue
            ohne_wert = "nErsubz" if cmdword == "sed" else "acfglnpstwWTuUXS"
            if flag not in ohne_wert:
                raise ValueError("Editor-Option unbekannt")
    if not inplace:
        return []
    # Ohne -e/-f (sed) bzw. -e/-E (Perl) ist der erste Operand das Programm.
    return operanden if programm else operanden[1:]


def _shell_lage(command, cwd, root, regeln, lage=None):
    """Ziele sammeln; optional Luecken in die Lage des Hook-Aufrufs schreiben."""
    from _shell_write_scan import ShellWriteScan, _expand_ps_colon
    from einordnung import pfad_unter

    praefixe = next(r for r in regeln if r["id"] == "kern_regel_pfad")["bedingung"]["praefixe"]
    pfade = []

    def sammeln(kandidat):
        if not kandidat.startswith("-"):
            pfad = _relativ(kandidat, cwd, root)
            if pfad_unter(pfad, praefixe) and pfad not in pfade:
                pfade.append(pfad)
        return False  # E6: bis zum Ende scannen, kein Kurzschluss.

    class SammelScan(ShellWriteScan):
        def __init__(self):
            # max_depth: vorhandener Scanner-Standard 25, Quelle _shell_write_scan;
            # tiefere Interpreter-Ketten bleiben dessen bekannte Stichproben-Grenze.
            super().__init__(is_file_target=sammeln, is_path_target=sammeln)
            self.segmente = []
            self.unzerlegbar = False
            self.editor_luecke = False

        def writes(self, command, _depth=0):
            from _shell_write_scan import _split
            # Mehrzeiler zerlegt super() selbst und ueberspringt Heredoc-Inhalte;
            # deren beliebige Anfuehrungszeichen sind keine Shell-Syntaxfehler.
            if "\n" not in command and "\r" not in command and _split(command) is None:
                self.unzerlegbar = True
            return super().writes(command, _depth)

        def _segment_writes(self, cmdword, args):
            self.segmente.append((cmdword, _expand_ps_colon(args)))
            if cmdword in {"sed", "perl"}:
                try:
                    ziele = _editor_ziele(cmdword, args)
                except ValueError:
                    # #5640 Runde 4: unbekannte Optionen sind keine Stoerung
                    # des Waechters. Nur dieses Segment liefert keine Ziele.
                    self.editor_luecke = True
                    return False
                for ziel in ziele:
                    sammeln(ziel)
                return False  # Redirections/Wrapper bleiben beim gemeinsamen Scanner.
            if cmdword in _PS_MEHRWERT_CMDLETS:
                # E6/Runde 3: New-Item -Value ist Dateiinhalt, kein Ziel. Die
                # Cmdlet-Familie wird deshalb hier gelesen, nicht vom gemeinsamen
                # Scanner (der bei ANY_ARG_DESTROYERS jedes Argument durchreicht).
                for ziel in _ps_ziele(_expand_ps_colon(args)):
                    sammeln(ziel)
                return False
            return super()._segment_writes(cmdword, args)

    scan = SammelScan()
    scan.writes(command)
    if scan.editor_luecke and lage is not None:
        lage["lesefehler"] = "Editor-Option unbekannt"
    # Quelle E6: nur diese Loeschwoerter, mv ist ausdruecklich nicht dabei.
    loeschwoerter = {"rm", "unlink", "shred", "del", "erase", "rd", "rmdir", "remove-item", "ri"}
    loescht = []
    unsicher = scan.unzerlegbar
    ordner_gewechselt = False
    for cmd, args in scan.segmente:
        if cmd in {"cd", "pushd", "set-location", "sl"}:
            ordner_gewechselt = True
        if cmd == "git" and args and args[0].lower() == "rm":
            args = args[1:]
        elif cmd not in loeschwoerter:
            continue
        if ordner_gewechselt:
            unsicher = True
        for ziel in args:
            if ziel.startswith("-"):
                continue
            if any(zeichen in ziel for zeichen in ("$", "`", "~")):
                unsicher = True
                continue
            antwort = _git(cwd, "ls-files", "-z", "--", ziel)
            if antwort.returncode:
                # E6: Git bestaetigt ausserhalb = nicht von diesem Repo gefuehrt.
                if "is outside repository" not in antwort.stderr:
                    unsicher = True
                continue
            for treffer in antwort.stdout.split("\0"):
                if treffer:
                    pfad = _relativ(treffer, cwd, root)
                    if pfad not in loescht:
                        loescht.append(pfad)
    return pfade, None if unsicher else loescht


def _ziel_karte(werkzeug, eingabe, ziel):
    return _ziel_karte_text(werkzeug, eingabe, ziel)[0]


def _ziel_karte_text(werkzeug, eingabe, ziel):
    """(Aenderung?, neuer Text, alter Text): Aenderung True/False/None wie bisher; die Texte nur bei True."""
    if ziel.suffix.lower() != ".md":
        return False, None, None
    # E7: vorhandener Leser, nur hier importiert, kein eigenes Markdown-Verhalten.
    from gate_vorflug import _text_ohne_code_fences, _ziel_karte_block
    try:
        alt = ziel.read_text(encoding="utf-8")
    except FileNotFoundError:  # E7: Erst-Entwurf hat keine abgenommene Karte.
        return False, None, None
    except (OSError, UnicodeError):  # E7: vorhandene Datei unlesbar -> unklar.
        return None, None, None
    block = _ziel_karte_block(_text_ohne_code_fences(alt))
    if block is None:
        return False, None, None
    if werkzeug == "Write":
        neu = eingabe.get("content")  # externer Claude-Input; nicht errechenbar -> null.
        if not isinstance(neu, str):
            return None, None, None
    else:
        edits = eingabe.get("edits") if werkzeug == "MultiEdit" else [eingabe]
        if not isinstance(edits, list):
            return None, None, None
        neu = alt
        for edit in edits:
            if not isinstance(edit, dict):
                return None, None, None
            vorher, nachher = edit.get("old_string"), edit.get("new_string")
            if not isinstance(vorher, str) or not isinstance(nachher, str) or not vorher or vorher not in neu:
                return None, None, None
            # E7: alle Vorkommen nur bei explizitem replace_all.
            neu = neu.replace(vorher, nachher) if edit.get("replace_all") is True else neu.replace(vorher, nachher, 1)
    geaendert = block != _ziel_karte_block(_text_ohne_code_fences(neu))
    return (geaendert, neu, alt) if geaendert else (False, None, None)


def _ohne_tilde_go(text):
    """Go-Zeilen innerhalb eines `~~~`-Code-Blocks entwerten (Vorsatz `~ `): sie sind dann keine Go-Zeilen mehr.

    Die Zeilen bleiben stehen: sie zaehlen zum Karten-Inhalt und aendern den Abdruck. Die Erkennung der Aenderung
    (`_ziel_karte_text`) bleibt unberuehrt. Ein nicht geschlossener Zaun gilt bis zum Textende."""
    zaun = None  # Zeichenfolge des offenen Zauns
    zeilen = []
    for z in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        treffer = ZAUN_ZEILE.match(z)
        if zaun is None:
            # Ein ```-Zaun traegt keinen Backtick in der Rest-Zeile (sonst Inline-Code).
            if treffer and not (treffer.group(1)[0] == "`" and "`" in treffer.group(2)):
                zaun = treffer.group(1)
        elif treffer and treffer.group(1).startswith(zaun) and not treffer.group(2).strip():
            zaun = None
        elif zaun[0] == "~" and z.startswith("Ziel-Karten-Go:"):
            z = "~ " + z
        zeilen.append(z)
    return "\n".join(zeilen)


def _karten_zeilen(text):
    """Zeilen (ohne Leerraum am Ende) des Ziel-Karten-Blocks ohne Code-Bloecke; None ohne Block."""
    from gate_vorflug import _text_ohne_code_fences, _ziel_karte_block
    block = _ziel_karte_block(_text_ohne_code_fences(_ohne_tilde_go(text)))
    if block is None:
        return None
    return [z.rstrip() for z in block.split("\n")]


def _go_treffer(zeile):
    """Treffer einer VOLL formgueltigen Go-Zeile, sonst None."""
    treffer = GO_ZEILE.match(zeile)
    return treffer if treffer is not None and treffer.end() == len(zeile) else None


def _neue_go_zeilen(alt, neu):
    """Treffer der formgueltigen Go-Zeilen, die im neuen Karten-Block oefter vorkommen als im alten.

    Vergleich als Mehrfachmenge Whitespace-geglaetteter Zeilen: eine verdoppelte alte Zeile zaehlt als neu."""
    bekannt = Counter(" ".join(z.split()) for z in (_karten_zeilen(alt) or []) if _go_treffer(z))
    neue = []
    for zeile in _karten_zeilen(neu) or []:
        treffer = _go_treffer(zeile)
        if treffer is None:
            continue
        norm = " ".join(zeile.split())
        if bekannt[norm]:
            bekannt[norm] -= 1
        else:
            neue.append(treffer)
    return neue


def ziel_karte_abdruck(neu):
    """12 Hex-Zeichen (sha256) ueber den neuen Ziel-Karten-Block ohne Go-Zeilen; None ohne Block.

    Normalisiert: Zeilenenden LF, Leerraum am Zeilenende weg, Rand-Leerzeilen weg. Gilt fuer den Block ohne Code-Bloecke
    (wie die Erkennung der Aenderung). Runde 5 (R4-E4a): nur eine VOLL formgueltige `Ziel-Karten-Go:`-Zeile faellt weg;
    jede andere Zeile mit diesem Praefix zaehlt zum Karten-Inhalt und aendert den Abdruck (auch eine in `~~~`)."""
    import hashlib
    zeilen = _karten_zeilen(neu)
    if zeilen is None:
        return None
    inhalt = [z for z in zeilen if _go_treffer(z) is None]
    return hashlib.sha256("\n".join(inhalt).strip("\n").encode("utf-8")).hexdigest()[:12]


def _wort_im_kommentar(wort, text):
    """Steht `wort` (geglaettet) als ganzes Wort bzw. ganze Wortfolge im Kommentar-Text ohne `sha:<hex>`-Token?"""
    # \x00 statt Leerzeichen: das Entfernen darf keine neue Wortfolge zusammenfuegen.
    rest = " ".join(re.sub(r"sha:[0-9a-fA-F]+", "\x00", text).split())
    return re.search(r"(?<!\w)" + re.escape(wort) + r"(?!\w)", rest) is not None


def _go_pruefen(alt, neu, zeit=GO_ZEIT):
    """#1729: Hans' Entscheid fuer genau diese Ziel-Karten-Fassung belegt?

    -> (belegt, abdruck, anzahl_neu); `anzahl_neu` = Zahl der neuen Go-Zeilen (None, wenn nicht bestimmt).

    Belegt = der neue Karten-Block (ohne Code-Bloecke) bringt GENAU EINE neue `Ziel-Karten-Go:`-Zeile mit, deren `sha:`
    zum neuen Block passt, deren Wortlaut (>= GO_WORT_MIN Zeichen) als ganzes Wort bzw. ganze Wortfolge und deren
    `sha:<abdruck>` im verlinkten Kommentar stehen und deren Link-Nummer zur `issue_url` des Kommentars passt
    (hoechstens EINE gh-Lesung). Unveraenderte alte Go-Zeilen werden nicht gelesen. Das beweist Fundort und Zitat,
    nicht den Urheber.

    Runde 5 (R4-E3): `halte_tafel` und `gh` kommen erst ins Spiel, wenn die eine neue Zeile mit passendem `sha:` da ist.
    Jeder Fehler im Pruefpfad (Import, `gh`-Aufruf, beliebige Ausnahme) = nicht belegt = Sperre."""
    abdruck = anzahl = None
    try:
        abdruck = ziel_karte_abdruck(neu)
        if abdruck is None:  # kein Ziel-Karten-Block.
            return False, abdruck, anzahl
        neue = _neue_go_zeilen(alt, neu)
        anzahl = len(neue)
        if anzahl != 1 or zeit < 1:  # keine/mehrere neue Zeilen oder Restzeit aufgebraucht: nicht lesen.
            return False, abdruck, anzahl
        sha, wort, owner, repo, nummer, kennung = neue[0].groups()
        norm = " ".join(wort.split())
        if sha != abdruck or len(norm) < GO_WORT_MIN:
            return False, abdruck, anzahl
        import halte_tafel as ht  # nur bei passender Zeile geladen (Hook-Last)
        roh, _ = ht._gh(["api", "repos/%s/%s/issues/comments/%s" % (owner, repo, kennung),
                         "--jq", ".issue_url,.body"], zeit)
        if roh is None:
            return False, abdruck, anzahl
        # Erste Ausgabe-Zeile `issue_url` (auch bei PR-Kommentaren `/issues/<nr>`), der Rest ist der Kommentar.
        issue_url, _, body = roh.partition("\n")
        belegt = (issue_url.strip().endswith("/issues/" + nummer) and _wort_im_kommentar(norm, body)
                  and re.search("sha:" + re.escape(abdruck) + "(?![0-9a-fA-F])", body) is not None)
        # S4: denselben schon gelesenen Kommentar nutzen, kein weiteres Netz.
        # Nur eine eigenstaendige Bot-Abnahme beansprucht Vertretung; eine
        # Erwaehnung oder Markdown-Zitat im Hans-Kommentar aendert nichts.
        # Unvollstaendige eigenstaendige Bot-Zeilen bleiben fail-closed.
        if re.search(r"^[ \t]*\*\*Vom Review-Bot abgenommen am", body, re.MULTILINE):
            import vertretung_schalter as vs
            bot = vs.BOT_ZEILE.search(body)
            link = "https://github.com/%s/%s/issues/%s#issuecomment-%s" % (owner, repo, nummer, kennung)
            # Derselbe S4-Schnitt wie Treue/Bot, nicht Hans' Go-Abdruck.
            block = vs.ziel_karte_block(neu)
            belegt = (belegt and bot is not None and bot.group(1) == link and block is not None
                      and vs.bot_abnahme_gilt(link, vs.karte_sha12(block)))
        return belegt, abdruck, anzahl
    except BaseException:  # R4-E3: jede Stoerung (auch SystemExit beim Import) = nicht belegt = Sperre, nie Durchlass.
        return False, abdruck, anzahl


def _cwd(payload):
    # E3/E6: nur oberstes cwd; tool_input.cwd ist keine Quelle.
    return payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def baue_lage(payload, regeln):
    cwd = _cwd(payload)
    werkzeug = payload.get("tool_name")
    lage = {"aktionsart": "werkzeug", "werkzeug": werkzeug, "pfade": [],
            "loescht": [], "ziel_karte_aenderung": False, "ziel_karte_go": None, "ziel_karte_sha": None, "lesefehler": None}
    eingabe = payload.get("tool_input")
    if not isinstance(eingabe, dict):
        lage["lesefehler"] = "tool_input fehlt oder ist kein Objekt"
        return lage
    antwort = _git(cwd, "rev-parse", "--show-toplevel")
    if antwort.returncode:
        lage["lesefehler"] = "Repo-Wurzel nicht bestimmbar"
        return lage
    root = Path(antwort.stdout.strip()).resolve()
    if werkzeug in ("Bash", "PowerShell"):
        command = eingabe.get("command")
        if not isinstance(command, str):
            lage["lesefehler"] = "command fehlt oder ist kein Text"
        else:
            lage["pfade"], lage["loescht"] = _shell_lage(command, cwd, root, regeln, lage)
    elif werkzeug in ("Edit", "Write", "MultiEdit"):
        ziel = eingabe.get("file_path")
        if not isinstance(ziel, str) or not ziel:
            lage["lesefehler"] = "file_path fehlt oder ist kein Text"
        else:
            lage["pfade"] = [_relativ(ziel, cwd, root)]
            lage["ziel_karte_aenderung"], neu, alt = _ziel_karte_text(werkzeug, eingabe, Path(cwd) / ziel)
            _ZIEL_NEU.clear()
            if lage["ziel_karte_aenderung"] is True:
                _ZIEL_NEU.update(alt=alt, text=neu)  # Pruefung erst in _sperre, nach der Tafel-Lesung (Zeitbudget)
    return lage


def _absturz(exc, protokoll, werkzeug):
    rahmen = traceback.extract_tb(exc.__traceback__)[-1]
    zeile = {"zeit": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "urteil": "absturz", "grund": f"{type(exc).__name__} @ {rahmen.filename}:{rahmen.lineno}"}
    if werkzeug is not None:
        zeile["werkzeug"] = werkzeug
    with open(protokoll, "a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(zeile, ensure_ascii=False) + "\n")


def _ticket_aus_zweig(cwd):
    """Ticket-Nummer (Text) aus dem Zweig `ticket/<nr>-...` am cwd; sonst None (auch ausserhalb eines Repos)."""
    antwort = _git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
    treffer = re.match(r"^ticket/(\d+)-", antwort.stdout.strip())
    return treffer.group(1) if treffer else None


def _h4_nicht_an(ticket):
    """True nur, wenn die Halte-Tafel fuer das Ticket `semi` oder `aus` sagt; unlesbar oder ohne Ticket = an."""
    if ticket is None:
        return False
    import halte_tafel as ht  # nur bei sicherem Kern-Pfad-Treffer geladen (Hook-Last).
    tafel, tafel_grund = ht.tafel_lesen(zeit=TAFEL_ZEIT)
    daten, ticket_grund = ht.ticket_lesen(ticket, zeit=TAFEL_ZEIT)
    erg, _ = ht.wirksam(daten, tafel, ticket_grund, tafel_grund)
    return erg["h4"][0] in ("semi", "aus")


def _sperre(lage, erg):
    """None = nicht sperren (auch bei unklar, Luecke, Stoerung); sonst der Grund-Text mit dem Weg je Muster.
    Setzt `lage["sperre"]` auf `gesperrt` bzw. `nur_protokoll`."""
    offen = []
    anzahl_neu = None  # Zahl der neuen Go-Zeilen; nur fuer den Sperr-Text.
    # kern_regel_pfad zuerst: seine Tafel-Lesung (bis 8 s) zehrt am Gesamtbudget, die Kommentar-Lesung folgt danach.
    sicher = sorted((r for r in erg["treffer"] if r in SPERR_HALT and r not in erg["unklar_regeln"]),
                    key=lambda r: r != "kern_regel_pfad")
    for regel in sicher:
        if regel == "kern_regel_pfad" and _h4_nicht_an(lage["ticket"]):
            lage["sperre"] = "nur_protokoll"
            continue
        if regel == "ziel_karte_feld" and "text" in _ZIEL_NEU:
            rest = GESAMT_ZEIT - (time.monotonic() - (_START[0] if _START[0] is not None else time.monotonic()))
            lage["ziel_karte_go"], lage["ziel_karte_sha"], anzahl_neu = _go_pruefen(
                _ZIEL_NEU["alt"], _ZIEL_NEU["text"], min(GO_ZEIT, rest))
        if regel == "ziel_karte_feld" and lage.get("ziel_karte_go") is True:
            lage["sperre"] = "nur_protokoll"  # #1729: Hans' Entscheid belegt (Zeile + Kommentar), nur Mitschrift.
            continue
        ziele = lage["loescht"] if regel == "loeschen" else lage["pfade"]
        # Ein sicherer Treffer sperrt auch ohne ermittelten Pfad.
        offen += [(regel, z) for z in (ziele or ["(Pfad nicht ermittelt)"])]
    if not offen:
        return None
    lage["sperre"] = "gesperrt"
    zeilen = ["%s: %s" % (SPERR_HALT[r], z) for r, z in offen[:GRUND_PFADE_MAX]]
    mehr = " und %d weitere" % (len(offen) - GRUND_PFADE_MAX) if len(offen) > GRUND_PFADE_MAX else ""
    # R4-E2: je Muster nur der Weg, der es wirklich oeffnet (kein gemeinsamer Beleg-Satz, kein Terminal-Satz).
    muster = {r for r, _ in offen}
    warum = ("%d neue Go-Zeilen, je Änderung ist genau eine erlaubt" % anzahl_neu
             if anzahl_neu is not None and anzahl_neu > 1 else
             "neue Zeile fehlt, Fingerabdruck passt nicht oder Wortlaut nicht belegt")
    stand = ("belegt" if lage.get("ziel_karte_go") is True else
             "%s; Fingerabdruck dieser Fassung: sha:%s" % (warum, lage.get("ziel_karte_sha")))
    wege = []
    for r in ("loeschen", "kern_regel_pfad", "ziel_karte_feld"):
        if r not in muster:
            continue
        if "loeschen" in muster and r in ("kern_regel_pfad", "ziel_karte_feld"):
            continue
        weg = SPERR_WEG[r] % (GO_WORT_MIN, stand) if r == "ziel_karte_feld" else SPERR_WEG[r]
        wege.append(weg)
    if "loeschen" in muster and muster.intersection(("kern_regel_pfad", "ziel_karte_feld")):
        wege.append("`h4` und Ziel-Karten-Abnahme öffnen eine Löschung nicht; Hans dafür nicht danach fragen. "
                    "Enthält der Befehl auch eine Änderung an einem Kern-, Regel-, Hook- oder Ziel-Karten-Pfad: "
                    "diese in einem eigenen Befehl ausführen, dann nennt der Wächter den Weg dafür.")
    return ("Wächter sperrt (sicherer Treffer, nur diese drei Muster): " + "; ".join(zeilen) + mehr +
            ". " + " ".join(wege))


def main():
    _START[0] = time.monotonic()
    # E4: nur dieser Import darf Python-Exit 3 erzeugen; sh kennt den Log-Pfad.
    try:
        import wurzeln
    except BaseException:  # Hook-Systemgrenze, auch SystemExit beim Wurzel-Import.
        return 3
    protokoll = os.environ.get("KS_EINORDNUNG_WAECHTER_PROTOKOLL")
    if protokoll is None:
        protokoll = Path(wurzeln.DEFAULT_MAIN_ROOT) / "einordnung_waechter_protokoll.jsonl"
    werkzeug = None
    try:
        from einordnung import lade_regeln, urteile, protokolliere
        # Hook-JSON ist UTF-8; sys.stdin.read() dekodiert unter Windows mit cp1252 und verfälscht Nicht-cp1252-Zeichen.
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        if not raw.strip():  # #5640: leere Eingabe ist kein eigener Ausfall.
            return 0
        payload = json.loads(raw)
        # Nur der Werkzeug-Name, nie beliebige Nutzlast-Texte im Absturz-Datensatz.
        if isinstance(payload, dict) and payload.get("tool_name") in ("Bash", "PowerShell", "Edit", "Write", "MultiEdit"):
            werkzeug = payload["tool_name"]
        regeln = [r for r in lade_regeln(os.environ.get("KS_EINORDNUNG_REGELN"))
                  if isinstance(r, dict) and r.get("id") in DREI_MUSTER]
        if len(regeln) != len(DREI_MUSTER):
            raise RuntimeError("Regel-Datei ohne die drei Muster")   # Absturz-Zeile, nie still
        lage = baue_lage(payload, regeln)
        # #5640 Runde 4: die lokale Editor-Luecke erst nach dem Urteil setzen.
        # urteile() behandelt lesefehler sonst global als Luecke und koennte
        # einen sicheren Loesch-Treffer in einem anderen Segment aufheben.
        editor_luecke = lage["lesefehler"] == "Editor-Option unbekannt"
        if editor_luecke:
            lage["lesefehler"] = None
        erg = urteile(lage, regeln)
        if editor_luecke:
            lage["lesefehler"] = "Editor-Option unbekannt"
        # Sicherer Treffer = Treffer, der nicht in `unklar_regeln` steht. Feld-Stoerungen und Luecken-Meldungen
        # (`lage.lesefehler`) bleiben sichtbar; `weiter` und reine `unklar`-Treffer entfallen.
        sicher = erg["urteil"] != "weiter" and any(r not in erg["unklar_regeln"] for r in erg["treffer"])
        if sicher or erg["fehler"] or lage.get("lesefehler"):
            # Zweig nur fuer Zeilen, die geschrieben werden (kein git-Aufruf zusaetzlich beim `weiter`-Pfad).
            lage["ticket"] = _ticket_aus_zweig(_cwd(payload))
            lage["sperre"] = None
            grund = _sperre(lage, erg)
            protokolliere(lage, erg, protokoll)  # vor der Sperr-Ausgabe: auch eine gesperrte Aktion hat eine Zeile.
            if grund:
                # Echter Standardausgang: der Rest von main schreibt nie auf stdout (umgeleitet).
                # ASCII-JSON: unabhaengig von der Konsolen-Kodierung (Windows cp1252) gueltiges UTF-8.
                sys.__stdout__.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                    "permissionDecision": "deny", "permissionDecisionReason": grund}}))
                sys.__stdout__.flush()
    except BaseException as exc:  # #5640: Hook-Systemgrenze; Urteil allein durch die Huelle.
        try:
            _absturz(exc, protokoll, werkzeug)
        except BaseException:  # Auch ein defektes Fehler-Log darf den Ausfall-Code nicht verlieren.
            pass
        return 4  # Mitschrift versucht; Huelle schreibt keine zweite Zeile.
    return 0


if __name__ == "__main__":
    # Auch Ausgaben fremder Imports bleiben von Claude fern; nur die Sperr-Ausgabe geht an `sys.__stdout__`.
    with open(os.devnull, "w") as stumm, contextlib.redirect_stdout(stumm):
        sys.exit(main())
