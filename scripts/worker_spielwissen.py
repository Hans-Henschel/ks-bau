#!/usr/bin/env python3
"""Spielwissen: Quellen lesen, neue Versionen melden; Sammlung nie schreiben.

Vertrag: W8-E1, BAUPLAN_SPIELE-BASIS-01_W8-Aktualisierung, Entscheide 1-10.
Die Auswahl der neuesten Fassung erledigt ausschliesslich nvchecker 2.21.
"""
import argparse
import importlib.util
import inspect
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import date
from pathlib import Path
from urllib.parse import unquote

from adapter_puls import (
    KILL_NACHPRUEF_S,
    KILL_NACHPRUEF_TAKT_S,
    kill_baum,
    prozessgruppe_kwargs,
)
from job_objekt import CREATE_SUSPENDED, Job
from start_hilfe import verborgen_kwargs

# Wert / Quelle / Folge: 60 s je Abruf, W8-E1 "Wo die Vorlagen nicht gelten"
# und nvchecker_source.cmd.run_cmd v2.21: Haenger -> nicht pruefbar + eingeschraenkt.
ABRUF_SEKUNDEN = 60
# 20 parallele Abrufe, Vorlage nm_gen_frei.py + nvchecker.core.Options v2.21;
# begrenzt Netz-/Prozesslast, keine Kappung der Eintraege.
PARALLEL = 20
# 180 Tage, Entscheid 4 (BAUCH): strikt aelter meldet einen Monats-Sammelfall.
FRIST_TAGE = 180
# 10 s = 20 parallele Abrufe * Adapter-Einzelbeleg 0.5 s (R7, Lastreserve,
# nicht gemessen): nach Kill bis zum leeren Baum warten, sonst laut abbrechen.
BAUM_NACHPRUEF_S = PARALLEL * KILL_NACHPRUEF_S
# 96 Zeichen je Grund/ungeprueftem Quellenwert: Starter-Kommentargrenze 65536 (worker_start.py).
# 225 Ausfaelle brauchen so hoechstens 21600 Grund-Zeichen; Rest fuer
# Kennungen/Fristen/Neuerungen. Kuerzung sichtbar, keine Rohlogs im Bericht.
GRUND_ZEICHEN = 96
PRE = re.compile(r"(?<![a-z])(?:alpha|beta|preview|rc|dev|pre|exp|experimental|canary|nightly|snapshot|ea|milestone|next|prerelease|devel|unstable|insiders?|cr\d+)(?![a-z])|\d(?:a|b|c|m|rc)\d", re.IGNORECASE)
# Positive grammar shared by judgement, tag search and generated nvchecker form.
NUMMER_MUSTER = r"\d+(?:\.\d+)*(?:\.post\d+|(?![abcm]\d)[a-z]\d*)?"
BLOCK = re.compile(r"^```spielwissen[^\S\n]*\n(.*?)^```[^\S\n]*$", re.MULTILINE | re.DOTALL)


class Abbruch(Exception):
    """Kein verwertbarer Lauf; Starter soll einen Fehlerbericht schreiben."""


class AbrufFehler(Exception):
    """Einzelne ausgefallene Quelle, ohne stillen Ersatzweg."""


def grund_begrenzen(text):
    return text if len(text) <= GRUND_ZEICHEN else text[:GRUND_ZEICHEN - 1] + '…'


def fehler_kurz(fehler):
    """Foreign diagnostic boundary: emit known causes, never arbitrary log text.

    No exception/response dump or path is copied, even on stderr: the starter
    forwards stderr to the report (worker_start.festes_skript).
    """
    if isinstance(fehler, dict):
        teile = []
        if type(fehler.get('returncode')) is int:
            teile.append('Exit ' + str(fehler['returncode']))
        teile.extend(fehler_kurz(str(fehler[f])) for f in ('event', 'error') if f in fehler)
        return grund_begrenzen('; '.join(teile))
    text = (type(fehler).__name__ + ': ' if isinstance(fehler, BaseException) else '') + str(fehler)
    teile = []
    # Closed vocabulary, not redaction of arbitrary machine/user names.
    for wort in ('unexpected error happened', 'command exited', 'no-result',
                 'version string not found', 'remote offline', 'offline',
                 'command timed out', 'header not found or is empty',
                 'Zeitgrenze', 'Startfehler', 'ConnectionRefusedError',
                 'ConnectionError', 'TimeoutError', 'TimeoutExpired', 'HTTPError', 'OSError',
                 'FileNotFoundError', 'PermissionError'):
        if wort in text and not any(wort in t for t in teile):
            teile.append(wort)
    status = re.search(r'\b(?:HTTP(?:Error)?[ :]+|(?:HTTPError|TemporaryError)\()([1-5]\d\d)\b', text, re.IGNORECASE)
    if status:
        teile.append('599: keine Antwort/Zeitgrenze' if status[1] == '599' else 'HTTP ' + status[1])
    rc = re.search(r'\bExit (-?\d+)\b', text)
    if rc:
        teile.append('Exit ' + rc[1])
    kurz = '; '.join(teile) if teile else 'Abruf fehlgeschlagen'
    if text != kurz:
        kurz += '…'  # Omitted foreign details are always visible.
    return grund_begrenzen(kurz)


