#!/usr/bin/env python3
"""PreToolUse: lesbare gh-Kommentare markieren, nie Shell ausfuehren (W10.3).

Konservative Teilmenge: Literale, quoted cat-Heredoc, PS-Here-String,
Dateien und direktes Heredoc-stdin. Dynamische Shell-Ausdruecke bleiben ohne Marke.
Fehler: eine feste Protokollzeile auf stderr; Exit immer 0.
W9.6: stdout traegt ausschliesslich updatedInput mit Sitzungsmarke.
"""
from contextvars import ContextVar
from datetime import datetime, timezone
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import shlex
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import absender_vormerkung  # noqa: E402
import ablage_zustand  # noqa: E402

PROTOKOLL_NAME = 'absender_hook.jsonl'
# Wert 0 s: nicht auf ein belegtes Schloss warten. Quelle: 10 s Hook-Timeout
# in .claude/settings.json; davon keine Wartezeit verbrauchen, ganze Reserve
# fuer Python/Parser/Dateizugriff. Konsequenz: Konflikt meldet stderr, kein Log,
# Kommentar laeuft unveraendert weiter. Kein neuer Poll-Takt.
PROTOKOLL_TIMEOUT_S = 0.0
_GRUENDE = ContextVar('absender_hook_gruende', default=None)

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


def _literale(befehl, *, _abbildung=None):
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
    abbildung = []

    def anhaengen(text, start, ende):
        ausgabe.append(text)
        abbildung.extend([(start, ende)] * len(text))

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
                    anhaengen(merken(None if text is None else text.rstrip('\n')),
                              i, ende + schluss.end())
                    i = ende + schluss.end()
                    continue
        if quote is None and befehl.startswith('<<', i) and not befehl.startswith('<<<', i):
            match = kopf.match(befehl, i)
            if match is None:
                raise ValueError('unlesbarer Heredoc-Bezeichner')
            key = merken(None)
            offen.append((key, match))
            anhaengen('< ' + key + ' ', i, match.end())
            i = match.end()
            continue
        if (quote is None and c == '#'
                and (i == 0 or befehl[i - 1].isspace() or befehl[i - 1] in ';&|(')):
            ende = befehl.find('\n', i)
            if ende < 0:
                for j in range(i, len(befehl)):
                    anhaengen(befehl[j], j, j + 1)
                break
            for j in range(i, ende):
                anhaengen(befehl[j], j, j + 1)
            i = ende
            c = '\n'
        if c == '\n' and offen and quote is None:
            anhaengen(c, i, i + 1)
            i += 1
            for key, match in offen:
                texte[key], i = inhalt(i, match)
            offen = []
            continue
        anhaengen(c, i, i + 1)
        if c == '\\' and quote != "'" and i + 1 < len(befehl):
            anhaengen(befehl[i + 1], i + 1, i + 2)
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

    muster = re.compile(r'''@(?P<quote>['"])\r?\n(?P<text>.*?)\r?\n(?P=quote)@''', re.S)
    for match in reversed(list(muster.finditer(befehl))):
        key = here_string(match)
        start, ende = match.span()
        quelle = (abbildung[start][0], abbildung[ende - 1][1])
        befehl = befehl[:start] + key + befehl[ende:]
        abbildung[start:ende] = [quelle] * len(key)
    if _abbildung is not None:
        _abbildung.extend(abbildung)
    return befehl, texte


def _tokens(befehl, *, _spannen=None):
    """(Text, literal)-Tokens; Quotes verhindern falsche gh-Treffer im Text.

    Keine Interpretation von Variablen oder Unterbefehlen. Expansionen machen
    den ganzen Wert unlesbar, auch wenn sie in einem Wort eingebettet sind.
    """
    def ausgeben(wert, sicher, start, ende):
        if _spannen is not None:
            _spannen.append((start, ende))
        return wert, sicher

    i = 0
    while i < len(befehl):
        start = i
        if befehl[i] in ' \t\r':
            i += 1
            continue
        if befehl[i] in ';|&\n()':
            yield ausgeben(';', True, i, i + 1)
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
            yield ausgeben(befehl[i:ende], False, i, ende)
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
        yield ausgeben(''.join(wert), sicher, start, i)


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


def _kommentar_ticket(tokens):
    """Kommentar-Ziel erkennen, ohne Body-Dateien zu lesen."""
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
    return nr, start, api


