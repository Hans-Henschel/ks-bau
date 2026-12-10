#!/usr/bin/env python3
"""PreToolUse: nur lesbare gh-Kommentare vormerken, nie Shell ausfuehren.

Konservative Teilmenge: Literale, quoted cat-Heredoc, PS-Here-String,
Dateien und direktes Heredoc-stdin. Dynamische Shell-Ausdruecke bleiben ohne Zettel.
Fehler: eine feste Protokollzeile auf stderr; Exit immer 0, stdout leer.
"""
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import absender_vormerkung  # noqa: E402

# Wert: 1 MiB. Quelle: lokale W4-Bauentscheidung (Bauplan verlangt begrenztes
# Dateilesen, nennt keinen Zahlenwert). Konsequenz: groessere Dateien wecken.
DATEI_MAX_BYTES = 1024 * 1024
REPO_ORDNER = Path(__file__).resolve().parents[2]
# Gemeinsame Repo-Bindung mit Skript-Schreibern; Quelle dort dokumentiert.
HERZSCHLAG_REPO = absender_vormerkung.HERZSCHLAG_REPO
DENY_POLICY = Path(__file__).with_name('deny_policy.json')


def _datei_sperrgrund(ziel):
    """Nur Repo/Benutzer-Temp; Policy gilt auch innerhalb dieser Orte."""
    if not any(ziel.is_relative_to(basis.resolve())
               for basis in (REPO_ORDNER, Path(tempfile.gettempdir()))):
        return 'datei_ausserhalb_repo_temp'
    pfad = ziel.as_posix().casefold()
    policy = json.loads(DENY_POLICY.read_text(encoding='utf-8'))
    for resource in policy['resources']:
        if resource['category'] == 'secret-read':
            if re.fullmatch(resource['basename_regex'], ziel.name, re.I):
                return 'datei_deny_policy'
        elif resource['category'] == 'secret-location':
            for muster in resource.get('opencode_read_deny', []):
                muster = Path(muster).expanduser().as_posix().casefold()
                if fnmatchcase(pfad, muster):
                    return 'datei_deny_policy'
    return None


def _literale(befehl):
    """Mehrzeilige Literale vor dem Lexen kapseln; niemals ihren Inhalt parsen."""
    texte = {}

    def merken(text):
        # Kein vom Aufrufer vorgegebener Token darf ein Literal vortaeuschen.
        key = f"__KS_W4_LITERAL_{len(texte)}__"
        if key in befehl:
            raise ValueError("Literal-Marke kollidiert")
        texte[key] = text
        return key

    # Shell-Daten zuerst abtrennen, bevor Quotes oder gh-Worte im Inhalt
    # irgendeinen Einfluss auf den Befehls-Lexer bekommen koennen.
    kopf = re.compile(r'''<<(?P<tabs>-?)[ \t]*(?:'(?P<single>[^'\r\n]+)'|"(?P<double>[^"\r\n]+)"|(?P<plain>[^\s;&|<>()]+))''')

    def inhalt(start, match):
        tag = next(match[n] for n in ('single', 'double', 'plain') if match[n] is not None)
        zeilen = []
        while start < len(befehl):
            ende = befehl.find('\n', start)
            ende = len(befehl) if ende < 0 else ende + 1
            zeile = befehl[start:ende]
            if match['tabs']:
                zeile = zeile.lstrip('\t')
            if zeile.rstrip('\r\n') == tag:
                text = ''.join(zeilen)
                # Unquoted Heredocs expandieren: nur nachweislich statische Daten.
                if match['plain'] is not None and re.search(r'[$`\\]', text):
                    return None, ende
                return text, ende
            zeilen.append(zeile)
            start = ende
        raise ValueError('offenes Heredoc')

    ausgabe = []
    offen = []
    quote = None
    i = 0
    while i < len(befehl):
        c = befehl[i]
        if quote is None and befehl.startswith('"$(cat', i):
            cat = re.match(r'"\$\(cat[ \t]+', befehl[i:])
            match = kopf.match(befehl, i + cat.end()) if cat else None
            if match and befehl[match.end():].startswith(('\n', '\r\n')):
                start = befehl.index('\n', match.end()) + 1
                text, ende = inhalt(start, match)
                schluss = re.match(r'[ \t]*\)"', befehl[ende:])
                if schluss:
                    # Command substitution entfernt alle abschliessenden LF.
                    ausgabe.append(merken(None if text is None else text.rstrip('\n')))
                    i = ende + schluss.end()
                    continue
        if quote is None and befehl.startswith('<<', i) and not befehl.startswith('<<<', i):
            match = kopf.match(befehl, i)
            if match is None:
                raise ValueError('unlesbarer Heredoc-Bezeichner')
            key = merken(None)
            offen.append((key, match))
            ausgabe.append('< ' + key + ' ')
            i = match.end()
            continue
        if (quote is None and c == '#'
                and (i == 0 or befehl[i - 1].isspace() or befehl[i - 1] in ';&|(')):
            ende = befehl.find('\n', i)
            if ende < 0:
                ausgabe.append(befehl[i:])
                break
            ausgabe.append(befehl[i:ende])
            i = ende
            c = '\n'
        if c == '\n' and offen and quote is None:
            ausgabe.append(c)
            i += 1
            for key, match in offen:
                texte[key], i = inhalt(i, match)
            offen = []
            continue
        ausgabe.append(c)
        if c == '\\' and quote != "'" and i + 1 < len(befehl):
            ausgabe.append(befehl[i + 1])
            i += 2
            continue
        if c in "'\"":
            if quote is None:
                quote = c
            elif quote == c:
                quote = None
        i += 1
    if offen:
        raise ValueError('offenes Heredoc')
    befehl = ''.join(ausgabe)

    def here_string(m):
        text = m['text']
        if m['quote'] == '"' and re.search(r'[$`]', text):
            raise ValueError("dynamischer Here-String")
        return merken(text)

    befehl = re.sub(r'''@(?P<quote>['"])\r?\n(?P<text>.*?)\r?\n(?P=quote)@''',
                    here_string, befehl, flags=re.S)
    return befehl, texte