def git_umgebung(basis=None):
    """Explizite Git-Anmeldesperre fuer beide Fremdprozesse, ohne Secret-Lesen."""
    env = dict(os.environ if basis is None else basis)
    env.pop("GIT_ASKPASS", None)
    env.pop("SSH_ASKPASS", None)
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_CONFIG_COUNT="2",
               GIT_CONFIG_KEY_0="credential.helper", GIT_CONFIG_VALUE_0="",
               GIT_CONFIG_KEY_1="core.askPass", GIT_CONFIG_VALUE_1="",
               GIT_HTTP_LOW_SPEED_LIMIT="1", GIT_HTTP_LOW_SPEED_TIME=str(ABRUF_SEKUNDEN),
               PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    return env


def prozess_ausgabe(argv, env, *, zeitgrenze, plattform=None):
    """Eigene Prozessgruppe; beim Timeout gemeinsamer Baum-Kill aus dem Bestand.

    Keine Gesamt-Stoppuhr fuer nvchecker (zeitgrenze=None); seine Abrufe tragen
    die 60-s-Grenze. Temp-Dateien statt PIPE verhindern blockierende Enkel-Pipes.
    """
    plattform = os.name if plattform is None else plattform  # Test seam, like kill_baum.
    if plattform == 'nt' and zeitgrenze is not None:
        try:
            import psutil
        except ImportError as exc:
            raise Abbruch('psutil fehlt im Python des Starters; requirements-worker.txt einrichten') from exc
    try:
        with ExitStack() as ressourcen, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            flags = prozessgruppe_kwargs()
            gruppenflags = flags.pop("creationflags", 0)
            job = None
            if plattform == 'nt' and zeitgrenze is not None:
                job = Job()
                ressourcen.callback(job.schliessen)
                gruppenflags |= CREATE_SUSPENDED
            # Deliberately NOT a Popen context: __exit__ waits without a limit,
            # including after a failed kill. kill_baum owns bounded confirmation.
            proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                    env=env, **flags, **verborgen_kwargs(gruppenflags))
            if job is not None:
                try:
                    job.zuweisen(proc.pid)
                    psutil.Process(proc.pid).resume()
                except BaseException as exc:
                    # Even unexpected assignment/resume errors must not strand
                    # a suspended process outside the job. Reap the held child.
                    proc.kill()
                    proc.wait()
                    if isinstance(exc, (OSError, psutil.Error)):
                        raise Abbruch('Prozessbaum-Schutz konnte nicht starten: ' + fehler_kurz(exc)) from exc
                    raise
            try:
                proc.wait(timeout=zeitgrenze)
            except subprocess.TimeoutExpired as exc:
                if job is not None:
                    # Job termination reaches orphans too, without reusing a PID.
                    # Local parallel-load bound; shared adapter poll tick.
                    try:
                        job.beenden()
                        bis = time.monotonic() + BAUM_NACHPRUEF_S
                        while job.pids() or proc.poll() is None:
                            if time.monotonic() >= bis:
                                raise Abbruch('Prozessbaum nach Zeitgrenze nicht bestaetigt: Job nicht leer') from exc
                            time.sleep(KILL_NACHPRUEF_TAKT_S)
                    except OSError as fehler:
                        raise Abbruch('Prozessbaum nach Zeitgrenze nicht bestaetigt: ' + fehler_kurz(fehler)) from fehler
                    raise AbrufFehler(f'Zeitgrenze {zeitgrenze} s: Prozessbaum beendet, Job leer') from exc
                ende = kill_baum(proc, nachpruef_s=BAUM_NACHPRUEF_S)
                if not ende.baum or not ende.bestaetigt:
                    raise Abbruch("Prozessbaum nach Zeitgrenze nicht bestaetigt") from exc
                raise AbrufFehler(f"Zeitgrenze {zeitgrenze} s: Prozessbaum beendet") from exc
            out.seek(0)
            err.seek(0)
            return proc.returncode, out.read().decode("utf-8", errors="replace"), err.read().decode("utf-8", errors="replace")
    except OSError as exc:
        raise AbrufFehler("Start-/Prozessfehler: " + fehler_kurz(exc)) from exc