def _kommentar(tokens, texte, cwd, *, cwd_geaendert=False, schreibziele=(),
               mit_unlesbar=False):
    """(nr, text); mit_unlesbar liefert auch (nr, None) fuer bekannte Ziele."""
    ziel = _kommentar_ticket(tokens)
    if ziel is None:
        return None
    nr, start, api = ziel
    stdin = [texte[tokens[i + 1][0]] for i, (wort, _) in enumerate(tokens[:-1])
             if wort == '<' and tokens[i + 1][0] in texte]
    gefunden = []
    unlesbar = False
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
                if mit_unlesbar:
                    unlesbar = True
                    i += 1
                    continue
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
                    try:
                        wert = _datei(wert, cwd, cwd_geaendert=cwd_geaendert,
                                      schreibziele=schreibziele)
                    except (OSError, UnicodeError, ValueError):
                        if not mit_unlesbar:
                            raise
                        _fehler('datei_unlesbar_nummer_bekannt')
                        wert = None
            elif wert in texte:
                wert = texte[wert]
            gefunden.append(wert)
        i += 1
    if len(gefunden) == 1 and gefunden[0] is not None and not unlesbar:
        return nr, gefunden[0]
    if mit_unlesbar and (gefunden or unlesbar):
        return nr, None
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


def _cd_zustand(gruppe, cwd, geaendert, trenner):
    """Nur cd <absolutes Literal> && setzt ein bekanntes cwd.

    Beide Parser nutzen dieselben Literal-Tokens und diese Zustandsfunktion;
    Body- und Schreibziele laufen danach beide durch _dateiziel().
    """
    if gruppe[0][0].lower() not in ('cd', 'pushd', 'popd', 'set-location', 'sl'):
        return cwd, geaendert
    if (gruppe[0] == ('cd', True) and len(gruppe) == 2 and gruppe[1][1]
            and trenner == '&&' and Path(gruppe[1][0]).is_absolute()):
        return str(Path(gruppe[1][0]).resolve()), False
    return cwd, True


def kommentare(befehl, cwd, *, mit_unlesbar=False, _texte=None, _cwd_geaendert=False,
               _schon_geschrieben=()):
    """Alle lesbaren Kommentar-Kommandos; keine Ausfuehrung und kein Netz.

    `mit_unlesbar=True` (Uebergabe-Waechter, #4028) liefert zusaetzlich `(nr, None)`, wenn
    nur der Text nicht lesbar ist; Standard und `main()` bleiben unveraendert.
    """
    befehl, texte = _literale(befehl)
    if _texte is not None:
        texte.update(_texte)
    gruppe = []
    cwd_geaendert = _cwd_geaendert
    schreibziele = set(_schon_geschrieben)
    spannen = []
    tokens = list(_tokens(befehl, _spannen=spannen))
    for index, token in enumerate([*tokens, (';', True)]):
        if token == (';', True):
            if gruppe:
                trenner = befehl[spannen[index][0]:spannen[index][0] + 2] if index < len(tokens) else ''
                cwd, cwd_geaendert = _cd_zustand(gruppe, cwd, cwd_geaendert, trenner)
                schreibziele.update(_schreibziele(gruppe, cwd, cwd_geaendert))
                if gruppe[0][0].lower() in ('powershell', 'powershell.exe', 'pwsh', 'pwsh.exe'):
                    for i, (wort, _) in enumerate(gruppe[:-1]):
                        if wort.lower() in ('-command', '-c'):
                            # Der Inhalt wird erneut nur als Daten geparst.
                            yield from kommentare(gruppe[i + 1][0], cwd, mit_unlesbar=mit_unlesbar,
                                                  _texte=texte,
                                                  _cwd_geaendert=cwd_geaendert,
                                                  _schon_geschrieben=schreibziele)
                            break
                else:
                    try:
                        treffer = _kommentar(gruppe, texte, cwd,
                                             cwd_geaendert=cwd_geaendert,
                                             schreibziele=schreibziele,
                                             mit_unlesbar=mit_unlesbar)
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


def _body_stelle(tokens):
    """Option und Wert des bereits vom gemeinsamen Parser bestaetigten Bodys."""
    api = tokens[1][0] == 'api'
    for i, (wort, _) in enumerate(tokens):
        option = wort.split('=', 1)[0]
        if option not in ('--body', '-b', '--body-file', '-f', '-F', '--field', '--raw-field'):
            continue
        inline = '=' in wort
        wert = wort.split('=', 1)[1] if inline else tokens[i + 1][0]
        feld = option in ('-f', '-F', '--field', '--raw-field')
        if feld and (not api or not wert.startswith('body=')):
            continue
        datei = option == '--body-file' or (
            option in ('-F', '--field') and wert.startswith('body=@'))
        return i, i if inline else i + 1, feld, datei
    raise ValueError('bestaetigter Body ohne Quellstelle')