def _tokens(befehl):
    """(Text, literal)-Tokens; Quotes verhindern falsche gh-Treffer im Text.

    Keine Interpretation von Variablen oder Unterbefehlen. Expansionen machen
    den ganzen Wert unlesbar, auch wenn sie in einem Wort eingebettet sind.
    """
    i = 0
    while i < len(befehl):
        if befehl[i] in ' \t\r':
            i += 1
            continue
        if befehl[i] in ';|&\n()':
            yield ';', True
            i += 1
            continue
        if befehl[i] == '#':
            ende = befehl.find('\n', i)
            if ende < 0:
                return
            i = ende
            continue
        if befehl[i] in '<>':
            ende = i + 1
            if ende < len(befehl) and befehl[ende] == befehl[i]:
                ende += 1
            yield befehl[i:ende], False
            i = ende
            continue
        wert = []
        sicher = True
        while i < len(befehl) and befehl[i] not in ' \t\r\n;|&<>()':
            c = befehl[i]
            if c in "'\"":
                quote = c
                i += 1
                while i < len(befehl) and befehl[i] != quote:
                    c = befehl[i]
                    if quote == '"' and c in '$`':
                        sicher = False
                    if quote == '"' and c == '\\' and i + 1 < len(befehl):
                        if befehl[i + 1] == '\n':
                            i += 2
                            continue
                        if befehl[i + 1] in '$`"\\':
                            i += 1
                            c = befehl[i]
                    wert.append(c)
                    i += 1
                if i == len(befehl):
                    raise ValueError("offenes Zitat")
                i += 1
            elif c == '\\' and i + 1 < len(befehl):
                i += 1
                if befehl[i] != '\n':
                    wert.append(befehl[i])
                i += 1
            else:
                if c in '$`<>':
                    sicher = False
                wert.append(c)
                i += 1
        yield ''.join(wert), sicher


def _dateiziel(pfad, cwd, *, cwd_geaendert=False):
    if pfad == '-':
        return None
    if os.name == 'nt' and pfad.startswith('/'):
        # Git-Bash /tmp wurde vor Ort mit cygpath -w /tmp gegen den
        # Benutzer-Temp geprueft. Laufwerks-Mounts sind /c, /g, ... .
        if pfad == '/tmp' or pfad.startswith('/tmp/'):
            pfad = str(Path(tempfile.gettempdir())) + pfad[4:]
        elif re.match(r'^/[a-zA-Z](?:/|$)', pfad):
            pfad = pfad[1].upper() + ':/' + pfad[3:]
        else:
            _fehler('datei_git_bash_pfad_unbekannt')
            return None
    ziel = Path(pfad)
    if not ziel.is_absolute():
        if cwd_geaendert:
            _fehler('datei_relativ_nach_cd')
            return None
        ziel = Path(cwd) / ziel
    return ziel.resolve()