def tags_abrufen(repo, env):
    rc, text, fehler = prozess_ausgabe(["git", "ls-remote", "--tags", "--refs", repo], env,
                                     zeitgrenze=ABRUF_SEKUNDEN)
    if rc:
        raise AbrufFehler(grund_begrenzen(f"git Exit {rc}: " + fehler_kurz(fehler)))
    return [zeile.split("\trefs/tags/", 1)[1] for zeile in text.splitlines() if "\trefs/tags/" in zeile]


def fassungsurteil(wert, *, tag=False, gesucht=None):
    """One judgement: fertig / vorab / keine Nummer, normalized number and span.

    Tag framing is explicit: fixed non-prerelease suffixes are allowed there,
    never in a collection/source word. Unknown suffixes on those words fail shut.
    """
    if not isinstance(wert, str) or not wert.strip():
        return 'keine Nummer', None, None
    if tag:
        for m in re.finditer(r'(?<![\d.])' + NUMMER_MUSTER + r'(?![^\W_]|\.)', wert):
            pre, suf = wert[:m.start()], wert[m.end():]
            # Ignore a standalone v plus separators, not package words in pre.
            davor = re.search(r'([a-zA-Z]+)[^a-zA-Z0-9]*$', re.sub(r'(?<![a-zA-Z])v[^a-zA-Z0-9]*$', '', pre))
            if davor and (PRE.fullmatch(davor[1]) or re.fullmatch(r'[abcm]', davor[1], re.IGNORECASE)):
                continue
            status, n, _ = fassungsurteil(m[0])
            if status != 'fertig':
                continue
            # Fixed platform words are framing; -a1/-M1/-next.3 are not.
            if (suf and not re.fullmatch(r'-stable|\+[0-9A-Za-z.-]+', suf)
                    and (PRE.search(suf) or re.match(r'[-_.](?:a|b|c|m|rc)\d', suf, re.IGNORECASE)
                         or not re.fullmatch(r'[-_][A-Za-z][A-Za-z0-9_-]*', suf))):
                continue
            if gesucht is not None and (('.' in gesucht.split('.post')[0] and '.' not in n.split('.post')[0])
                    or re.sub(r'(?:\.0)+$', '', n) != re.sub(r'(?:\.0)+$', '', gesucht)):
                continue
            return 'fertig', n, m.span()
        return 'vorab' if re.search(r'\d', wert) else 'keine Nummer', None, None
    t = wert.strip()
    embedded = None if re.match(r'v?\d', t) else re.search(r'(?:Schema|Unreal Engine) (\S+)', t)
    t = (embedded[1] if embedded else t.split()[0]).removeprefix('v').rstrip(';,.')
    t = re.sub(r'\+[0-9A-Za-z.-]+$', '', t).removesuffix('-stable')
    if re.fullmatch(NUMMER_MUSTER, t):
        return 'fertig', t, None
    return 'vorab' if re.search(r'\d', t) else 'keine Nummer', None, None


def nummer(wert):
    return fassungsurteil(wert)[1]


def versions_schluessel(wert, parse_version):
    """Only final judgements reach nvchecker's parser; no-number sorts lowest."""
    _, n, _ = fassungsurteil(wert)
    # Direct raw-tag convenience only; production rejects non-source words
    # in eintrag_schluessel before reaching this branch.
    if n is None and not re.match(r'v?\d', wert) and not re.search(r'\s', wert):
        _, n, _ = fassungsurteil(wert, tag=True)
    if n is None:
        return (0, parse_version('0'))
    if '.post' not in n:
        n = re.sub(r'([a-z])(\d*)$', lambda x: '+' + x[1] + ('.' + x[2] if x[2] else ''), n)
    return (1, parse_version(n))


def eintrag_schluessel(wert, config, parse_version):
    """nvchecker sorts raw hits: apply this entry's framing BEFORE its key."""
    if "from_pattern" in config:
        wert = re.sub(config["from_pattern"], config["to_pattern"], wert)
    # Production is a source-word judgement, NEVER the raw-tag convenience
    # of versions_schluessel. Even unframed regex/jq hits obey nummer().
    _, n, _ = fassungsurteil(wert)
    return versions_schluessel('' if n is None else n, parse_version)


def stamm_wurzel():
    """Das Repo, in dem dieses Skript liegt: Sammlung und Zuordnung kommen von dort."""
    return Path(__file__).resolve().parents[1]