def _marken_kopie(text):
    # Quelle: W8 T1 Form 1 / W9.6. Persistente Benutzer-Temp-Kopie statt
    # Original-Edit: gh liest erst NACH dem Hook. Kein Ablauf-/Groessenlimit neu.
    with tempfile.NamedTemporaryFile(prefix='ks-sitzung-', suffix='.md',
                                     delete=False) as datei:
        datei.write(text.encode('utf-8'))
        return Path(datei.name).as_posix()


def _markierter_befehl(befehl, cwd, sitzung, *, powershell=False, werkzeug='claude',
                       _cwd_geaendert=False, _schon_geschrieben=()):
    """Gemeinsamer Parser, dazu Quellspannen; niemals die Shell ausfuehren.

    Nur main nutzt die Pipe-Erweiterung. kommentare()/Waechter behalten ihren
    Vertrag. Ersetzungen betreffen ausschliesslich bestaetigte Body-Argumente.
    """
    abbildung = []
    vorbereitet, texte = _literale(befehl, _abbildung=abbildung)
    spannen = []
    tokens = list(_tokens(vorbereitet, _spannen=spannen))
    aenderungen = []
    cwd_geaendert = _cwd_geaendert
    schreibziele = set(_schon_geschrieben)
    vorher = []
    pipe = False
    anfang = 0

    def quellspan(index):
        start, ende = spannen[index]
        return abbildung[start][0], abbildung[ende - 1][1]

    def quote(text):
        # PS-Dateipfade: keine Expansion, Apostroph verdoppeln (PS-Syntax).
        return "'" + text.replace("'", "''") + "'" if powershell else shlex.quote(text)

    for ende in range(len(tokens) + 1):
        if ende < len(tokens) and tokens[ende] != (';', True):
            continue
        gruppe = tokens[anfang:ende]
        if gruppe:
            trenner = vorbereitet[spannen[ende][0]:spannen[ende][0] + 2] if ende < len(tokens) else ''
            cwd, cwd_geaendert = _cd_zustand(gruppe, cwd, cwd_geaendert, trenner)
            schreibziele.update(_schreibziele(gruppe, cwd, cwd_geaendert))
            name = gruppe[0][0].lower()
            gruende = []
            kontext = _GRUENDE.set(gruende)
            ticket = None
            marke = False
            try:
                ticket = _kommentar_ticket(gruppe) if name == 'gh' else None
                if name in ('powershell', 'powershell.exe', 'pwsh', 'pwsh.exe'):
                    for i, (wort, _) in enumerate(gruppe[:-1]):
                        if wort.lower() in ('-command', '-c'):
                            start, stop = quellspan(anfang + i + 1)
                            # Den ORIGINALEN Wrapper-Wert dekodieren, nicht die
                            # maskierten Here-Strings der aeusseren Parser-Stufe.
                            innen = list(_tokens(befehl[start:stop]))[0][0]
                            neu = _markierter_befehl(
                                innen, cwd, sitzung, powershell=True, werkzeug=werkzeug,
                                _cwd_geaendert=cwd_geaendert,
                                _schon_geschrieben=schreibziele)
                            if innen != neu:
                                aenderungen.append((start, stop, quote(neu)))
                            break
                elif name == 'gh':
                    pruefgruppe = gruppe
                    stdin_body = any(
                        sicher and (wort in ('--body-file=-', '--field=body=@-') or
                                    (wort in ('--body-file', '-F', '--field') and
                                     i + 1 < len(gruppe) and gruppe[i + 1] == (
                                         '-' if wort == '--body-file' else 'body=@-', True)))
                        for i, (wort, sicher) in enumerate(gruppe))
                    if stdin_body and pipe and vorher and vorher[0] == ('cat', True):
                        # Ausschliesslich statisches cat oder cat-Heredoc.
                        quelle = None
                        if len(vorher) == 3 and vorher[1][0] == '<':
                            quelle = texte.get(vorher[2][0])
                        elif len(vorher) == 2 and vorher[1][1] and not vorher[1][0].startswith('-'):
                            quelle = _datei(vorher[1][0], cwd,
                                            cwd_geaendert=cwd_geaendert,
                                            schreibziele=schreibziele)
                        if quelle is not None:
                            key = f'__KS_W9_PIPE_{anfang}__'
                            if key in vorbereitet or key in texte:
                                raise ValueError('Pipe-Marke kollidiert')
                            texte[key] = quelle
                            pruefgruppe = gruppe + [('<', False), (key, True)]
                    treffer = _kommentar(pruefgruppe, texte, cwd,
                                         cwd_geaendert=cwd_geaendert,
                                         schreibziele=schreibziele)
                    if treffer is not None and not sitzung:
                        gruende.append('sitzungskennung_fehlt')
                    if treffer is not None and sitzung:
                        _nr, text = treffer
                        i, j, feld, datei = _body_stelle(gruppe)
                        markiert = text + absender_vormerkung.sitzungsmarke(sitzung)
                        # Dateien/stdin und PS bekommen eine UTF-8-Kopie.
                        # Das umgeht Shell-Expansionen und PS-Quote-Unterschiede.
                        if datei or powershell:
                            pfad = _marken_kopie(markiert)
                            ersatz = ('-F ' + quote('body=@' + pfad) if feld
                                      else '--body-file ' + quote(pfad))
                        else:
                            ersatz = ('-f ' + quote('body=' + markiert) if feld
                                      else '--body ' + quote(markiert))
                        start, _ = quellspan(anfang + i)
                        _, stop = quellspan(anfang + j)
                        aenderungen.append((start, stop, ersatz))
                        marke = True
            except FileNotFoundError:
                _fehler('datei_fehlt')
            except UnicodeError:
                _fehler('datei_nicht_utf8')
            except OSError:
                _fehler('datei_lesefehler')
            except ValueError:
                _fehler('befehl_unlesbar')
            except Exception:
                # Dieselbe fail-open-Systemgrenze wie im gemeinsamen Parser.
                _fehler('befehl_fehler')
            finally:
                _GRUENDE.reset(kontext)
                if ticket is not None:
                    _protokoll(ticket[0], marke, gruende, werkzeug=werkzeug)
        vorher = gruppe
        pipe = (ende < len(tokens) and vorbereitet[spannen[ende][0]:spannen[ende][1]] == '|'
                and not (ende + 1 < len(tokens) and tokens[ende + 1] == (';', True)))
        anfang = ende + 1
    # Alle Vorkommen ersetzen, nicht nur den ersten gh-Aufruf. Der Regex trifft
    # nur die vorher lexikalisch bestaetigten Spannen, nie gh-Worte im Body.
    if not aenderungen:
        return befehl
    ersetzungen = {start: (stop, text) for start, stop, text in aenderungen}
    muster = '|'.join(r'(?<=\A[\s\S]{%d})[\s\S]{%d}' % (start, stop - start)
                      for start, stop, _ in aenderungen)

    def ersetzen(match):
        return ersetzungen[match.start()][1]
    return re.sub(muster, ersetzen, befehl)