def _datei(pfad, cwd, *, cwd_geaendert=False, schreibziele=()):
    ziel = _dateiziel(pfad, cwd, cwd_geaendert=cwd_geaendert)
    if ziel is None:
        return None
    if None in schreibziele or ziel in schreibziele:
        _fehler('datei_im_aufruf_geschrieben')
        return None
    grund = _datei_sperrgrund(ziel)
    if grund is not None:
        _fehler(grund)
        return None
    with ziel.open('rb') as f:
        roh = f.read(DATEI_MAX_BYTES + 1)
    if len(roh) > DATEI_MAX_BYTES:
        _fehler('datei_zu_gross')
        return None
    return roh.decode('utf-8-sig')


def _kommentar(tokens, texte, cwd, *, cwd_geaendert=False, schreibziele=()):
    if len(tokens) < 4 or tokens[0] != ('gh', True):
        return None
    worte = [t[0] for t in tokens]
    api = worte[1] == 'api'
    if worte[1:3] == ['issue', 'comment'] and tokens[3][1] and worte[3].isdigit():
        nr = worte[3]
        start = 4
        repo_flag = False
        for i, (wort, sicher) in enumerate(tokens[4:], 4):
            if wort in ('--repo', '-R'):
                repo_flag = True
                if (not sicher or i + 1 >= len(tokens) or not tokens[i + 1][1]
                        or tokens[i + 1][0].casefold() != HERZSCHLAG_REPO.casefold()):
                    return None
            elif wort.startswith('--repo=') or (wort.startswith('-R') and len(wort) > 2):
                repo_flag = True
                repo = wort.split('=', 1)[1] if wort.startswith('--repo=') else wort[2:]
                if not sicher or repo.casefold() != HERZSCHLAG_REPO.casefold():
                    return None
        if not repo_flag and 'GH_REPO' in os.environ:
            if os.environ['GH_REPO'].casefold() != HERZSCHLAG_REPO.casefold():
                _fehler('repo_umgebung_fremd')
                return None
    elif api:
        pfade = [re.fullmatch(r'(?:https://api\.github\.com/)?/?repos/([^/\s]+/[^/\s]+)/issues/(\d+)/comments',
                             w) for w, sicher in tokens[2:] if sicher]
        pfade = [p for p in pfade if p is not None]
        if len(pfade) != 1:
            return None
        if pfade[0].group(1).casefold() != HERZSCHLAG_REPO.casefold():
            return None
        nr = pfade[0].group(2)
        start = 2
        # API mit explizitem GET/PATCH/DELETE erstellt keinen Kommentar.
        for i, w in enumerate(worte[:-1]):
            if w in ('-X', '--method') and worte[i + 1].upper() != 'POST':
                return None
    else:
        return None
    stdin = [texte[tokens[i + 1][0]] for i, (wort, _) in enumerate(tokens[:-1])
             if wort == '<' and tokens[i + 1][0] in texte]
    gefunden = []
    i = start
    while i < len(tokens):
        option, sicher = tokens[i]
        inline = None
        if '=' in option and option.split('=', 1)[0] in ('--body', '--body-file', '--field', '--raw-field'):
            option, inline = option.split('=', 1)
        if option in ('--body', '-b', '--body-file', '-f', '-F', '--field', '--raw-field'):
            if inline is None:
                i += 1
                if i >= len(tokens):
                    return None
                wert, sicher = tokens[i]
            else:
                wert = inline
            if not sicher:
                return None
            if option in ('-f', '-F', '--field', '--raw-field'):
                if not api or not wert.startswith('body='):
                    i += 1
                    continue
                wert = wert[5:]
                # gh api --help: nur typed fields lesen @Dateien; raw ist literal.
                datei = option in ('-F', '--field') and wert.startswith('@')
                if datei:
                    wert = wert[1:]
            else:
                datei = option == '--body-file'
            if datei:
                if wert == '-' and len(stdin) == 1:
                    wert = stdin[0]
                else:
                    wert = _datei(wert, cwd, cwd_geaendert=cwd_geaendert,
                                  schreibziele=schreibziele)
            elif wert in texte:
                wert = texte[wert]
            gefunden.append(wert)
        i += 1
    if len(gefunden) == 1 and gefunden[0] is not None:
        return nr, gefunden[0]
    return None