def sammlung_lesen(root):
    """Schluessel/Wert-Format der spielwissen-Zaunbloecke, keine YAML-Ausfuehrung."""
    eintraege, gesehen = [], set()
    for pfad in sorted((Path(root) / "docs/referenz").glob("REFERENZ_Spiele-Wissen*.md")):
        text = pfad.read_text(encoding="utf-8-sig")
        matches = list(BLOCK.finditer(text))
        bloecke = [m[1] for m in matches]
        starts = list(re.finditer(r"^[^\S\n]*`{3,}[^\n]*\bspielwissen\b[^\n]*$", text, re.MULTILINE | re.IGNORECASE))
        for start in starts:
            if not re.fullmatch(r"```spielwissen[^\S\n]*", start[0]):
                zeile = text.count('\n', 0, start.start()) + 1
                raise Abbruch(f"Sammlung {pfad.name}, Zeile {zeile}: nicht gelesener spielwissen-Block")
        geschlossen = {m.start(): m.end() for m in matches}
        for i, start in enumerate(starts):
            ende = starts[i + 1].start() if i + 1 < len(starts) else len(text)
            if start.start() not in geschlossen or geschlossen[start.start()] > ende:
                kennung = re.search(r"^kennung:[^\S\n]*(\S[^\n]*)$", text[start.end():ende], re.MULTILINE)
                ort = 'Kennung ' + kennung[1] if kennung else 'Zeile ' + str(text.count('\n', 0, start.start()) + 1)
                raise Abbruch(f"Sammlung {pfad.name}, {ort}: ungeschlossener spielwissen-Block")
        for block in bloecke:
            if re.search(r'^```', block, re.MULTILINE):
                kennung = re.search(r'^kennung:\s*(.+)$', block, re.MULTILINE)
                raise Abbruch(f'Sammlung {pfad.name}, Kennung {kennung[1] if kennung else "noch unbekannt"}: weiterer Codezaun im spielwissen-Block')
            e = {}
            for zeile in block.splitlines():
                k, trenn, v = zeile.partition(":")
                if trenn:
                    if k.strip() in e:
                        raise Abbruch(f"Sammlung {pfad.name}, Kennung {e.get('kennung', 'noch unbekannt')}: doppelter Schluessel {k.strip()}")
                    e[k.strip()] = v.strip()
            for k in ("kennung", "quelle", "abruf", "geprueft"):
                if k not in e or not e[k]:
                    raise Abbruch(f"Sammlung {pfad.name}: Pflichtfeld {k} fehlt")
            if e["kennung"] in gesehen:
                raise Abbruch("Doppelte Kennung: " + e["kennung"])
            gesehen.add(e["kennung"])
            try:
                date.fromisoformat(e["geprueft"])
            except ValueError as exc:
                raise Abbruch("Ungueltiges geprueft bei " + e["kennung"]) from exc
            eintraege.append(e)
    if not eintraege:
        raise Abbruch("0 spielwissen-Bloecke gelesen")
    return eintraege


def zuordnung_lesen(root):
    pfad = Path(root) / "config/spielwissen_quellen.json"
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise Abbruch("Zuordnungsdatei nicht lesbar: " + type(exc).__name__) from exc
    if not isinstance(daten, dict) or any(
            not isinstance(k, str) or not isinstance(c, dict) or not isinstance(c.get("source"), str)
            or any(not isinstance(f, str) or not isinstance(v, (str, bool, int)) for f, v in c.items())
            for k, c in daten.items()):
        raise Abbruch("Zuordnung erwartet Kennung -> nvchecker-Felder")
    felder = {
        "regex": {"url", "regex"},
        "httpheader": {"url", "header", "regex", "follow_redirects"},
        "jq": {"url", "filter"},
        "npm": {"npm"}, "pypi": {"pypi"}, "cratesio": {"cratesio"}, "git": {"git"},
    }
    for k, c in daten.items():
        source = c["source"]
        if source not in felder or set(c) - ({"source"} | felder[source]) or not felder[source] <= set(c):
            raise Abbruch(f"Zuordnung {k}: unbekannte Quelle/Felder oder Pflichtfeld fehlt")
        if any(type(v) is not (bool if f == "follow_redirects" else str) for f, v in c.items()):
            raise Abbruch(f"Zuordnung {k}: falscher Feldtyp")
        if source == "git" and not git_adresse_gueltig(c["git"]):
            raise Abbruch(f"Zuordnung {k}: ungueltige Git-Adresse")
    return daten