def marke_befehl(befehl, cwd, sitzung, *, powershell=False, werkzeug='claude'):
    """Oeffentlicher Zugang zum gemeinsamen Parser fuer Sitzungsmarken."""
    return _markierter_befehl(befehl, cwd, sitzung, powershell=powershell, werkzeug=werkzeug)


def _protokoll(ticket, marke, gruende, *, werkzeug='claude'):
    """Nur Metadaten, keine Texte/Kennungen; Log-Ausfall aendert den Befehl nie."""
    try:
        zeile = {'zeit': datetime.now(timezone.utc).isoformat(), 'werkzeug': werkzeug,
                 'ticket': ticket, 'ergebnis': 'marke' if marke else 'ohne_marke'}
        if not marke:
            zeile['grund'] = gruende[-1] if gruende else 'text_unlesbar'
        if not ablage_zustand.anhaengen(
                PROTOKOLL_NAME, zeile, melder=lambda _: _fehler('protokoll_schreibfehler'),
                timeout=PROTOKOLL_TIMEOUT_S):
            return
    except Exception:
        _fehler('protokoll_schreibfehler')


def _fehler(grund='hook_fehler'):
    try:
        gruende = _GRUENDE.get()
        if gruende is not None:
            gruende.append(grund)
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
        sitzung = os.environ.get(absender_vormerkung.SESSION_ENV)
        if sitzung and not absender_vormerkung.sitzungsmarke(sitzung):
            _fehler('sitzungskennung_unlesbar')
            return 0
        befehl = daten['tool_input']['command']
        neu = _markierter_befehl(befehl, daten['cwd'], sitzung,
                                 powershell=daten['tool_name'] == 'PowerShell')
        if neu != befehl:
            ausgabe = {'hookSpecificOutput': {
                'hookEventName': 'PreToolUse',
                'updatedInput': {**daten['tool_input'], 'command': neu}}}
            sys.stdout.buffer.write(json.dumps(ausgabe, ensure_ascii=False).encode('utf-8'))
    except Exception:
        # Explizite fail-open-Systemgrenze; keine Befehle/Kennungen loggen.
        _fehler()
    return 0


if __name__ == '__main__':
    sys.exit(main())