def _schreibziele(tokens, cwd, cwd_geaendert):
    """Nur Ziele merken, nichts lesen/ausfuehren; dynamisches Ziel sperrt alle."""
    ziele = [tokens[i + 1] for i, (wort, _) in enumerate(tokens[:-1])
             if wort in ('>', '>>')]
    if tokens[0][0] in ('cp', 'mv'):
        ziele.extend(tokens[-1:])
    elif tokens[0][0] == 'tee':
        ziele.extend(t for t in tokens[1:] if not t[0].startswith('-'))
    # Statische Null-Geraete schreiben keine Body-Datei. Insbesondere darf
    # /dev/null unter Windows nicht als unbekannter Mount alle Dateien sperren.
    return {_dateiziel(wort, cwd, cwd_geaendert=cwd_geaendert) if sicher else None
            for wort, sicher in ziele
            if not (sicher and (wort == '/dev/null' or wort.casefold() == 'nul'))}


def kommentare(befehl, cwd, *, _texte=None, _cwd_geaendert=False,
               _schon_geschrieben=()):
    """Alle lesbaren Kommentar-Kommandos; keine Ausfuehrung und kein Netz."""
    befehl, texte = _literale(befehl)
    if _texte is not None:
        texte.update(_texte)
    gruppe = []
    cwd_geaendert = _cwd_geaendert
    schreibziele = set(_schon_geschrieben)
    for token in [*_tokens(befehl), (';', True)]:
        if token == (';', True):
            if gruppe:
                schreibziele.update(_schreibziele(gruppe, cwd, cwd_geaendert))
                if gruppe[0][0].lower() in ('powershell', 'powershell.exe', 'pwsh', 'pwsh.exe'):
                    for i, (wort, _) in enumerate(gruppe[:-1]):
                        if wort.lower() in ('-command', '-c'):
                            # Der Inhalt wird erneut nur als Daten geparst.
                            yield from kommentare(gruppe[i + 1][0], cwd, _texte=texte,
                                                  _cwd_geaendert=cwd_geaendert,
                                                  _schon_geschrieben=schreibziele)
                            break
                else:
                    if gruppe[0][0].lower() in ('cd', 'pushd', 'popd', 'set-location', 'sl'):
                        cwd_geaendert = True
                    try:
                        treffer = _kommentar(gruppe, texte, cwd,
                                             cwd_geaendert=cwd_geaendert,
                                             schreibziele=schreibziele)
                    except FileNotFoundError:
                        _fehler('datei_fehlt')
                    except UnicodeError:
                        _fehler('datei_nicht_utf8')
                    except OSError:
                        _fehler('datei_lesefehler')
                    except ValueError:
                        _fehler('befehl_unlesbar')
                    except Exception:
                        # Systemgrenze je Befehl: auch ein unerwarteter
                        # Lesefehler darf folgende Kommentare nicht verlieren.
                        _fehler('befehl_fehler')
                    else:
                        if treffer is not None:
                            yield treffer
            gruppe = []
        else:
            gruppe.append(token)


def _fehler(grund='hook_fehler'):
    try:
        # Nur feste interne Gruende, niemals Pfad, Exception- oder Dateiinhalt.
        sys.stderr.write(f'vormerkung_fehler: {grund}; Hook ohne Vormerkung; weckt wie bisher\n')
    except Exception:
        pass  # Total-Guard einschliesslich Fehlerprotokoll, Hook blockiert nie.


def main():
    try:
        try:
            roh = sys.stdin.buffer.read().decode('utf-8')
        except UnicodeDecodeError:
            _fehler('stdin_nicht_utf8')
            return 0
        daten = json.loads(roh)
        if daten['tool_name'] not in ('Bash', 'PowerShell'):
            return 0
        for nr, text in kommentare(daten['tool_input']['command'], daten['cwd']):
            absender_vormerkung.vormerken(nr, text)
    except Exception:
        # Explizite fail-open-Systemgrenze; keine Befehle/Kennungen loggen.
        _fehler()
    return 0


if __name__ == '__main__':
    sys.exit(main())