def git_adresse_gueltig(url):
    """Whole shell-bound URL, not just parsed host/path (nvchecker git uses shell)."""
    return re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*", url) is not None


def adresse_bereinigen(url):
    """Only trailing prose punctuation; balanced URL parentheses stay intact."""
    url = url.rstrip(';,.')
    while url.endswith(')') and url.count(')') > url.count('('):
        url = url[:-1].rstrip(';,.')
    return url


def quelle_ableiten(text):
    """Erste brauchbare Adresse; nackte GitHub-Repos erst nach allen anderen."""
    urls = [adresse_bereinigen(teil.split()[0]) for teil in text.split(" | ") if teil.split()]
    wurzel = r"https://(?:github\.com|api\.github\.com/repos)/[^/]+/[^/?#]+/?$"
    urls = [u for u in urls if not re.fullmatch(wurzel, u)] + [u for u in urls if re.fullmatch(wurzel, u)]
    for u in urls:
        m = re.match(r"https://registry\.npmjs\.org/((?:@[^/]+/)?[^/?#]+)", unquote(u))
        if m:
            return {"source": "npm", "npm": m[1]}
        m = re.match(r"https://packages\.unity\.com/[^/?#]+", u)
        if m:
            return {"source": "jq", "url": m[0], "filter": '."dist-tags".latest'}
        m = re.match(r"https://pypi\.org/(?:project|pypi)/([^/?#]+)", u)
        if m:
            return {"source": "pypi", "pypi": m[1]}
        m = re.match(r"https://crates\.io/api/v1/crates/([^/?#]+)", u)
        if m:
            return {"source": "cratesio", "cratesio": m[1]}
        m = re.match(r"https://(?:www\.)?nuget\.org/packages/([^/?#]+)", u)
        if not m:
            m = re.match(r"https://api\.nuget\.org/v3-flatcontainer/([^/?#]+)", u)
        if m:
            return {"source": "jq", "url": f"https://api.nuget.org/v3-flatcontainer/{m[1].lower()}/index.json",
                    "filter": '.versions[] | select(contains("-") | not)'}
        m = re.fullmatch(r"https://(?:github\.com|api\.github\.com/repos)/([^/]+/[^/?#]+)(?:/releases(?:[/?#].*)?|/?)", u)
        if m:
            return {"source": "git", "git": "https://github.com/" + m[1]}
    return None


def tag_form(e, n, tags, repo=None):
    """Kuerzestes stabiles Form-Tag, Link bevorzugt; keine Versions-Sortierung."""
    kandidaten = {}
    mehrteilig = '.' in n.split('.post', 1)[0]
    for t in tags:
        status, _, span = fassungsurteil(t, tag=True, gesucht=n)
        if status == 'fertig':
            kandidaten[t] = span
    if repo is None:
        c = quelle_ableiten(e['quelle'])
        repo = c['git'] if c is not None and c['source'] == 'git' else None
    links = []
    if repo is not None:
        repo_pfad = repo.removeprefix('https://github.com/').lower().removesuffix('.git')
        for pfad, t in re.findall(
                r'(?<!\S)https://(?:github\.com|api\.github\.com/repos)/'
                r'([^/]+/[^/?#]+)/releases/tags?/([^\s|?#]+)',
                e['quelle']):
            if pfad.lower().removesuffix('.git') == repo_pfad:
                links.append(unquote(adresse_bereinigen(t)))
    passend = [t for t in links if t in kandidaten]
    if passend:
        pick = passend[0]
    elif kandidaten:
        pick = min(kandidaten, key=lambda t: (
            t[kandidaten[t][1]:] not in ('', '-stable'), len(t),
            t[slice(*kandidaten[t])] != n, t))
    else:
        return None
    start, ende = kandidaten[pick]
    pre, suf = re.escape(pick[:start]), re.escape(pick[ende:])
    # Same positive grammar, with >=2 sections when the collection has >=2.
    body = NUMMER_MUSTER.replace(r'(?:\.\d+)*', r'(?:\.\d+)+', 1) if mehrteilig else NUMMER_MUSTER
    form = {"include_regex": pre + body + suf,
            "from_pattern": "^" + pre + "(" + body + ")" + suf + "$", "to_pattern": r"\1"}
    if not re.fullmatch(form['include_regex'], pick):
        return None
    eigene_nummer = re.sub(form['from_pattern'], form['to_pattern'], pick)
    if re.sub(r'(?:\.0)+$', '', eigene_nummer) != re.sub(r'(?:\.0)+$', '', n):
        return None
    return form


