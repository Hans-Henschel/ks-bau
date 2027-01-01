#!/usr/bin/env python3
"""E1 Worker und reine Transport-Bausteine (nur Standardbibliothek).

Vertrauensgrenze: Scanner und Einlass kommen ausschliesslich aus worker_klon.
Die transportierte Arbeitskopie wird niemals fuer diese Importe benutzt.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import uuid

META = '.ks-verteiler'
# GitHub-Grenze laut BAUPLAN Ablauf 4 / E7; Naht fuer kleine Grenztests.
DATEI_GRENZE = 100 * 1024 * 1024

# OS-Grenze wie adapter_puls.schreibe_puls: 8 Versuche, 0,01 s exponentiell
# (dort begruendet; maximal 1,27 s Pause). Danach laut fehlschlagen, nie verwerfen.
DATEI_VERSUCHE = 8
DATEI_PAUSE_S = 0.01


def lesen_mit_wiederholung(pfad):
    for versuch in range(DATEI_VERSUCHE):
        try:
            return Path(pfad).read_text(encoding='utf-8')
        except PermissionError:
            if versuch == DATEI_VERSUCHE - 1:
                raise
            time.sleep(DATEI_PAUSE_S * 2 ** versuch)


class TransportFehler(ValueError):
    """Selbst erzeugte, inhaltsfreie Diagnose; darf im Wortlaut hinaus."""


class ErgebnisRefBelegt(TransportFehler):
    """Dauerhafter Ref-Konflikt; Kopie behalten, Modell nicht neu starten."""


class PaketFehler(TransportFehler):
    """Unbrauchbare Eingabe; ein anderer Worker kann sie nicht reparieren."""


def atomar(pfad, daten):
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.verteiler-', dir=pfad.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(daten)
            f.flush()
            os.fsync(f.fileno())
        for versuch in range(DATEI_VERSUCHE):
            try:
                os.replace(tmp, pfad)
                break
            except PermissionError:
                if versuch == DATEI_VERSUCHE - 1:
                    raise
                time.sleep(DATEI_PAUSE_S * 2 ** versuch)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def json_schreiben(pfad, daten):
    atomar(pfad, json.dumps(daten, ensure_ascii=True, sort_keys=True).encode())


# Netz-Aufrufe: weniger als 1 Byte je Sekunde ueber 60 s beendet den Abruf
# (Quelle: BAUCH, git-Einstellung laut git-config-Doku; wirkt bei http/https).
# Folge: nur ein stummer Abruf endet und laeuft in die vorhandene Wiederholung
# bzw. Fehlermeldung, ein fliessender nie.
NETZ_BEFEHLE = ('fetch', 'push', 'ls-remote', 'clone')
STUMM_ENDE = ('-c', 'http.lowSpeedLimit=1', '-c', 'http.lowSpeedTime=60')


def git(wo, *args, eingabe=None, env=None):
    umgebung = dict(os.environ)
    # Ein geerbter Index oder fremdes GIT_DIR darf nie das Ziel aendern.
    for key in ('GIT_INDEX_FILE', 'GIT_DIR', 'GIT_WORK_TREE'):
        umgebung.pop(key, None)
    umgebung.update({'GIT_TERMINAL_PROMPT': '0', 'GIT_PAGER': 'cat'})
    if env is not None:
        umgebung.update(env)
    kwargs = {'input': eingabe} if eingabe is not None else {'stdin': subprocess.DEVNULL}
    befehl = next(str(a) for a in args if not str(a).startswith('-') and '=' not in str(a))
    netz = STUMM_ENDE if befehl in NETZ_BEFEHLE else ()
    r = subprocess.run(['git', '-c', 'core.longpaths=true', *netz, '-C', str(wo), *map(str, args)],
                       capture_output=True, env=umgebung, **kwargs,
                       **({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}))
    if r.returncode:
        # Git kann z.B. eine URL mit Zugangsdaten ausgeben. Nie stderr uebernehmen.
        raise TransportFehler('Git-Schritt fehlgeschlagen: ' + befehl +
                              ' (Exit ' + str(r.returncode) + ')')
    return r.stdout


def textgit(wo, *args, **kwargs):
    return git(wo, *args, **kwargs).decode('utf-8').strip()


@contextmanager
def mit_index_kopie(wo, *, kopieren=True):
    """Privater Index; nur sein Pfad geht in die bereinigte Git-Umgebung.

    Ergebnis-Commits beginnen ohne Kopie und setzen ihren eigenen Basisbaum.
    """
    with tempfile.TemporaryDirectory(prefix='ks-index-') as tmp:
        env = {'GIT_INDEX_FILE': str(Path(tmp) / 'index')}
        if kopieren:
            index = Path(textgit(wo, 'rev-parse', '--path-format=absolute', '--git-path', 'index'))
            # Git erkennt racy Statdaten am Index-Zeitstempel, nicht am Kopierzeitpunkt.
            shutil.copy2(index, env['GIT_INDEX_FILE'])
        yield env


def summe(daten):
    return hashlib.sha256(daten).hexdigest()


def sicherer_pfad(wurzel, relativ):
    p = Path(relativ)
    if p.is_absolute() or '..' in p.parts or not p.parts or p.parts[0].lower() == '.git':
        raise PaketFehler('Paket: ungueltiger Pfad')
    ziel = Path(wurzel) / p
    teil = Path(wurzel)
    for name in p.parts:
        teil = teil / name
        if teil.is_symlink():
            raise PaketFehler('Symlink nicht transportierbar: ' + str(relativ))
    if not ziel.resolve().is_relative_to(Path(wurzel).resolve()):
        raise PaketFehler('Paketpfad verlaesst Arbeitskopie')
    return ziel


def dateien(wo):
    """Versionierte und nicht ignorierte neue Dateien, NUL-sicher."""
    aus = git(wo, 'ls-files', '-z', '--cached', '--others', '--exclude-standard')
    return sorted(set(p.decode('utf-8') for p in aus.split(b'\0') if p))


def inhalte(wo, pfade, *, baum=None, weitere=()):
    # Beim Ergebnis bestimmt der Git-Baum, was geloescht ist, nicht is_file():
    # Windows kann eine vorhandene lange Datei fuer Python unsichtbar machen.
    vorhanden = None if baum is None else {p.decode('utf-8') for p in git(
        wo, 'ls-tree', '-r', '--name-only', '-z', baum).split(b'\0') if p}
    if vorhanden is not None:
        vorhanden.update(weitere)
    out = {}
    for p in pfade:
        voll = sicherer_pfad(wo, p)
        if voll.is_symlink():
            raise TransportFehler('Symlink nicht transportierbar: ' + p)
        if (p in vorhanden if vorhanden is not None else voll.is_file()):
            try:
                if voll.stat().st_size > DATEI_GRENZE:
                    raise TransportFehler('Datei ueber 100 MiB (GitHub-Grenze; E7): ' + p)
                out[p] = voll.read_bytes()
            except OSError as exc:
                raise TransportFehler('Ergebnisdatei nicht lesbar: ' + p) from exc
    return out


def prozess_ende(code):
    """Windows-Prozesscodes sind DWORD, nicht signed C-int wie bei sys.exit."""
    sys.stdout.flush()
    sys.stderr.flush()
    if os.name == 'nt' and code > 0x7fffffff:
        import ctypes
        ctypes.windll.kernel32.ExitProcess(ctypes.c_uint32(code))
    raise SystemExit(code)


def projekt_testlauf(test, zaehlen, beleg):
    """Test und Zaehler im selben Stand; Startfehler bleiben korrigierbares Rot."""
    import ticket_sitzung as ts
    try:
        p = subprocess.run(test, stdin=subprocess.DEVNULL, capture_output=True)
    except OSError as exc:
        mangel = 'ABBRUCH: Testbefehl nicht startbar: ' + type(exc).__name__
        atomar(beleg, json.dumps([None, mangel]).encode())
        print(mangel, file=sys.stderr, flush=True)
        return 2
    sys.stdout.buffer.write(p.stdout)
    sys.stderr.buffer.write(p.stderr)
    roh = p.stdout.decode('utf-8', 'replace') + '\n' + p.stderr.decode('utf-8', 'replace')
    anzahl, mangel = ts._fremd_pruefe_testlauf(p.returncode, roh, zaehlen, Path.cwd())
    atomar(beleg, json.dumps([anzahl, mangel]).encode())
    return p.returncode


def beiwerk(pfad):
    p = Path(pfad)
    return any(t in ('__pycache__', '.pytest_cache', 'node_modules') for t in p.parts) or p.suffix == '.pyc'


def nutzdateien(ordner, *, beiwerk_auslassen=True):
    """Dateinamen rekursiv, ohne Git-Verwaltung (auch .git-Dateien)."""
    for basis, dirs, namen in os.walk(ordner):
        if any(n.lower() == '.git' for n in dirs + namen):
            print('[verteiler] Git-Verwaltung ausgelassen: ' + str(basis), file=sys.stderr, flush=True)
        dirs[:] = [d for d in dirs if d.lower() != '.git' and
                   (not beiwerk_auslassen or not beiwerk(d))]
        for name in namen:
            if name.lower() != '.git' and (not beiwerk_auslassen or not beiwerk(name)):
                yield Path(basis) / name


def git_ordner(wo, *, ignorierte=True):
    """Worker: auch ignorierte Repos; Ticket: nur von add erfasste Repos/Gitlinks."""
    if not ignorierte:
        # Ohne --directory liefert Git nur eingebettete Repos als Ordnerpfad.
        # Git selbst filtert ignorierte Unterbaeume, auch unter neuen Ordnern.
        # Kein Walk im Ticket: dort koennen tausende ignorierte Testklone liegen.
        repos = {p.decode('utf-8').rstrip('/') for p in git(
            wo, 'ls-files', '--others', '--exclude-standard', '-z').split(b'\0')
            if p.endswith(b'/') and (Path(wo) / p.decode('utf-8') / '.git').exists()}
        repos.update(zeile.split(b'\t', 1)[1].decode('utf-8') for zeile in git(
            wo, 'ls-files', '--stage', '-z').split(b'\0') if zeile.startswith(b'160000 '))
        return sorted(repos)
    kandidaten = set()
    for optionen in ((), ('--ignored',)):
        for roh in git(wo, 'ls-files', '--others', '--directory', '--exclude-standard',
                       *optionen, '-z').split(b'\0'):
            if roh:
                p = Path(wo) / roh.decode('utf-8').rstrip('/')
                rel = p.relative_to(wo).as_posix()
                if p.is_dir() and rel != '_runtime/verteiler' and not rel.startswith('_runtime/verteiler/'):
                    kandidaten.add(p)
    for zeile in git(wo, 'ls-files', '--stage', '-z').split(b'\0'):
        if zeile.startswith(b'160000 '):
            kandidaten.add(Path(wo) / zeile.split(b'\t', 1)[1].decode('utf-8'))
    repos = set()
    for p in kandidaten:
        for basis, dirs, namen in os.walk(p):
            if '.git' in dirs or '.git' in namen:
                repos.add(Path(basis).relative_to(wo).as_posix())
                dirs[:] = []
            else:
                dirs[:] = [d for d in dirs if d not in ('__pycache__', '.pytest_cache') and
                           (Path(basis) / d).relative_to(wo).as_posix() != '_runtime/verteiler']
    return sorted(repos)


def index_baum(wo, env, ausgelassen=(), *, pflicht=None):
    """Roh-Baum im privaten Index; eingebettete Repos sind normale Nutzdateien."""
    repos = git_ordner(wo)
    ignoriert = [p.decode('utf-8').rstrip('/') for p in git(
        wo, 'ls-files', '--others', '--ignored', '--exclude-standard', '--directory', '-z').split(b'\0') if p]
    ausschluss = [p for p in repos if not any(p == i or p.startswith(i + '/') for i in ignoriert)]
    leer = textgit(wo, 'mktree', eingabe=b'')
    git(wo, '--attr-source=' + leer, '-c', 'core.autocrlf=false',
        'add', '-A', '--', '.', *(':(exclude)' + p for p in ausschluss), env=env)
    pfade = sorted({p.relative_to(wo).as_posix() for repo in repos
                    for p in nutzdateien(Path(wo) / repo, beiwerk_auslassen=pflicht is not None)
                    if p.relative_to(wo).as_posix() not in ausgelassen and
                    (pflicht is None or
                     not any(repo == i or repo.startswith(i + '/') for i in ignoriert)
                     or genannt(p.relative_to(wo).as_posix(), pflicht))})
    if pfade:
        blobs = textgit(wo, 'hash-object', '-w', '--no-filters', '--stdin-paths',
                        eingabe=('\n'.join(json.dumps((Path(wo) / p).as_posix(), ensure_ascii=False)
                                           for p in pfade) + '\n').encode()).splitlines()
        zeilen = b''.join(('100644 ' + blob + '\t' + p).encode() + b'\0'
                          for p, blob in zip(pfade, blobs))
        git(wo, 'update-index', '-z', '--index-info', eingabe=zeilen, env=env)
    return textgit(wo, 'write-tree', env=env)


def unterschied(wo, vorher, nachher):
    return set(p.decode('utf-8') for p in git(
        wo, 'diff-tree', '--no-commit-id', '--no-renames', '--name-only',
        '-r', '-z', vorher, nachher).split(b'\0') if p)


def commit(wo, daten, eltern, *, basis=None, schnappschuss=False):
    """Eigener Index: Schnappschuss kopiert den echten Index samt Statdaten.

    add ohne Attribute/Autocrlf behaelt unveraenderte Blobs. Nur Aenderungen
    und ignorierte Beigaben werden als eingefrorene Roh-Bytes geschrieben.
    Ergebnis-Commits setzen ausschliesslich ihr Delta auf basis auf.
    """
    with mit_index_kopie(wo, kopieren=schnappschuss) as env:
        tmp = Path(env['GIT_INDEX_FILE']).parent
        if schnappschuss:
            repos = git_ordner(wo, ignorierte=False)
            if repos:
                raise TransportFehler('Eigenes Git-Repo beim Packen: ' + ', '.join(repos))
            # Racy Statdaten duerfen CRLF nicht als Inhaltsaenderung behandeln.
            # Git prueft hier mit den echten Checkout-Regeln, aber nur am Kopie-Index.
            # --no-optional-locks markiert den Leseaufruf; diff bleibt nur durch
            # GIT_INDEX_FILE sicher, denn es frischt auch mit dieser Option auf.
            geaendert = set(git(wo, '--no-optional-locks', 'diff', '--name-only', '-z', env=env).split(b'\0'))
            original = {}
            # Ein vorgemerkter Blob ist nicht die Platte. Wo die Platte wieder
            # HEAD gleicht, muss HEAD statt des vorgemerkten Blobs reisen.
            head_eintraege = {}
            for zeile in git(wo, 'ls-tree', '-r', '-z', eltern[0]).split(b'\0'):
                if zeile:
                    kopf, name = zeile.split(b'\t', 1)
                    modus, _art, blob = kopf.split()
                    head_eintraege[name] = modus + b' ' + blob + b'\t' + name + b'\0'
            platte_delta = set(git(wo, '--no-optional-locks', 'diff', 'HEAD', '--name-only', '-z', env=env).split(b'\0'))
            for zeile in git(wo, 'ls-files', '--stage', '-z', env=env).split(b'\0'):
                if zeile:
                    kopf, name = zeile.split(b'\t', 1)
                    modus, blob, stufe = kopf.split()
                    if stufe != b'0':
                        raise TransportFehler('Ungelesster Index-Konflikt: ' + name.decode('utf-8'))
                    if name not in platte_delta and name in head_eintraege:
                        original[name] = head_eintraege[name]
                        geaendert.discard(name)
                    else:
                        original[name] = modus + b' ' + blob + b'\t' + name + b'\0'
            leer = textgit(wo, 'mktree', eingabe=b'')
            git(wo, '--attr-source=' + leer, '-c', 'core.autocrlf=false', 'add', '-A', '--', '.', env=env)
            sauber = b''.join(zeile for name, zeile in original.items() if name not in geaendert)
            if sauber:
                git(wo, 'update-index', '-z', '--index-info', eingabe=sauber, env=env)
            baum = textgit(wo, 'write-tree', env=env)
            namen = dateien(wo)
            # Nur gelesene Aenderungen/Beigaben nachpruefen, nie den Bestand.
            for name in sorted(daten):
                if name.startswith(META + '/'):
                    continue
                voll = sicherer_pfad(wo, name)
                roh = voll.read_bytes() if voll.is_file() else None
                if voll.is_symlink() or roh != daten.get(name):
                    raise TransportFehler('Datei waehrend Packen geaendert: ' + name)
            delta = unterschied(wo, eltern[0], baum)
            for name in delta:
                if name not in daten:
                    raise TransportFehler('Datei waehrend Packen geaendert: ' + name)
                roh = daten[name]
                if roh is not None and (name.encode('utf-8') in geaendert or
                                        name.encode('utf-8') not in original) and lesen(wo, baum, name) != roh:
                    raise TransportFehler('Datei waehrend Schnappschuss geaendert: ' + name)
            # Ignorierte Beigaben sind nicht im add; sonst nur das Delta anfassen.
            daten = {p: d for p, d in daten.items() if p in delta or p not in namen}
        else:
            git(wo, 'read-tree', '--empty' if basis is None else basis, env=env)
        vorhanden = [(name, roh) for name, roh in sorted(daten.items()) if roh is not None]
        dateipfade = []
        for nr, (_name, roh) in enumerate(vorhanden):
            pfad = Path(tmp) / ('blob-' + str(nr))
            atomar(pfad, roh)
            # Git akzeptiert C-gequotete UTF-8-Pfade (auch bei Leerzeichen).
            dateipfade.append(json.dumps(pfad.as_posix(), ensure_ascii=False))
        blobs = []
        if dateipfade:
            blobs = textgit(wo, 'hash-object', '-w', '--no-filters', '--stdin-paths',
                            eingabe=('\n'.join(dateipfade) + '\n').encode()).splitlines()
        if len(blobs) != len(vorhanden):
            raise OSError('Git hat nicht alle eingefrorenen Blobs bestaetigt')
        modi = {}
        for eintrag in git(wo, 'ls-tree', '-r', '-z', eltern[0]).split(b'\0'):
            if eintrag:
                kopf, name = eintrag.split(b'\t', 1)
                modi[name.decode('utf-8')] = kopf.split()[0].decode('ascii')
        zeilen = []
        for (name, _roh), blob in zip(vorhanden, blobs):
            modus = modi[name] if name in modi and modi[name] != '160000' else '100644'
            zeilen.append((modus + ' ' + blob + '\t' + name).encode('utf-8') + b'\0')
        for name, roh in sorted(daten.items()):
            if roh is None:
                zeilen.append(('0 ' + '0' * len(eltern[0]) + '\t' + name).encode('utf-8') + b'\0')
        if zeilen:
            git(wo, 'update-index', '-z', '--index-info', eingabe=b''.join(zeilen), env=env)
        baum = textgit(wo, 'write-tree', env=env)
    args = ['commit-tree', baum]
    for elter in eltern:
        args += ['-p', elter]
    ident = {'GIT_AUTHOR_NAME': 'KS Verteiler', 'GIT_AUTHOR_EMAIL': 'verteiler@localhost',
             'GIT_COMMITTER_NAME': 'KS Verteiler', 'GIT_COMMITTER_EMAIL': 'verteiler@localhost'}
    return textgit(wo, *args, eingabe=b'KS Auftrag\n', env=ident)


def modul(klon, name, relativ):
    pfad = sicherer_pfad(klon, relativ)
    spec = importlib.util.spec_from_file_location(name, pfad)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def schutz(klon):
    skripte = str(Path(klon).resolve() / 'scripts')
    sys.path.insert(0, skripte)
    scanner = modul(klon, '_verteiler_scan', 'scripts/secret_scan.py')
    namen = modul(klon, '_verteiler_namen', 'scripts/hooks/checks/secret.py')
    return scanner.scan_text, namen._is_secret


def pruefen(daten, scan, geheim):
    treffer = []
    for p, roh in daten.items():
        # Name immer VOR dem Inhalt pruefen. Kein Fund-Inhalt verlaesst diese Funktion.
        if geheim(p) or scan(roh.decode('utf-8', 'replace'), source=p, immer_fenster=True):
            treffer.append(p)
        if len(roh) > DATEI_GRENZE:
            raise TransportFehler('Datei ueber 100 MiB (GitHub-Grenze; E7): ' + p)
    return sorted(treffer)


def lesen(wo, ref, pfad):
    return git(wo, 'show', ref + ':' + pfad)


def ersetzen(text, karte):
    # Ein Durchgang ueber das Original: Ersetztes wird nie erneut getroffen.
    varianten = {}
    for alt, neu in karte.items():
        posix = alt.replace('\\', '/')
        insensitive = os.name == 'nt' or bool(re.match(r'^[A-Za-z]:', posix))
        # Originalzeichen erhalten: casefold kann z.B. ss statt scharfem s
        # erzeugen. Gross-/Kleinschreibung regelt allein das Regex-Flag.
        varianten[posix] = (neu.replace('\\', '/'), insensitive)
    muster = []
    ziele = {}
    for p in sorted(varianten, key=len, reverse=True):
        neu, insensitive = varianten[p]
        for windows in (False, True):
            name = 'pfad' + str(len(ziele))
            trenner = 'trenner' + str(len(ziele))
            teile = [re.escape(teil) for teil in p.split('/')]
            form = re.escape(p)
            if windows:
                if len(teile) == 1:
                    continue
                # Beliebige JSON-Maskierungstiefe: ersten Trenner erfassen,
                # alle weiteren exakt gleich; keine Tiefen-Liste/Decodierung.
                form = teile[0] + '(?P<' + trenner + r'>\\+)' + (
                    '(?P=' + trenner + ')').join(teile[1:])
            if insensitive:
                form = '(?i:' + form + ')'
            muster.append('(?P<' + name + '>' + form + ')')
            ziele[name] = (neu, trenner if windows else None)
    if not muster:
        return text
    muster = '(?:' + '|'.join(muster) + ')'
    # Satzende ist erlaubt, Punkt als Teil eines Nachbarordners aber nicht.
    muster += r'''(?=$|[/\\\s"'<>`|,;:!?)\]}]|\.(?=$|\s|["'`<>]))'''
    def ziel(treffer):
        neu, trenner = ziele[treffer.lastgroup]
        return neu.replace('/', treffer.group(trenner)) if trenner else neu
    return re.sub(muster, ziel, text)


def holen(wo, server, ref):
    # Kein FETCH_HEAD: auch parallele Vertreter im selben Ticket sind getrennt.
    lokal = 'refs/ks-holen/' + uuid.uuid4().hex
    git(wo, 'fetch', '-q', '--no-write-fetch-head', server, ref + ':' + lokal)
    return textgit(wo, 'rev-parse', lokal)


def _git_baum(pfad):
    p = Path(pfad).resolve()
    return any((elter / '.git').exists() for elter in (p, *p.parents))


def _blind_anlegen():
    basis = Path(tempfile.gettempdir()).resolve()
    while _git_baum(basis):
        basis = basis.parent
    ziel = Path(tempfile.mkdtemp(prefix='ks-blind-', dir=basis))
    if _git_baum(ziel):
        raise TransportFehler('Blinde Kopie liegt in einem Git-Baum: ' + str(ziel))
    return ziel


def _status(pfad, **felder):
    json_schreiben(pfad, felder)


def _raeumen(kopie):
    def schreibschutz_aufheben(funktion, pfad, fehler):
        if not isinstance(fehler, PermissionError):
            raise fehler
        os.chmod(pfad, stat.S_IWRITE | stat.S_IREAD)
        funktion(pfad)
    shutil.rmtree(kopie, onexc=schreibschutz_aufheben)


def genannt(name, ziele):
    """Wurzelangaben sind Arbeitsorte, keine pauschale Ausgabe-Erlaubnis."""
    return any(z not in ('', '.', '/') and
               (name == z or name.startswith(z.rstrip('/') + '/')) for z in ziele)


def _ignorierte_aufnehmen(kopie, env, *, geschuetzt=(), ziele=(), scan=None, geheim=None,
                          ausgelassen=None, nur_genannte=False):
    """Steuer-Nutzdateien erhalten; nur im Projekt auf genannte Ziele begrenzen.

    Mitgereiste und genannte Dateien sind Pflicht: ungeeignet scheitert laut.
    Unbenannte grosse/verknuepfte Nebenprodukte bleiben auf dem Worker.
    Die Groessenentscheidung faellt auch ohne Scanner vor Lesen und Git add.
    """
    namen, funde = [], []
    if ausgelassen is None:
        ausgelassen = {}
    repos = git_ordner(kopie)
    kandidaten = set()
    for roh in git(kopie, 'ls-files', '--others', '--ignored', '--exclude-standard', '-z').split(b'\0'):
        if roh:
            p = roh.decode('utf-8').rstrip('/')
            if p in repos:
                kandidaten.update(f.relative_to(kopie).as_posix() for f in nutzdateien(
                    kopie / p, beiwerk_auslassen=nur_genannte))
            else:
                kandidaten.add(p)
    for name in sorted(kandidaten):
        p = Path(name)
        if (p.parts[0] == META or p.suffix == '.pyc' or
                any(teil in ('__pycache__', '.pytest_cache') for teil in p.parts) or
                (nur_genannte and 'node_modules' in p.parts)):
            continue
        voll = kopie / p
        pflicht = name in geschuetzt or genannt(name, ziele)
        grund = ('Symlink' if voll.is_symlink() else
                 'Datei ueber 100 MiB (GitHub-Grenze; E7)' if voll.is_file() and
                 voll.stat().st_size > DATEI_GRENZE else '')
        if grund:
            if pflicht:
                raise TransportFehler(grund + ': ' + name)
            ausgelassen[name] = grund
            if scan is None:
                continue
            # Auch zurueckbleibende Dateien haben keinen Geheimnis-Freibrief.
            # Zeilenweise mit Vorgaenger: unveraenderter Scanner inkl. Split-Pass,
            # keine gekappte Stichprobe und kein erneutes Lesen des Bestands.
            if geheim(str(voll)):
                funde.append(name)
            elif voll.is_symlink():
                if scan(os.readlink(voll), source=name, immer_fenster=True):
                    funde.append(name)
            else:
                with voll.open('r', encoding='utf-8', errors='replace') as datei:
                    vorher = ''
                    for zeile in datei:
                        if scan(vorher + zeile, source=name, immer_fenster=True):
                            funde.append(name)
                            break
                        vorher = zeile
            continue
        if nur_genannte and not pflicht:
            continue
        if p.parts[0] == '_runtime' or any(name.startswith(r + '/') for r in repos):
            continue
        namen.append(name.encode('utf-8'))
    if namen:
        leer = textgit(kopie, 'mktree', eingabe=b'')
        git(kopie, '--attr-source=' + leer, '-c', 'core.autocrlf=false',
            'add', '-f', '--pathspec-from-file=-', '--pathspec-file-nul',
            eingabe=b'\0'.join(namen) + b'\0', env=env)
    return ausgelassen, funde


@contextmanager
def _projekt_klonsperre(pfad, takt, pause):
    """OS-Sperre lebt nur so lange wie ihr Prozess, keine Sperrfrist."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with pfad.open('a+b') as datei:
        if datei.tell() == 0:
            datei.write(b'0')
            datei.flush()
        if os.name == 'nt':
            import msvcrt
            while True:
                try:
                    datei.seek(0)
                    msvcrt.locking(datei.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in (13, 36):
                        raise
                    pause(takt)
            try:
                yield
            finally:
                datei.seek(0)
                msvcrt.locking(datei.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(datei.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(datei.fileno(), fcntl.LOCK_UN)


def _projekt_kopie(projekt, a, kopie, pause):
    """Vollstaendiger dauerhafter Klon je origin, private Kopie je Auftrag."""
    basis = Path(a['worker_klon']).resolve().parent / 'projekt-klone'
    name = summe(projekt['origin'].encode())
    klon = basis / name
    bundle = sicherer_pfad(kopie, projekt['bundle'])
    if summe(bundle.read_bytes()) != projekt['bundle_summe']:
        raise PaketFehler('Projekt-Buendel: Pruefsumme falsch')
    with _projekt_klonsperre(basis / (name + '.lock'), a['puls_abstand_s'], pause):
        if not klon.exists():
            tmp = Path(tempfile.mkdtemp(prefix='klon-', dir=basis))
            try:
                git(basis, 'clone', '-q', '--no-checkout', '--', projekt['origin'], str(tmp))
                git(tmp, 'fetch', '-q', '--prune', '--no-write-fetch-head', 'origin',
                    '+refs/heads/*:refs/remotes/origin/*', '+refs/tags/*:refs/tags/*')
                tmp.rename(klon)
            finally:
                if tmp.exists():
                    _raeumen(tmp)
        if textgit(klon, 'config', '--get', 'remote.origin.url') != projekt['origin']:
            raise TransportFehler('Projekt-Klon passt nicht: origin abweichend')
        if textgit(klon, 'rev-parse', '--is-shallow-repository') != 'false':
            raise TransportFehler('Projekt-Klon passt nicht: flacher Klon')
        try:
            git(klon, 'bundle', 'verify', str(bundle))
            if projekt['origin_main'] is not None:
                git(klon, 'cat-file', '-e', projekt['origin_main'] + '^{commit}')
        except TransportFehler:
            # Systemgrenze origin: inzwischen veroeffentlichte Voraussetzungen
            # nachholen, niemals das Buendel oder einen eigenen Stand pushen.
            git(klon, 'fetch', '-q', '--prune', '--no-write-fetch-head', 'origin',
                '+refs/heads/*:refs/remotes/origin/*', '+refs/tags/*:refs/tags/*')
            git(klon, 'bundle', 'verify', str(bundle))
            # Ein inzwischen unveroeffentlichtes origin_main kann im Buendel
            # selbst stecken; erst nach dessen Import in der Auftragskopie setzen.
    ziel = Path(tempfile.mkdtemp(prefix='p-', dir=kopie.parent))
    try:
        git(ziel.parent, 'clone', '-q', '--shared', '--no-checkout', '--origin', 'ks-worker', str(klon), str(ziel))
        git(ziel, 'remote', 'add', 'origin', projekt['origin'])
        git(ziel, 'bundle', 'verify', str(bundle))
        # Nur unveroeffentlichte Geschichte im Buendel; Voraussetzungen im
        # vollstaendigen Projekt-Klon. Keine Projekt-Refs auf dem Transport-Server.
        git(ziel, 'fetch', '-q', '--no-write-fetch-head', str(bundle), '+refs/*:refs/ks-bundle/*')
        git(ziel, '-c', 'core.autocrlf=false', 'checkout', '-q', '--detach', projekt['eingabe'])
        git(ziel, 'reset', '-q', '--mixed', projekt['head'])
        if projekt['origin_main'] is not None:
            git(ziel, 'update-ref', 'refs/remotes/origin/main', projekt['origin_main'])
        git(ziel, 'config', '--local', 'core.longpaths', 'true')
        return ziel, klon
    except BaseException:
        _raeumen(ziel)
        raise


def _ignorierte_meldung(kopie, pflicht):
    """Nur tatsaechlich nicht mitgenommene Pfade, auf oberste Ordner verdichtet."""
    weg = set()
    for roh in git(kopie, 'ls-files', '--others', '--ignored', '--exclude-standard',
                   '--directory', '-z').split(b'\0'):
        if not roh:
            continue
        rel = roh.decode('utf-8').rstrip('/')
        if Path(rel).parts[0] == META or genannt(rel, pflicht):
            continue
        # Ein nur teilweise benannter Baum braucht einen genaueren Blick;
        # Paketbaeume ohne benannte Kinder nie einzeln traversieren.
        if any(z.startswith(rel + '/') for z in pflicht):
            namen = [p.decode('utf-8') for p in git(
                kopie, '--literal-pathspecs', 'ls-files', '--others', '--ignored',
                '--exclude-standard', '-z', '--', rel).split(b'\0') if p]
            if all(genannt(p, pflicht) for p in namen):
                continue
        teile = Path(rel).parts
        weg.add(teile[0] if len(teile) > 1 or roh.endswith(b'/') else '.')
    return sorted(weg)


def _projekt_baum(kopie, env, *, pflicht=(), scan=None, geheim=None, ausgelassen=None,
                  funde=None):
    """Beide Staende benutzen dieselbe Nebenprodukt- und Baum-Regel."""
    weg, gefunden = _ignorierte_aufnehmen(kopie, env, geschuetzt=pflicht, ziele=pflicht,
                                         scan=scan, geheim=geheim, ausgelassen=ausgelassen,
                                         nur_genannte=True)
    if funde is not None:
        funde.extend(gefunden)
    # Ignorierte Runtime-Dateien sind im Steuerbaum separat erfasst. Im Projekt
    # gehen benannte Runtime-Dateien ueber denselben eingefrorenen Roh-Index.
    runtime = [p.relative_to(kopie).as_posix() for p in nutzdateien(kopie / '_runtime')
               if p.is_file() and genannt(p.relative_to(kopie).as_posix(), pflicht)
               and p.relative_to(kopie).as_posix() not in weg]
    if runtime:
        leer = textgit(kopie, 'mktree', eingabe=b'')
        git(kopie, '--attr-source=' + leer, '-c', 'core.autocrlf=false', 'add', '-f',
            '--pathspec-from-file=-', '--pathspec-file-nul',
            eingabe=b'\0'.join(p.encode() for p in runtime) + b'\0', env=env)
    return index_baum(kopie, env, weg, pflicht=pflicht)


def ausfuehren(angaben, *, pause=time.sleep):
    """75 Last, 76 Holen/Anlegen, 77 Einrichtung; nur VOR Modellstart.

    Nach Modellstart auch bei eigenem Fehler immer 0.

    angaben: Auftrag, Server, Eingabe-Ref, Worker-Klon, Arbeitsordner,
    Status-Datei, eingereicht und puls_abstand_s sind Pflichtfelder.
    """
    a = dict(angaben)
    orte = ('KS_WORKER_KLON', 'KS_WORKER_ARBEIT')
    if any(name in os.environ for name in orte):
        if not all(name in os.environ and Path(os.environ[name]).is_absolute() for name in orte):
            print('Worker-Einrichtung unbrauchbar: beide eigenen Orte muessen absolut sein', file=sys.stderr)
            return 77
        a.update(worker_klon=os.environ['KS_WORKER_KLON'], arbeitsordner=os.environ['KS_WORKER_ARBEIT'])
        a['status_datei'] = str(Path(a['arbeitsordner']) / 'status' / (a['auftrag'] + '.json'))
    alloc = os.environ['NOMAD_ALLOC_ID']
    rechner = socket.gethostname()
    status = Path(a['status_datei'])
    kopie = Path(a['arbeitsordner'])
    # Jeder Lauf bekommt eine eigene Kopie. Bestehende Kopien nie ersetzen/loeschen.
    platz = None
    sk = None
    begonnen = False
    geschoben = False
    eigene_kopie = None
    blind_kopien = []
    projekt_kopie = None
    projekt_klon = None
    paketphase = False
    texte_lesen = False
    eingerichtet = False
    karte = {}
    try:
        scan, geheim = schutz(a['worker_klon'])
        sk = modul(a['worker_klon'], '_verteiler_start', 'scripts/startkoordination.py')
        eingerichtet = True
        # Nomad kann nach kurzem Client-Ausfall dieselbe Zuweisung neu starten.
        # Ein bereits abgeliefertes Ergebnis gilt fuer genau diese Eingabe.
        ref = 'refs/ks-auftrag/' + a['auftrag'] + '/' + alloc
        if textgit(a['worker_klon'], 'ls-remote', a['server'], ref):
            # Ref-Nachweis gilt auch bei einem defekten Beobachtungsmedium.
            try:
                _status(status, zustand='fertig', grund='Ergebnis war schon abgeliefert',
                        rechner=rechner, zuweisung=alloc, kopie=str(kopie), ref=ref)
            except OSError:
                print('[verteiler] Ergebnis nachgewiesen; Endstatus nicht schreibbar',
                      file=sys.stderr, flush=True)
            return 0
        if 'lauf' in a:
            platz = sk.anfragen('graph_pytest', a['auftrag'], ohne_warten=True,
                                eingereicht=a['eingereicht'])
        else:
            platz = sk.anfragen('helfer' if a['helfer_lauf'] else 'cli_adapter', a['auftrag'], ohne_warten=True,
                                eingereicht=a['eingereicht'])
        if platz is None:
            _status(status, zustand='abgelehnt', grund='Last-Warteschlange voll',
                    rechner=rechner, zuweisung=alloc, kopie=str(kopie))
            return 75
        kopie.mkdir(parents=True, exist_ok=True)
        # mkdtemp reserviert atomar einen kurzen eindeutigen Namen (w- + 8).
        kopie = Path(tempfile.mkdtemp(prefix='w-', dir=kopie))
        eigene_kopie = kopie
        git(kopie.parent, 'clone', '-q', '--shared', '--no-checkout',
            '--origin', 'ks-worker', a['worker_klon'], str(kopie))
        git(kopie, 'config', '--local', 'core.longpaths', 'true')
        eingabe = holen(kopie, a['server'], a['eingabe_ref'])
        paketphase = True
        try:
            roh = lesen(kopie, eingabe, META + '/auftrag.json')
        except TransportFehler as exc:
            raise PaketFehler('Auftrag im Paket unlesbar') from exc
        paket = json.loads(roh)
        git(kopie, 'remote', 'add', 'origin', paket['origin'])
        if paket['origin_main'] is not None:
            try:
                git(kopie, 'cat-file', '-e', paket['origin_main'] + '^{commit}')
            except TransportFehler:
                holen(kopie, a['server'], a['main_ref'])
            git(kopie, 'update-ref', 'refs/remotes/origin/main', paket['origin_main'])
        if paket['arbeits_rel'] != '.':
            sicherer_pfad(kopie, paket['arbeits_rel'])
        git(kopie, '-c', 'core.autocrlf=false', 'checkout', '-q', '--detach', eingabe)
        # Erst Roh-Schnappschuss auschecken, dann HEAD/Index zuruecksetzen.
        git(kopie, 'reset', '-q', '--mixed', paket['head'])
        atomar(kopie / '.git/info/exclude', ('/' + META + '/\n').encode())
        karte = {paket['ticket_ordner']: str(kopie).replace('\\', '/')}
        if 'projekt' in paket:
            projekt_kopie, projekt_klon = _projekt_kopie(paket['projekt'], a, kopie, pause)
            karte[paket['projekt']['ticket_ordner']] = projekt_kopie.as_posix()
        beigabe_texte = []
        for nr, beigabe in enumerate(paket['beigaben']):
            if beigabe['blind']:
                ziel = _blind_anlegen()
                blind_kopien.append(ziel)
            elif paket['blind_ordner'] is not None and Path(beigabe['quelle']).is_relative_to(Path(paket['blind_ordner'])):
                # Das Workspace steht vor seinen Papieren in der Paketliste.
                basis = Path(karte[paket['blind_ordner']])
                papier = basis / Path(beigabe['quelle']).relative_to(Path(paket['blind_ordner']))
                ziel = papier.parent if beigabe['datei'] else papier
            else:
                ziel = kopie / META / 'beigaben' / str(nr)
            for rel, b64 in beigabe['dateien'].items():
                atomar(sicherer_pfad(ziel, rel), base64.b64decode(b64))
            karte[beigabe['quelle']] = str(ziel).replace('\\', '/')
            if beigabe['datei']:
                karte[beigabe['quelle']] += '/' + beigabe['datei']
                if beigabe['text']:
                    beigabe_texte.append(ziel / beigabe['datei'])
        # Nur bekannte Text-Eingaben umschreiben; keine binaeren Quelldateien.
        projekt_texte = ([] if projekt_kopie is None else
                          [sicherer_pfad(projekt_kopie, p) for p in paket['projekt']['texte']])
        for voll in [sicherer_pfad(kopie, p) for p in paket['texte']] + beigabe_texte + projekt_texte:
            texte_lesen = True
            text = voll.read_text(encoding='utf-8')
            texte_lesen = False
            atomar(voll, ersetzen(text, karte).encode('utf-8'))
        # Transport hat keine Clean-/Smudge-Filter. eol=crlf explizit anwenden.
        namen = dateien(kopie)
        if namen:
            attrs = git(kopie, 'check-attr', '-z', '--stdin', 'eol',
                        eingabe=b'\0'.join(n.encode() for n in namen) + b'\0').split(b'\0')
            for i in range(0, len(attrs) - 2, 3):
                if attrs[i + 2] == b'crlf':
                    voll = sicherer_pfad(kopie, attrs[i].decode('utf-8'))
                    if voll.is_file():
                        atomar(voll, voll.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
        # Die Kopie ist je Auftrag/Zuweisung eindeutig; der private Index
        # bleibt bei Fehlern mit ihr liegen und wird nur mit ihr aufgeraeumt.
        index_env = {'GIT_INDEX_FILE': str(kopie / '.git/ks-verteiler-index')}
        # Auch die Worker-Basis muss gleichsekundige Aenderungen neu lesen.
        shutil.copy2(kopie / '.git/index', index_env['GIT_INDEX_FILE'])
        mitgereist = {p.decode('utf-8') for p in git(
            kopie, 'ls-tree', '-r', '--name-only', '-z', eingabe).split(b'\0') if p}
        _ignorierte_aufnehmen(kopie, index_env, geschuetzt=mitgereist)
        vorher = index_baum(kopie, index_env)
        if projekt_kopie is not None:
            projekt_env = {'GIT_INDEX_FILE': str(projekt_kopie / '.git/ks-verteiler-index')}
            shutil.copy2(projekt_kopie / '.git/index', projekt_env['GIT_INDEX_FILE'])
            projekt_pflicht = (set(paket['projekt']['summen']) |
                               set(paket['projekt']['ausgabe_ziele']) |
                               set(paket['projekt']['genannte_ziele'])) - {'.'}
            projekt_vorher = _projekt_baum(projekt_kopie, projekt_env, pflicht=projekt_pflicht)
        runtime = kopie / '_runtime'
        # Nur mitgereiste Runtime-Eingaben nach der Umschreibung erfassen.
        # Kein Lesen des unveraenderten Repo-Bestands.
        runtime_vorher = {p.relative_to(kopie).as_posix(): summe(p.read_bytes())
                          for p in nutzdateien(runtime, beiwerk_auslassen=False)
                          if p.is_file()} if runtime.exists() else {}
        befehl = [ersetzen(arg, karte) for arg in paket['argv']]
        if befehl[0] == '@python':
            befehl[0] = sys.executable
        if any(Path(arg).name == 'cli_adapter.py' for arg in befehl) and 'run' in befehl:
            befehl += ['--puls-datei', str(kopie / '_runtime/verteiler-worker-puls.json')]
        env = dict(os.environ, KS_VERTEILER_WORKER='1')
        if 'lauf' in paket:
            for name, wert in paket['lauf']['umgebung'].items():
                if wert is None:
                    env.pop(name, None)
                else:
                    env[name] = ersetzen(wert, karte)
            for rel in paket['lauf']['ergebnisse']:
                sicherer_pfad(kopie, rel).parent.mkdir(parents=True, exist_ok=True)
        # Die Worker-Orte dienen nur dem Einlass, niemals dem Modell oder
        # seinen Tests: deren eigene Worker muessen Wegwerf-Orte verwenden.
        for name in orte:
            env.pop(name, None)
        if 'KS_FAKE_CLI' in env:
            env['KS_FAKE_CLI'] = ersetzen(env['KS_FAKE_CLI'], karte)
        _status(status, zustand='laeuft',
                grund='Testlauf laeuft' if 'lauf' in paket else 'Adapter laeuft',
                rechner=rechner, zuweisung=alloc, kopie=str(kopie),
                projekt_klon=None if projekt_klon is None else str(projekt_klon))
        arbeitsordner = (Path(ersetzen(paket['arbeitsordner'], karte))
                        if 'projekt' in paket else kopie / paket['arbeits_rel'])
        arbeitsordner.mkdir(parents=True, exist_ok=True)
        # Ab HIER darf keine Exception einen Neustart des Modell-Laufs ausloesen.
        begonnen = True
        try:
            lauf = subprocess.run(befehl, cwd=arbeitsordner, env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True,
                                  **({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}))
        except OSError as exc:
            if 'lauf' not in paket:
                raise
            lauf = subprocess.CompletedProcess(befehl, 2, b'',
                ('ABBRUCH: Testbefehl nicht startbar: ' + type(exc).__name__ + '\n').encode())
        stdout, stderr = lauf.stdout, lauf.stderr
        repos = git_ordner(kopie)
        if repos:
            stderr += ('\n[verteiler] Git-Verwaltung ausgelassen: ' + ', '.join(repos)).encode()
        geschuetzt = {p.decode('utf-8') for p in git(
            kopie, 'ls-tree', '-r', '--name-only', '-z', eingabe).split(b'\0') if p}
        ausgelassen, neben_funde = _ignorierte_aufnehmen(
            kopie, index_env, geschuetzt=geschuetzt, ziele=paket['genannte_ziele'],
            scan=scan, geheim=geheim)
        # Fundorte stehen strukturiert im Ergebnis. Die Uebernahme meldet sie
        # NACH der Pfaduebersetzung, auch bei binaerer lauf-Ausgabe.
        nachher_baum = index_baum(kopie, index_env, ausgelassen)
        aktuell = unterschied(kopie, vorher, nachher_baum)
        runtime_namen = {p.relative_to(kopie).as_posix() for p in nutzdateien(runtime, beiwerk_auslassen=False)
                         if p.relative_to(kopie).as_posix() not in ausgelassen} if runtime.exists() else set()
        aktuell.update(runtime_namen)
        aktuell.update(runtime_vorher)
        aktuell.difference_update(ausgelassen)
        namensfunde = neben_funde + [p for p in aktuell if geheim(str(kopie / p))]
        nachher = inhalte(kopie, [p for p in aktuell if not p.startswith(META + '/') and p not in namensfunde],
                          baum=nachher_baum, weitere=runtime_namen)
        delta = {p: nachher.get(p) for p in aktuell
                 if not p.startswith(META + '/') and p not in namensfunde and
                 (p not in runtime_vorher or nachher.get(p) is None or
                  summe(nachher[p]) != runtime_vorher[p])}
        projekt_dateien = {}
        projekt_ignoriert = []
        if projekt_kopie is not None:
            projekt_weg, projekt_funde = {}, []
            projekt_nachher = _projekt_baum(projekt_kopie, projekt_env, pflicht=projekt_pflicht,
                                            scan=scan, geheim=geheim, ausgelassen=projekt_weg,
                                            funde=projekt_funde)
            namensfunde.extend(projekt_funde)
            ausgelassen.update({projekt_kopie.as_posix() + '/' + p: grund
                                for p, grund in projekt_weg.items()})
            projekt_namen = unterschied(projekt_kopie, projekt_vorher, projekt_nachher)
            for p in projekt_namen:
                if p == META or p.startswith(META + '/'):
                    raise PaketFehler('Reservierter Projekt-Ergebnispfad')
            projekt_inhalte = inhalte(projekt_kopie, projekt_namen, baum=projekt_nachher)
            for p in sorted(projekt_namen):
                transportpfad = META + '/projekt_ergebnis/' + p
                delta[transportpfad] = projekt_inhalte.get(p)
                projekt_dateien[p] = None if delta[transportpfad] is None else True
            projekt_ignoriert = _ignorierte_meldung(projekt_kopie, projekt_pflicht)
            if projekt_ignoriert:
                stderr += ('\n[verteiler] Ignorierte Projekt-Ordner kommen nicht zurueck: ' +
                           ', '.join(projekt_ignoriert)).encode()
        zu_pruefen = {p: d for p, d in delta.items() if d is not None}
        zu_pruefen.update({'stdout': stdout, 'stderr': stderr})
        funde = sorted(set(namensfunde + pruefen(zu_pruefen, scan, geheim)))
        ergebnis = {'exit_code': lauf.returncode, 'stdout': stdout.decode('utf-8', 'replace'),
                    'stderr': stderr.decode('utf-8', 'replace'), 'grund': '', 'funde': funde,
                    'rechner': rechner, 'kopie': str(kopie), 'zuweisung': alloc,
                    'karte': karte, 'nebenprodukte': ausgelassen,
                    'dateien': {p: None if d is None else True
                                              for p, d in delta.items()}}
        if projekt_kopie is not None:
            ergebnis['projekt'] = {'dateien': projekt_dateien, 'kopie': projekt_kopie.as_posix(),
                                   'klon': str(projekt_klon)}
        if 'lauf' in paket and not funde:
            ergebnis['stdout_bytes'] = base64.b64encode(stdout).decode('ascii')
            ergebnis['stderr_bytes'] = base64.b64encode(stderr).decode('ascii')
        if funde:
            ergebnis.update(exit_code=3, stdout='', stderr='Geheimnis-Treffer: ' + ', '.join(funde),
                            grund='geheimnis', dateien={})
            if 'projekt' in ergebnis:
                ergebnis['projekt']['dateien'] = {}
        _ergebnis_schieben(a, kopie, eingabe, ergebnis, status, alloc, pause,
                          {} if funde else delta)
        geschoben = True
        if not funde and not ausgelassen:
            # Nachweis durch ls-remote in _ergebnis_schieben, niemals vorher.
            _raeumen(kopie)
            if projekt_kopie is not None:
                _raeumen(projekt_kopie)
            for blind_kopie in blind_kopien:
                _raeumen(blind_kopie)
        return 0
    except Exception as exc:
        # Prozess-Grenze: Nur eigene, inhaltsfreie Diagnosen im Wortlaut.
        # Fremdes str(exc) koennte Inhalt tragen.
        dauerhaft = not begonnen and (isinstance(exc, PaketFehler) or texte_lesen or
                    (paketphase and isinstance(exc, (ValueError, KeyError, TypeError, IndexError))
                     and not isinstance(exc, TransportFehler)))
        schritt = ('Unbrauchbares Paket' if dauerhaft else
                   'Workerfehler nach Modellstart' if begonnen else 'Holen/Anlegen/Einlass fehlgeschlagen')
        grund = schritt + ': ' + (str(exc) if isinstance(exc, TransportFehler) else type(exc).__name__)
        try:
            _status(status, zustand='eigener_fehler' if begonnen or dauerhaft else 'abgelehnt',
                    grund=grund + ' (' + type(exc).__name__ + ')', rechner=rechner,
                    zuweisung=alloc, kopie=str(kopie),
                    **({'projekt_kopie': projekt_kopie.as_posix()} if projekt_kopie is not None else {}))
        except Exception:
            # Volle Platte/kaputtes Statusmedium: auch das Fehlerlog darf keinen
            # zweiten Modellstart ausloesen. Vertreter erkennt beendet-ohne-Ref.
            pass
        if (begonnen or dauerhaft) and not geschoben and not isinstance(exc, ErgebnisRefBelegt):
            try:
                ergebnis = {'exit_code': 1, 'stdout': '', 'stderr': grund,
                            'grund': grund, 'funde': [], 'dateien': {}, 'karte': karte,
                            'rechner': rechner, 'kopie': str(kopie), 'zuweisung': alloc}
                if projekt_kopie is not None:
                    ergebnis['projekt'] = {'dateien': {}, 'kopie': projekt_kopie.as_posix(),
                                           'klon': str(projekt_klon)}
                _ergebnis_schieben(a, kopie, eingabe, ergebnis, status, alloc, pause, {})
            except Exception:
                # Auch ein kaputter Fehlerbericht darf den Modelllauf nie wiederholen.
                pass
        return 0 if begonnen or dauerhaft else 76 if eingerichtet else 77
    finally:
        if not begonnen:
            for selbst_angelegt in ([eigene_kopie] if eigene_kopie is not None else []) + blind_kopien + ([projekt_kopie] if projekt_kopie is not None else []):
                try:
                    _raeumen(selbst_angelegt)
                except OSError:
                    print('[verteiler] Abgelehnte Kopie nicht geraeumt: ' + str(selbst_angelegt),
                          file=sys.stderr, flush=True)
        if platz is not None and sk is not None:
            try:
                sk.freigeben(platz)
            except Exception:
                # Auch Fehler beim Freigeben sind NACH Modellstart niemals ein Retry.
                try:
                    print('[verteiler] Platzfreigabe fehlgeschlagen', file=sys.stderr)
                except Exception:
                    pass


def _ergebnis_schieben(a, kopie, eingabe, ergebnis, status, alloc, pause, dateien):
    roh = json.dumps(ergebnis, ensure_ascii=True, sort_keys=True).encode()
    daten = {META + '/ergebnis.json': roh}
    # Ausschliesslich die bereits gescannten, eingefrorenen Bytes committen.
    # Ein erneutes Lesen von der Platte waere ein Scan/Commit-Rennen.
    for p in ergebnis['dateien']:
        daten[p] = dateien[p]
    # Auch direkt aufgerufene Ergebnis-Wege koennen keine uebergrosse Datei schieben.
    for p, inhalt in daten.items():
        if inhalt is not None and len(inhalt) > DATEI_GRENZE:
            raise TransportFehler('Datei ueber 100 MiB (GitHub-Grenze; E7): ' + p)
    # Ein normaler Ergebnis-Ref traegt auch den wirklichen geaenderten Baum.
    # Beim Geheimnis-Fund kommt ausschliesslich die inhaltsfreie Meldung hinzu.
    sha = commit(kopie, daten, [eingabe], basis=None if ergebnis['funde'] else eingabe)
    ref = 'refs/ks-auftrag/' + a['auftrag'] + '/' + alloc
    while True:
        try:
            belegt = textgit(kopie, 'ls-remote', a['server'], ref).split()
            if belegt and belegt[0] != sha:
                raise ErgebnisRefBelegt('ergebnis_ref_belegt: ' + ref)
            # Leere Erwartung schuetzt auch vor einem Rennen nach ls-remote.
            if not belegt:
                git(kopie, 'push', '-q', '--force-with-lease=' + ref + ':',
                    a['server'], sha + ':' + ref)
            belegt = textgit(kopie, 'ls-remote', a['server'], ref).split()
            if belegt and belegt[0] != sha:
                raise ErgebnisRefBelegt('ergebnis_ref_belegt: ' + ref)
            if not belegt:
                raise OSError('Ergebnis-Ref nicht nachgewiesen')
            break
        except ErgebnisRefBelegt:
            raise
        except (OSError, TransportFehler):
            try:
                _status(status, zustand='schiebt', grund='Schieben wird wiederholt',
                        rechner=ergebnis['rechner'], kopie=str(kopie), zuweisung=alloc)
            except OSError:
                print('[verteiler] Schiebe-Status nicht schreibbar', file=sys.stderr, flush=True)
            print('[verteiler] Ergebnis bleibt; wiederhole nur Schieben', file=sys.stderr, flush=True)
            pause(a['puls_abstand_s'])
    # Ref-Nachweis ist der Commit-Punkt, nicht das Beobachtungsmedium Status.
    # Danach darf auch ein Statusfehler kein zweites Ergebnis erzeugen.
    try:
        _status(status, zustand='fertig', grund=ergebnis['grund'], rechner=ergebnis['rechner'],
                kopie=str(kopie), zuweisung=alloc, ref=ref,
                projekt_klon=ergebnis['projekt']['klon'] if 'projekt' in ergebnis else None,
                projekt_kopie=ergebnis['projekt']['kopie'] if 'projekt' in ergebnis else None)
    except OSError:
        print('[verteiler] Ergebnis nachgewiesen; Endstatus nicht schreibbar',
              file=sys.stderr, flush=True)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print('Aufruf: verteiler_worker.py <Angaben.json>', file=sys.stderr)
        return 77
    try:
        angaben = json.loads(Path(args[0]).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        print('Worker-Einrichtung unbrauchbar: Angaben nicht lesbar', file=sys.stderr)
        return 77
    return ausfuehren(angaben)


if __name__ == '__main__':
    sys.exit(main())