def nvchecker_aufrufen(config, old, env):
    """nvchecker CLI v2.21, temporaere TOML/Staende; kein Keyfile oder Token.

    Schemas: offizielle v2.21 docs/usage.rst, core.load_file/read_verfile,
    __main__.main; Abruf beim Bau. stdout ist JSON-Lines, Ergebnis verfile v2.
    """
    with tempfile.TemporaryDirectory(prefix="spielwissen_") as tmp:
        root = Path(tmp)
        header = {"oldver": "oldver.json", "newver": "newver.json", "max_concurrency": PARALLEL,
                  "http_timeout": ABRUF_SEKUNDEN}
        zeilen = ["[__config__]"]
        for k, v in header.items():
            zeilen.append(k + " = " + json.dumps(v))
        for k, c in config.items():
            zeilen.append("\n[" + json.dumps(k, ensure_ascii=False).replace('\x7f', r'\u007f') + "]")
            zeilen.extend(f + " = " + json.dumps(v, ensure_ascii=False).replace('\x7f', r'\u007f') for f, v in c.items())
            zeilen.append('sort_version_key = ' + json.dumps("spielwissen:" + k, ensure_ascii=False).replace('\x7f', r'\u007f'))
        (root / "nv.toml").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
        (root / "oldver.json").write_text(json.dumps({"version": 2, "data": {
            k: {"version": n} for k, n in old.items()}}), encoding="utf-8")
        # asyncio's shell children must also be invisible, not just Python.
        # nvchecker.util.KeyManager(None) ALSO opens ~/.netrc (official v2.21
        # util.py, verified at build). Disable that reader in the child, explicitly:
        # no token, no credential file, no throwaway HOME, no alternate auth path.
        bootstrap = ("import asyncio,netrc,types; "
                     "netrc.netrc=lambda *a,**kw: types.SimpleNamespace(hosts={}); "
                     "shell=asyncio.create_subprocess_shell; "
                     "exec_=asyncio.create_subprocess_exec; "
                     "asyncio.create_subprocess_shell=lambda *a,**kw: shell(*a,**dict(kw,**" + repr(verborgen_kwargs()) + ")); "
                     "asyncio.create_subprocess_exec=lambda *a,**kw: exec_(*a,**dict(kw,**" + repr(verborgen_kwargs()) + ")); "
                     "\n")
        bootstrap += "import re\nfrom nvchecker.sortversion import sort_version_keys\n"
        bootstrap += "PRE=re.compile(" + repr(PRE.pattern) + ",re.IGNORECASE)\n"
        bootstrap += 'NUMMER_MUSTER=' + repr(NUMMER_MUSTER) + '\n' + inspect.getsource(fassungsurteil) + '\n'
        bootstrap += inspect.getsource(versions_schluessel) + "\n" + inspect.getsource(eintrag_schluessel) + "\n"
        bootstrap += "parser=sort_version_keys['parse_version']\n"
        (root / 'config.json').write_text(json.dumps(config), encoding='utf-8')
        bootstrap += "import json\nfrom pathlib import Path\n"
        bootstrap += "root=Path(__file__).parent\n"
        bootstrap += "config=json.loads((root/'config.json').read_text(encoding='utf-8'))\n"
        bootstrap += ("for k,c in config.items():\n"
                      " sort_version_keys['spielwissen:'+k]=lambda v,c=c: eintrag_schluessel(v,c,parser)\n")
        bootstrap += "from nvchecker.__main__ import main; main()\n"
        # Use the SAME sort key as nvchecker for pair comparisons too, including
        # legacy suffixes (Unity f1, Picotron e). No home-grown ordering and no
        # dependency fallback in the parent. Version equality ignores end-zeroes.
        bootstrap += "import json,re\nfrom pathlib import Path\n"
        bootstrap += "from nvchecker.sortversion import sort_version_keys\n"
        bootstrap += inspect.getsource(nummer) + "\n"
        bootstrap += "root=Path(" + repr(str(root)) + ")\n"
        bootstrap += "old=json.loads((root/'oldver.json').read_text(encoding='utf-8'))['data']\n"
        bootstrap += "new=json.loads((root/'newver.json').read_text(encoding='utf-8'))['data']\n"
        bootstrap += "key=lambda v: versions_schluessel(v,parser)\ncomparisons={}\n"
        bootstrap += ("for k,v in new.items():\n"
                      " n=nummer(v['version'])\n"
                      " if n is None: continue\n"
                      " try:\n"
                      "  a,b=key(old[k]['version']),key(n)\n"
                      "  comparisons[k]=(b>a)-(b<a)\n"
                      " except (TypeError,ValueError): comparisons[k]=None\n"
                      "(root/'comparisons.json').write_text(json.dumps(comparisons),encoding='utf-8')\n")
        (root / 'bootstrap.py').write_text(bootstrap, encoding='utf-8')
        try:
            rc, log, _err = prozess_ausgabe([sys.executable, str(root / 'bootstrap.py'), "-c", str(root / "nv.toml"),
                                           "--logger", "json"], env, zeitgrenze=None)
        except AbrufFehler as exc:
            raise Abbruch("nvchecker konnte nicht starten: " + str(exc)) from exc
        errors = {}
        for line in log.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue  # Foreign log boundary: never forward unstructured output.
            if event.get("level") in ("error", "warning") and "name" in event:
                errors.setdefault(event['name'], fehler_kurz(event))
        try:
            data = json.loads((root / "newver.json").read_text(encoding="utf-8"))
            if data["version"] != 2 or not isinstance(data["data"], dict):
                raise ValueError("verfile v2 erwartet")
            values = {k: v["version"] for k, v in data["data"].items()
                      if isinstance(v, dict) and isinstance(v.get("version"), str) and v["version"].strip()}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise Abbruch(f"nvchecker ohne lesbaren Stand (Exit {rc}): " + type(exc).__name__) from exc
        try:
            comparisons = json.loads((root / "comparisons.json").read_text(encoding="utf-8"))
            if not isinstance(comparisons, dict) or any(v is not None and (type(v) is not int or v not in (-1, 0, 1))
                                                        for v in comparisons.values()):
                raise ValueError("ungueltige Vergleichswerte")
            if any(nummer(v) is not None and k not in comparisons for k, v in values.items()):
                raise ValueError("Vergleichswert fehlt")
        except (OSError, ValueError) as exc:
            raise Abbruch("nvchecker-Versionsvergleich fehlt: " + type(exc).__name__) from exc
        # Per-entry value decides success, not aggregate nvchecker return code.
        for k in config:
            if k not in values and k not in errors:
                errors[k] = grund_begrenzen(f"Abruf leer (nvchecker Exit {rc}): keine Ergebniszeile")
        return values, errors, comparisons


def laufen(*, heute=None, stand=None, nur_pruefen=False):
    for paket in ("nvchecker", "jq", "packaging"):
        if importlib.util.find_spec(paket) is None:
            raise Abbruch(f"{paket} fehlt im Python des Starters; requirements-worker.txt einrichten")
    heute = date.today() if heute is None else heute
    stand = {} if stand is None else stand
    if not isinstance(stand, dict) or set(stand) - {"frist"} or any(not isinstance(v, str) or not v for v in stand.values()):
        raise Abbruch("Stand muss ein Objekt mit optionaler Frist-Kennung sein")
    root = stamm_wurzel()
    sonder = zuordnung_lesen(root)
    es = sammlung_lesen(root)
    warnungen = [{'nr': k, 'text': 'Zuordnung ohne Eintrag in der Sammlung'}
                 for k in sorted(set(sonder) - {e['kennung'] for e in es})]
    env = git_umgebung()
    config, old, unklar, eingeschraenkt = {}, {}, [], []

    def nicht(e, grund, neu=None):
        f = {"kennung": e["kennung"], "grund": grund}
        if "version" in e:
            f["alt"] = e["version"]
        if neu is not None:
            f["neu"] = grund_begrenzen(' '.join(neu.split()))
        unklar.append(f)

    def ausfall(e, grund):
        grund = grund_begrenzen(grund)
        nicht(e, grund)
        eingeschraenkt.append({"quelle": e["kennung"] + ": " + e["quelle"], "grund": grund,
                              "auswirkung": "Versionsangabe nicht pruefbar; uebrige Eintraege weiter geprueft"})

    for e in es:
        if "version" not in e:
            continue  # Frist gilt fuer alle; Versionspruefung nur fuer Versionsangaben.
        n = nummer(e["version"])
        if n is None:
            nicht(e, "keine Nummer")
            continue
        c = dict(sonder[e["kennung"]]) if e["kennung"] in sonder else quelle_ableiten(e["quelle"])
        if c is None:
            nicht(e, "keine ableitbare Quelle")
            continue
        # Mapping defects were rejected above; derived data fails per entry.
        if c["source"] == "git" and not git_adresse_gueltig(c["git"]):
            ausfall(e, "Ungueltige abgeleitete Git-Adresse")
            continue
        config[e["kennung"]], old[e["kennung"]] = c, n
    repos = sorted({c["git"] for c in config.values() if c["source"] == "git"})

    def abrufen(repo):
        try:
            return tags_abrufen(repo, env), None
        except (AbrufFehler, OSError, subprocess.TimeoutExpired) as exc:
            return None, fehler_kurz(exc)

    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        tagdaten = dict(zip(repos, pool.map(abrufen, repos)))
    for e in es:
        k = e["kennung"]
        if k not in config or config[k]["source"] != "git":
            continue
        tags, fehler = tagdaten[config[k]["git"]]
        if fehler is not None:
            ausfall(e, "Tag-Vorabruf ausgefallen: " + fehler)
            del config[k]
            del old[k]
            continue
        form = tag_form(e, old[k], tags, repo=config[k]['git'])
        if form is None:
            nicht(e, "kein Tag zur Version")
            del config[k]
            del old[k]
        else:
            config[k].update(form)
    values, errors, comparisons = nvchecker_aufrufen(config, old, env) if config else ({}, {}, {})
    # A tag reply without a matching form is not an all-source failure.
    # Actual failed tag attempts still abort if no other source yields a value.
    if not values and (config or any(fehler is not None for _, fehler in tagdaten.values())):
        gruende = list(errors.values()) + [e['grund'] for e in eingeschraenkt]
        details = fehler_kurz(gruende[0]) if gruende else 'Abruf ohne Ergebnis'
        raise Abbruch(grund_begrenzen("Keine Quelle lieferte einen Wert: " + details))
    melden = []
    for e in es:
        k = e["kennung"]
        if k not in config:
            continue
        if k not in values:
            ausfall(e, errors[k])
            continue
        raw = values[k]
        neu = nummer(raw)
        if neu is None:
            nicht(e, "Quelle nennt Vorabfassung / keine vergleichbare Nummer", raw)
            continue
        cmp = comparisons[k]
        if cmp is None:
            nicht(e, "keine vergleichbare Reihenfolge", raw)
        elif cmp < 0:
            nicht(e, "Quelle kleiner als Sammlung", raw)
        elif cmp > 0:
            melden.append({"kennung": f"{k}: {old[k]} → {neu}",
                           "eintrag": k, "alt": e["version"], "neu": neu, "quelle": e["quelle"],
                           "abruf": e["abruf"], "lauf_abruf": heute.isoformat()})
    ueber = [e["kennung"] for e in es if (heute - date.fromisoformat(e["geprueft"])).days > FRIST_TAGE]
    frist = "Frist 180 Tage, Stand " + heute.strftime("%Y-%m")
    if nur_pruefen and "frist" in stand:
        frist = stand["frist"]
    staende = {"frist": frist} if ueber else {}
    schliessen = []
    if not nur_pruefen and "frist" in stand and (not ueber or stand["frist"] != frist):
        schliessen.append(stand["frist"])
    if nur_pruefen and stand:
        staende = dict(stand)
    zeilen = ["Spielwissen · Abruf " + heute.isoformat(), "Neuere Versionen:"]
    for m in melden:
        zeilen.append("{} | Quelle {} | abruf {} | Lauf-Abruf {}".format(
            m["kennung"] + " | Sammlung " + m["alt"], m["quelle"], m["abruf"], m["lauf_abruf"]))
    zeilen.append("nicht prüfbar:")
    zeilen.extend("{}: {}{}{}".format(f["kennung"], f["grund"],
                  " | Sammlung " + f["alt"] if "alt" in f else "",
                  " | Quelle " + f["neu"] if "neu" in f else "") for f in unklar)
    zeilen.append("Frist >180 Tage: {} | {}".format(len(ueber), ", ".join(ueber)))
    if ueber:
        melden.append({"kennung": frist})
    return {"melden": melden, "uebersprungen": [], "warnungen": warnungen, "eingeschraenkt": eingeschraenkt,
            "staende": staende, "schliessen": schliessen, "klartext": "\n".join(zeilen),
            "nicht_pruefbar": unklar, "ueberfaellig": ueber,
            "zaehler": {"gelesen": len(es), "nach_stichwort": len(old), "nach_gegencheck": len(values)}}


def main(argv=None):
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(encoding="utf-8", errors="backslashreplace")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--nur-pruefen", action="store_true")
    ap.add_argument("--stand", type=json.loads)
    args = ap.parse_args(argv)
    try:
        daten = laufen(stand=args.stand, nur_pruefen=args.nur_pruefen)
    except (Abbruch, OSError, ValueError) as exc:
        grund = str(exc) if isinstance(exc, Abbruch) else fehler_kurz(exc)
        print("ABBRUCH: " + grund, file=sys.stderr)
        return 1
    print(json.dumps(daten, ensure_ascii=True) if args.json else daten["klartext"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
