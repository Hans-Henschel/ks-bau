#!/usr/bin/env python3
"""E1-E4: Stand packen, Auftraege verteilen, `lauf`-Testbefehle und Uebernahme.

Betroffene Stellen/Abhaengigkeiten: verteiler_worker (Transport), secret_scan,
Namens-Riegel und adapter_puls (benutzt); startkoordination (Worker-Einlass).
cli_adapter.cmd_run und der Graph (`lauf_befehl`) verteilen hierher; build,
gegencheck und verteilte graph_pytest-Laeufe geben am Einlass frei; `lauf`
fuehrt freie Testbefehle aus. Externe Liste: Python-Datei mit
einreichen(auftrag, angaben), lage(auftrag), abbrechen(auftrag). Keine Liste
bedeutet lauten Fehler, niemals lokalen Lauf.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
from functools import lru_cache
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import tempfile
import time
import uuid
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scripts
# Eine Puls-Kopie: die Aufrufer importieren `adapter_puls`, Tests `scripts.adapter_puls`.
adapter_puls = sys.modules.get('adapter_puls') or sys.modules.get('scripts.adapter_puls')
if adapter_puls is None:
    from scripts import adapter_puls
sys.modules.setdefault('adapter_puls', adapter_puls)
scripts.adapter_puls = sys.modules.setdefault('scripts.adapter_puls', adapter_puls)
from scripts import verteiler_worker as w
from scripts.tor_metrik import _os_lock_try, _os_unlock

ROOT = Path(__file__).resolve().parents[1]
# Nachfrage-Takt an der Ablage-Sperre (wie die Start-Nachfrage in verteiler_nomad), keine Frist.
SPERRE_TAKT_S = 0.5
# Zustaende der Liste und Status je Zuweisung (Nomad ClientStatus).
_FERTIG = ('fertig', 'eigener_fehler')
_LAUFEND = ('running', 'pending')
_WEG = ('lost', 'unknown')
# Je Auftrag mit unbestaetigtem Ende eine Datei neben den Akten; nur der Abbruch fasst sie an.
MERK = '.unbestaetigt'
# Akten-Zustaende, die ein Abbruch noch prueft ('abbruch_gesehen': vom Vertreter gemeldet).
_ZU_PRUEFEN = ('offen', 'abbruch_gesehen')
# Ende ohne Zuweisungs-Liste: Liste nicht befragbar bzw. Einreichen eindeutig abgelehnt.
_STUMM = 'stumm'
_ABGELEHNT = 'abgelehnt'
DATEI_ARGUMENTE = ('--prompt-file', '--papier-datei', '--stand-ordner')
WURZEL_ARGUMENTE = ('--workspace-root', '--control-root', '--out-dir')
WEGLASSEN = ('--main-root', '--puls-datei')
MITSCHRIFT_ARGUMENTE = ('--pruefung-id', '--wahl-grund', '--freigabe-ausnahme')


class VerteilerFehler(RuntimeError):
    def __init__(self, grund, exit_code=1):
        super().__init__(grund)
        self.exit_code = exit_code


class ModellErgebnis(tuple):
    """Drei Rueckgabewerte; fertiger Befehl, bei lauf mit Byte-Ausgaben."""


LAUF_STOERUNG_EXIT = 78  # E4-Vertrag: nur zusammen mit dem Vorsatz eine Stoerung.
LAUF_STOERUNG = '[verteiler] lauf nicht ausgefuehrt: '
LAUF_UMGEBUNG = ('PYTHONDONTWRITEBYTECODE', 'PYTEST_ADDOPTS',
                 'PYTHONUTF8', 'PYTHONIOENCODING')


def verteiler_ticket(ordner=None):
    """Gemeinsamer Einlass fuer Adapter und Graph; ausgeschaltet ohne Git."""
    if not aktiv():
        return None
    ticket = ticket_ordner_hier(ordner)
    if ticket is not None and (ticket / 'config/verteiler.json').is_file():
        return ticket
    return None


def lauf_befehl(befehl, ordner, *, ergebnisse=(), steuer_ordner=None):
    """Beide Git-Staende; ohne Werkstueck-Git bleibt der Befehl oertlich."""
    steuer = verteiler_ticket(ordner if steuer_ordner is None else steuer_ordner)
    if steuer is None and steuer_ordner is None:
        steuer = verteiler_ticket(ROOT)
    if steuer is None:
        return befehl
    wurzel = ticket_ordner_hier(ordner)
    if wurzel is None or (wurzel != Path(steuer).resolve() and not _projekt_packbar(wurzel)):
        return befehl
    return [sys.executable, str(ROOT / 'scripts/verteiler.py'), 'lauf',
            '--steuer-root', str(steuer),
            *[arg for p in ergebnisse for arg in ('--ergebnis', str(p))],
            '--', *befehl]


def lauf_stoerung(code, stderr):
    """Ein Befehl selbst darf 78 liefern; beides ist zum Erkennen Pflicht."""
    if code == LAUF_STOERUNG_EXIT:
        for zeile in stderr.splitlines():
            if zeile.startswith(LAUF_STOERUNG):
                return zeile[len(LAUF_STOERUNG):]
    return None


class LaufBefehl(list):
    """Lokale Auftragsart fuer vertreten(); dessen Lebenszyklus bleibt gleich."""

    def __init__(self, befehl, ergebnisse, ticket_ordner):
        argv = list(befehl)
        ziele = {}
        _, geheim = w.schutz(ROOT)
        for nr, wert in enumerate(ergebnisse):
            pfad = Path(wert).resolve()
            if geheim(str(pfad)):
                raise VerteilerFehler('Geheimnis-Dateiname: ' + pfad.name, 3)
            if pfad.is_symlink():
                raise VerteilerFehler('Ergebnisziel ist Symlink: ' + str(pfad))
            rel = '_runtime/lauf_ergebnisse/' + str(nr)
            gefunden = False
            for i, arg in enumerate(argv):
                schalter, gleich, inhalt = arg.partition('=')
                kandidat = inhalt if gleich and schalter.startswith('-') else arg
                try:
                    passt = Path(kandidat).resolve() == pfad
                except (OSError, ValueError):
                    passt = False  # Freies Befehlsargument, kein gueltiger Pfad.
                if passt:
                    argv[i] = (schalter + '=' if gleich and schalter.startswith('-') else '') + str(
                        Path(ticket_ordner).resolve() / rel)
                    gefunden = True
            if not gefunden:
                raise VerteilerFehler('--ergebnis fehlt im Befehl: ' + str(pfad))
            ziele[rel] = {'pfad': pfad.as_posix(),
                         'summe': w.summe(pfad.read_bytes()) if pfad.is_file() else None}
        super().__init__(argv)
        self.lauf = {'ergebnisse': ziele,
                     'umgebung': {k: os.environ.get(k) for k in LAUF_UMGEBUNG}}


def _lauf(args, parser):
    befehl = args.argv
    if befehl[:1] == ['--']:
        befehl = befehl[1:]
    if not befehl:
        parser.error('lauf erwartet -- <Befehl ...>')
    try:
        if not aktiv():
            grund = ('Worker darf nicht erneut verteilen' if os.environ.get('KS_VERTEILER_WORKER')
                     else 'Verteiler ausgeschaltet oder Konfiguration ungueltig')
            raise VerteilerFehler(grund)
        ticket = ticket_ordner_hier() if args.steuer_root is None else ticket_ordner_hier(args.steuer_root)
        if ticket is None:
            raise VerteilerFehler('Aufruf-Ordner ohne Git-Stamm')
        if not (ticket / 'config/verteiler.json').is_file():
            raise VerteilerFehler('lauf braucht den Steuer-Ordner: --steuer-root angeben')
        argv = LaufBefehl(befehl, args.ergebnis, ticket)
        try:
            ergebnis = vertreten(argv, ticket_ordner=ticket, puls_datei=None)
        except (KeyboardInterrupt, SystemExit):
            vertreter_abbrechen_und_melden([prozess_kennung(os.getpid())], [ticket])
            raise
        code, stdout, stderr = ergebnis
        if not isinstance(ergebnis, ModellErgebnis):
            raise VerteilerFehler(stderr)
        # Binaere Standardstroeme: kein Windows-Newline-Umbau, keine Dekodierung.
        sys.stdout.buffer.write(stdout)
        sys.stdout.buffer.flush()
        sys.stderr.buffer.write(stderr)
        sys.stderr.buffer.flush()
        return code
    except (VerteilerFehler, OSError, ValueError) as exc:
        sys.stderr.write(LAUF_STOERUNG + str(exc).replace('\n', ' ') + '\n')
        return LAUF_STOERUNG_EXIT


def ist_transportstoerung(*gruende):
    """Verteiler-/Listenfehler sind weder Modell- noch Pruefer-Ausfaelle."""
    return any(str(g).startswith(('verteiler_', 'auftragsliste_')) for g in gruende)


def ohne_modell_lauf(*gruende):
    """Kein Ausfall eines Modells (keine Ausfall-Akte, keine Zaehlung).

    Stoerung oder Geheimnis-Treffer im eigenen Paket: es lief kein Modell.
    """
    return 'geheimnis_riegel' in gruende or ist_transportstoerung(*gruende)


def einstellungen(umgebung=None):
    env = os.environ if umgebung is None else umgebung
    pfad = Path(env['KS_VERTEILER_CONFIG']) if 'KS_VERTEILER_CONFIG' in env else ROOT / 'config/verteiler.json'
    config = json.loads(pfad.read_text(encoding='utf-8'))
    if not isinstance(config, dict) or type(config.get('an')) is not bool:
        raise ValueError('an fehlt oder ist kein boolescher Wert')
    if config['an']:
        if not isinstance(config.get('protokoll_ausgaben'), list) or not all(
                isinstance(p, str) for p in config['protokoll_ausgaben']):
            raise ValueError('protokoll_ausgaben fehlt oder ist keine Pfadliste')
        puls = config.get('puls_abstand_s')
        if type(puls) not in (int, float) or not 0 < puls < float('inf'):
            raise ValueError('puls_abstand_s fehlt oder ist nicht positiv und endlich')
    # Optionale E1-Orte an der Konfigurationsgrenze, laut Blatt/BAUPLAN.
    if 'worker_klon' not in config or config['worker_klon'] is None:
        config['worker_klon'] = str(ROOT)
    if 'arbeitsordner' not in config:
        config['arbeitsordner'] = None
    for feld in ('worker_klon', 'arbeitsordner'):
        if config[feld] is not None and (not isinstance(config[feld], str) or not config[feld]):
            raise ValueError(feld + ' ist kein nichtleerer Pfad oder null')
    return config


def aktiv(umgebung=None) -> bool:
    env = os.environ if umgebung is None else umgebung
    if env.get('KS_VERTEILER_WORKER'):
        return False
    try:
        return einstellungen(env)['an'] is True
    except (OSError, ValueError, UnicodeError) as exc:
        pfad = env['KS_VERTEILER_CONFIG'] if 'KS_VERTEILER_CONFIG' in env else ROOT / 'config/verteiler.json'
        grund = str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else type(exc).__name__
        print('[verteiler] Aus: Einstellung ' + str(pfad) + ': ' + grund,
              file=sys.stderr, flush=True)
        return False


def _transport_server(config, server=None):
    ziel = config.get('transport_server') if server is None else server
    if not isinstance(ziel, str) or not ziel.strip():
        raise VerteilerFehler('verteiler_transport_fehlt: transport_server muss ein privates Repo bezeichnen')
    return _adresse_bereinigen(ziel.strip())


def _adresse_bereinigen(adresse):
    if adresse.lower().startswith(('http://', 'https://')):
        url = urlsplit(adresse)
        return urlunsplit((url.scheme, url.netloc.rsplit('@', 1)[-1],
                           url.path, url.query, url.fragment))
    return adresse


def _projekt_packbar(root):
    """Faehigkeitspruefung, kein Transportversuch; OSError bleibt laut."""
    if not w.textgit(root, 'for-each-ref', '--format=%(objectname)', 'refs/heads', 'refs/tags'):
        return False
    try:
        w.textgit(root, 'rev-parse', '--verify', 'HEAD')
        origin = w.textgit(root, 'remote', 'get-url', 'origin')
    except w.TransportFehler:
        return False
    # Nur die ausdrueckliche Test-Auftragsliste teilt lokale Git-Server.
    # Laufwerke, UNC, relative Pfade und file:// sind keine Fernquellen.
    netz = (bool(re.match(r'^[A-Za-z][A-Za-z0-9+.-]*://', origin)) and
            not origin.lower().startswith('file://'))
    scp = '://' not in origin and bool(re.match(r'^(?:[^/@:]+@)?[^/\\:]+:.+', origin))
    laufwerk = bool(re.match(r'^[A-Za-z]:', origin))
    if not os.environ.get('KS_VERTEILER_LISTE') and (laufwerk or not (netz or scp)):
        return False
    return not w.git_ordner(root, ignorierte=False)


def projekt_ticket(argv, ticket_ordner):
    """Nicht packbare Projekte bleiben mit dem bestehenden Einlass oertlich."""
    blind = _blind_workspace(argv, ticket_ordner)
    for arg, wert in _argumente(argv).items():
        if arg not in ('--workspace-root', '--out-dir'):
            continue
        p = _pfadwert(wert)
        if p != blind:
            wurzel = ticket_ordner_hier(p)
            if wurzel != Path(ticket_ordner).resolve() and (wurzel is None or not _projekt_packbar(wurzel)):
                return True
    cwd_root = ticket_ordner_hier()
    return cwd_root != Path(ticket_ordner).resolve() and (cwd_root is None or not _projekt_packbar(cwd_root))


def _projekt_wurzel(argv, ticket, *, lauf, arbeitsort):
    kandidaten = [arbeitsort]
    if not lauf:
        kandidaten += [_pfadwert(wert) for arg, wert in _argumente(argv).items()
                       if arg in ('--workspace-root', '--out-dir')]
    blind = None if lauf else _blind_workspace(argv, ticket)
    wurzeln = set()
    for p in kandidaten:
        if p == blind:
            continue
        wurzel = ticket_ordner_hier(p)
        if wurzel is not None and wurzel != ticket:
            wurzeln.add(wurzel)
    if len(wurzeln) > 1:
        raise VerteilerFehler('Mehr als zwei Git-Staende im Auftrag')
    return next(iter(wurzeln)) if wurzeln else None


def _projekt_packen(root):
    """Projekt-Eingaben einfrieren; das Buendel entsteht nach der Aktensuche."""
    scan, geheim = w.schutz(ROOT)
    head = w.textgit(root, 'rev-parse', 'HEAD')
    origin = _adresse_bereinigen(w.textgit(root, 'remote', 'get-url', 'origin'))
    main = w.textgit(root, 'for-each-ref', '--format=%(objectname)', 'refs/remotes/origin/main')
    stand = {'ticket_ordner': root.as_posix(), 'head': head, 'origin': origin,
             'origin_main': main if main else None}
    namen = w.dateien(root)
    if w.git_ordner(root, ignorierte=False):
        raise VerteilerFehler('Eigenes Git-Repo im Projekt')
    for p in namen:
        if p == w.META or p.startswith(w.META + '/'):
            raise VerteilerFehler('Reservierter Transportpfad existiert: ' + w.META)
        if geheim(str(root / p)):
            raise VerteilerFehler('Geheimnis-Dateiname im Projekt: ' + p, 3)
    with w.mit_index_kopie(root) as env:
        geaendert = {p.decode('utf-8') for p in w.git(
            root, '--no-optional-locks', 'diff', 'HEAD', '--no-renames', '--name-only', '-z', env=env).split(b'\0') if p}
    geaendert.update(p.decode('utf-8') for p in w.git(
        root, 'ls-files', '--others', '--exclude-standard', '-z').split(b'\0') if p)
    daten = w.inhalte(root, geaendert)
    funde = w.pruefen(daten, scan, geheim)
    if funde:
        raise VerteilerFehler('Geheimnis-Treffer im Projekt: ' + ', '.join(funde), 3)
    stand['summen'] = {p: w.summe(daten[p]) if p in daten else None for p in geaendert}
    eingefroren = dict(daten, **{p: None for p in geaendert if p not in daten})
    return stand, {'dateien': eingefroren}


def _projekt_buendel(stand, inhalte, puls_datei):
    # Netz erst NACH der lokalen Aktensuche; auch halbe Uebernahmen bleiben offline auffindbar.
    inhalte['bekannt'] = _oertliche_commits_pruefen(
        dict(stand, server=stand['origin']), puls_datei, nur_klon_refs=True)
    with _ablage_sperre(Path(stand['ticket_ordner']), puls_datei):
        return _projekt_buendel_gesperrt(stand, inhalte)


def _projekt_buendel_gesperrt(stand, inhalte):
    root = Path(stand['ticket_ordner'])
    main = stand['origin_main']
    stand['eingabe'] = w.commit(root, inhalte['dateien'], [stand['head']], schnappschuss=True)
    stand['bundle'] = w.META + '/projekt.bundle'
    # Bundle braucht benannte Spitzen. Nur eigene UUID-Refs, kein HEAD/Index.
    ref = 'refs/ks-bundle/' + uuid.uuid4().hex
    refs = [ref + '/stand']
    with tempfile.TemporaryDirectory(prefix='ks-projekt-bundle-') as tmp:
        try:
            w.git(root, 'update-ref', refs[0], stand['eingabe'])
            if main:
                refs.append(ref + '/main')
                w.git(root, 'update-ref', refs[-1], main)
            pfad = Path(tmp) / 'projekt.bundle'
            w.git(root, 'bundle', 'create', str(pfad), '--stdin',
                  eingabe=('\n'.join(refs + ['^' + sha for sha in inhalte['bekannt']]) + '\n').encode())
            if pfad.stat().st_size > w.DATEI_GRENZE:
                raise VerteilerFehler('Projekt-Buendel ueber 100 MiB (GitHub-Grenze; E7)')
            roh = pfad.read_bytes()
        finally:
            for name in refs:
                w.git(root, 'update-ref', '-d', name)
    stand['bundle_summe'] = w.summe(roh)
    return {stand['bundle']: roh}


def _blind_workspace(argv, ticket_ordner):
    werte = _argumente(argv)
    # Nur die Treue-Pruefung darf ihren Ordner blind (ausserhalb jedes Git-Baums) mitnehmen.
    if werte.get('--pruef-art') != 'treue' or '--workspace-root' not in werte:
        return None
    p = _pfadwert(werte['--workspace-root'])
    if p.is_relative_to(Path(ticket_ordner).resolve()):
        return None
    # Derselbe Vertrag wie _blind_basis_anlegen: ausserhalb jedes Git-Baums.
    if any((elter / '.git').exists() for elter in (p, *p.parents)):
        raise VerteilerFehler('Blinder Pruef-Ordner liegt in einem Git-Baum')
    return p


def _argumente(argv):
    werte = {}
    i = 0
    bekannte = DATEI_ARGUMENTE + WURZEL_ARGUMENTE + WEGLASSEN + MITSCHRIFT_ARGUMENTE + ('--pruef-art',)
    while i < len(argv):
        arg, gleich, wert = argv[i].partition('=')
        if arg in bekannte:
            if not gleich:
                i += 1
                if i == len(argv):
                    raise VerteilerFehler('Wert fehlt fuer ' + arg)
                wert = argv[i]
            werte[arg] = wert
        i += 1
    return werte


def _liste():
    pfad = os.environ.get('KS_VERTEILER_LISTE')
    if pfad:
        return _liste_laden(pfad)
    from scripts import verteiler_nomad
    return verteiler_nomad


@lru_cache(maxsize=None)
def _liste_laden(pfad):
    print('[KS_VERTEILER_LISTE] Test-Naht AKTIV: ' + pfad, file=sys.stderr, flush=True)
    spec = importlib.util.spec_from_file_location('_verteiler_liste', pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _listen_aufruf(name, *args):
    from scripts.verteiler_nomad import NomadFehler
    try:
        return getattr(_liste(), name)(*args)
    except NomadFehler as exc:
        raise VerteilerFehler('auftragsliste_fehler: ' + str(exc)) from None


def einreichen(auftrag, angaben):
    return _listen_aufruf('einreichen', auftrag, angaben)


def lage(auftrag):
    return _listen_aufruf('lage', auftrag)


def abbrechen(auftrag):
    return _listen_aufruf('abbrechen', auftrag)


def auftraege(ticket_nr):
    """Alle nicht beendeten Auftraege eines Tickets laut Liste."""
    return _listen_aufruf('auftraege', ticket_nr)


def zuweisungen(auftrag):
    """[{'rechner', 'status'}] je Zuweisung; None = Auftrag unbekannt."""
    return _listen_aufruf('zuweisungen', auftrag)


def prozess_kennung(pid):
    """[pid, Startzeit] oder None; eine nackte PID ist keine Identitaet."""
    import psutil
    try:
        return [pid, psutil.Process(pid).create_time()]
    except (psutil.Error, OSError, ValueError):
        return None


def kennung_falls_aktiv(proc):
    """Vom Aufrufer direkt nach dem Start zu merken; ausgeschaltet nichts."""
    pid = getattr(proc, 'pid', None)  # Test-/Fremdgriffe ohne PID.
    if type(pid) is not int or not aktiv():
        return None
    return prozess_kennung(pid)


def _vertreter_anmelden(a):
    # Ganze Eltern-Kette: zwischen dem Prozess, den der Aufrufer gestartet hat,
    # und dem wartenden Interpreter koennen mehrere Huellen liegen
    # (venv-Starter unter Windows, Skript oder `python -c` um den Adapter).
    import psutil
    try:
        eltern = psutil.Process().parents()
    except (psutil.Error, OSError):
        eltern = []
    kette = [prozess_kennung(pid) for pid in [os.getpid()] + [p.pid for p in eltern]]
    a['vertreter'] = [k for k in kette if k]
    _akte_schreiben(a)


def ticket_ordner_hier(cwd=None):
    """Git-Wurzel des CWD (dort liegen die Akten) oder None."""
    try:
        wo = Path.cwd() if cwd is None else Path(cwd)
        while not wo.is_dir() and wo.parent != wo:
            wo = wo.parent
        return Path(w.textgit(wo, 'rev-parse', '--show-toplevel')).resolve()
    except w.TransportFehler:
        if any((p / '.git').exists() for p in (wo.resolve(), *wo.resolve().parents)):
            raise
        return None


def _akten(ordner, muster='*.json'):
    for wurzel in ordner:
        yield from sorted((Path(wurzel) / '_runtime/verteiler').glob(muster))


def _akte_lesen(pfad):
    return json.loads(w.lesen_mit_wiederholung(pfad))


def gemerkt(ordner, ticket_nr=None):
    """Dateien unbestaetigter Enden, je Ticket; unlesbare zaehlen mit."""
    for pfad in _akten(ordner, '*' + MERK):
        try:
            nr = _akte_lesen(pfad).get('ticket_nr')
        except (OSError, ValueError):
            yield pfad
            continue
        if ticket_nr is None or nr in (None, ticket_nr):
            yield pfad


def _abbruch_ergebnis(auftrag, rechner, bestaetigt, grund=''):
    return {'auftrag': auftrag, 'rechner': rechner or 'unbekannt',
            'bestaetigt': bestaetigt, 'grund': grund}


def _abbruch_grund(exc):
    return str(exc) if isinstance(exc, VerteilerFehler) else type(exc).__name__


def _angekommen(a):
    """Das Einreichen wurde beantwortet oder eine Zuweisung gesehen."""
    return any(a.get(feld) for feld in
               ('einreichen_beantwortet', 'zuweisung', 'ablehnungen', 'rechner'))


def _offenes_ende(a, stellen):
    """Warum das Ende aller Zuweisungen nicht belegt ist, sonst ''.

    stellen: Zuweisungen laut Liste, None (Liste fuehrt ihn nicht), _STUMM
    oder _ABGELEHNT.
    """
    if not a.get('listen_eingereicht'):
        return ''
    if stellen == _ABGELEHNT:
        if not a.get('einreichen_ohne_antwort'):
            return ''
        return 'Erst die Wiederholung abgelehnt; der unbeantwortete Versuch kann noch ankommen'
    if stellen == _STUMM:
        return 'Liste nicht befragbar, Ende offen'
    if stellen is None:
        return '' if _angekommen(a) else (
            'Einreichen abgesendet, nie beantwortet; der Auftrag kann noch ankommen')
    offen = [z for z in stellen if z['status'] in _LAUFEND + _WEG]
    return 'Rechner laut Liste ' + offen[-1]['status'] if offen else ''


def _zustand_setzen(a, zustand, stellen=_STUMM, datei=None):
    """Der einzige Ort, der a['zustand'] setzt und die Akte damit schreibt.

    Verlaesst die Akte _ZU_PRUEFEN, ist das Ende belegt (`stellen`) oder die
    .unbestaetigt-Datei liegt. Laesst sie sich nicht schreiben, bleibt der alte
    Zustand. Rueckgabe: das neu gemerkte Ergebnis oder None.
    """
    eins = None
    if a['zustand'] in _ZU_PRUEFEN and zustand not in _ZU_PRUEFEN:
        grund = _offenes_ende(a, stellen)
        if grund:
            if datei is None:
                datei = _akte_pfad(a).with_suffix(MERK)
            rechner = a.get('rechner')
            neuer_stand = isinstance(stellen, list)
            if neuer_stand:
                rechner = [z for z in stellen if z['status'] in _LAUFEND + _WEG][-1]['rechner']
            # Ohne neuen Stand der Liste bleibt eine liegende Datei, wie sie ist.
            if neuer_stand or not datei.exists():
                eins = _unbestaetigt(a['auftrag'], (datei, a.get('ticket_nr')), rechner, grund)
                if not datei.exists():
                    _akte_schreiben(a)
                    return eins
    a['zustand'] = zustand
    _akte_schreiben(a)
    return eins


def _stellen_einmal(auftrag):
    try:
        return zuweisungen(auftrag)
    except (OSError, VerteilerFehler, ValueError, KeyError):
        return _STUMM


def _gemerkt_zeile(eins):
    return '' if eins is None else '; ' + abbruch_zeilen([eins])[0]


def _akte_abgebrochen(pfad, rechner, stellen):
    if pfad is None:
        return
    a = _akte_lesen(pfad)  # Der Vertreter kann inzwischen geschrieben haben.
    if rechner:
        a['rechner'] = rechner
    _zustand_setzen(a, 'abgebrochen', stellen)


def _akte_pfad(a):
    return Path(a['ticket_ordner']) / '_runtime/verteiler' / (a['auftrag'] + '.json')


def _marke_setzen(ticket_nr, wurzel):
    """Abbruch-Marke des Tickets; neuer Inhalt = seit Aufruf-Beginn abgebrochen."""
    ordner = Path(wurzel) / '_runtime/verteiler'
    # Ausgeschaltet und ohne Akten-Ordner wartet kein Vertreter: nichts anlegen.
    if not ordner.is_dir() and not aktiv():
        return
    ordner.mkdir(parents=True, exist_ok=True)
    w.atomar(ordner / ('ticket-' + str(ticket_nr) + '.abbruch'), uuid.uuid4().hex.encode())


def _marken_lesen(wurzel):
    """{ticket_nr: Inhalt} der Abbruch-Marken eines Ordners."""
    return {p.stem[len('ticket-'):]: w.lesen_mit_wiederholung(p)
            for p in (Path(wurzel) / '_runtime/verteiler').glob('ticket-*.abbruch')}


def _abgebrochen_seit(a, marken):
    nr = a.get('ticket_nr')  # Datei-Grenze: Akten von vor E3 ohne Nummer.
    return nr is not None and _marken_lesen(a['ticket_ordner']).get(nr) != marken.get(nr)


def _zweig_ticket(wurzel):
    """Ticket-Nummer des Zweigs `ticket/<nr>-...` im Ordner oder None."""
    try:
        zweig = w.textgit(wurzel, 'rev-parse', '--abbrev-ref', 'HEAD')
    except (OSError, w.TransportFehler):
        return None
    treffer = re.match(r'ticket/(\d+)-', zweig)
    return None if treffer is None else treffer.group(1)


def offene_akten(ordner):
    """True, wenn eine Akte offen (oder unlesbar) oder ein Ende unbestaetigt ist."""
    if any(gemerkt(ordner)):
        return True
    for pfad in _akten(ordner):
        try:
            if _akte_lesen(pfad)['zustand'] in _ZU_PRUEFEN:
                return True
        except (OSError, ValueError, KeyError):
            return True
    return False


def _unbestaetigt(auftrag, merk, rechner, grund):
    """Unbestaetigt melden und merken; merk = (Datei oder None, Ticket-Nummer)."""
    datei, ticket_nr = merk
    if datei is None:
        grund += '; nicht gemerkt: kein Ticket-Ordner'
    else:
        try:
            w.json_schreiben(datei, {'auftrag': auftrag, 'ticket_nr': ticket_nr,
                                     'rechner': rechner, 'grund': grund, 'zeit': time.time()})
        except OSError as exc:
            grund += '; nicht gemerkt: ' + type(exc).__name__
    return _abbruch_ergebnis(auftrag, rechner, False, grund)


def _vergessen(datei):
    """Nur rufen, wenn die Liste das Ende aller Zuweisungen gemeldet hat."""
    if datei is not None:
        datei.unlink(missing_ok=True)


def _nicht_gefuehrt(auftrag, pfad, rechner, merk):
    """Die Liste kennt den Auftrag nicht: erledigt nur, wenn nichts mehr ankommen kann.

    Ein gemerktes Ende bleibt, und neben seiner Datei wird die Akte nicht mehr
    geprueft. Ein abgesendetes, nie beantwortetes Einreichen ohne je gesehene
    Zuweisung wird gemerkt ('ende_unbestaetigt', nicht wiederaufgenommen).
    """
    datei, ticket_nr = merk
    a = None if pfad is None else _akte_lesen(pfad)
    if datei is not None and datei.exists():
        if a is not None and a['zustand'] in _ZU_PRUEFEN:
            _zustand_setzen(a, 'ende_unbestaetigt', None, datei)
        return _abbruch_ergebnis(
            auftrag, rechner, False,
            'Liste führt den Auftrag nicht mehr; nach Prüfung des Rechners darf die Datei ' +
            str(datei) + ' von Hand gelöscht werden')
    if a is not None and a['zustand'] == 'ende_unbestaetigt':
        return None  # Die Datei wurde von Hand geloescht: sie kommt nicht wieder.
    if a is not None and a.get('listen_eingereicht') and not rechner and not _angekommen(a):
        if datei is None:
            return _unbestaetigt(auftrag, merk, rechner, _offenes_ende(a, None))
        a.setdefault('ticket_nr', ticket_nr)  # Datei-Grenze: Akten von vor E3.
        return _zustand_setzen(a, 'ende_unbestaetigt', None, datei)
    _akte_abgebrochen(pfad, rechner, None)
    return _abbruch_ergebnis(auftrag, rechner, True)


def _melden(melden, text):
    if melden is None:
        return
    try:
        melden(text)
    except (OSError, ValueError):
        pass  # Kaputter Ausgabekanal darf den Abbruch nicht aufhalten.


def _abbrechen_einen(auftrag, pfad, puls, rechner, merk, pause, *, warten=True, melden=None,
                     netz_fehler=None):
    """Ein Auftrag bis zum gemeldeten Ende; None = nichts zu tun.

    `warten=False` sendet den Abbruch nur ab (Ergebnis unbestaetigt).
    `netz_fehler` (Liste, je Durchgang geteilt): nach dem ersten Verbindungsfehler
    fragt kein weiterer Auftrag mehr die Liste, er wird nur gemerkt.

    Keine Stoppuhr: das Warten endet erst, wenn die Liste keine laufende oder
    wartende Zuweisung mehr meldet (oder selbst nicht mehr antwortet).
    """
    datei = merk[0]

    def frage(aufruf):
        try:  # Nur Listen-Aufrufe zaehlen als Verbindungsfehler, Akten-Fehler nicht.
            return aufruf(auftrag)
        except OSError:
            if netz_fehler is not None:
                netz_fehler.append(auftrag)
            raise

    try:
        if netz_fehler:
            raise OSError('nach Verbindungsfehler nicht mehr gefragt')
        stand = frage(lage)
        if stand['zustand'] == 'unbekannt':
            return _nicht_gefuehrt(auftrag, pfad, rechner, merk)
        # Ein fertiges Ergebnis wird nicht verworfen: Akte bleibt abholbar. Nur
        # eine alte Zuweisung daneben (Ersatz nach Ausfall) wird noch beendet.
        if stand['zustand'] in _FERTIG:
            stellen = frage(zuweisungen)
            if not any(z['status'] in _LAUFEND + _WEG for z in stellen or []):
                if stellen is None and datei is not None and datei.exists():
                    return _nicht_gefuehrt(auftrag, pfad, rechner, merk)
                _vergessen(datei)
                return None
        rechner = stand.get('rechner') or rechner
        # Vor dem Senden gemerkt: ein Strg-C ab hier verliert den Auftrag nicht.
        eins = _unbestaetigt(auftrag, merk, rechner, 'Abbruch abgesendet, Ende offen')
        gesendet = stand['zustand'] != 'abgebrochen'
        if gesendet:
            frage(abbrechen)
        if not warten:
            eins['gesendet'] = gesendet
            return eins
        gemeldet = None
        while True:
            stellen = frage(zuweisungen)
            if stellen is None:
                return _nicht_gefuehrt(auftrag, pfad, rechner, merk)
            laufend = [z for z in stellen if z['status'] in _LAUFEND]
            if not laufend:
                break
            rechner = laufend[-1]['rechner']
            worauf = (str(rechner), laufend[-1]['status'])
            if worauf != gemeldet:  # Nur bei neuem Stand, keine Zeile je Takt.
                gemeldet = worauf
                _melden(melden, '[verteiler] Warte auf das Ende von Auftrag ' + auftrag +
                        ' auf ' + worauf[0] + ' (' + worauf[1] + ')')
            pause(puls)
        weg = [z for z in stellen if z['status'] in _WEG]
        if weg:
            return _unbestaetigt(auftrag, merk, weg[-1]['rechner'],
                                 'Rechner laut Liste ' + weg[-1]['status'])
        _vergessen(datei)
        # Kurz vor dem Abbruch fertig geworden: die Akte bleibt abholbar.
        if frage(lage)['zustand'] in _FERTIG:
            return None
        if stellen:
            rechner = stellen[-1]['rechner']
        _akte_abgebrochen(pfad, rechner, stellen)
        return _abbruch_ergebnis(auftrag, rechner, True)
    except (OSError, VerteilerFehler, ValueError, KeyError) as exc:
        grund = ('Auftragsliste nicht erreichbar oder Antwort unbrauchbar: ' +
                 _abbruch_grund(exc))
        try:
            a = None if pfad is None else _akte_lesen(pfad)
        except (OSError, ValueError):
            a = None
        # Ein nie eingereichter Auftrag bekommt keine Datei.
        if a is not None and not a.get('listen_eingereicht'):
            return _abbruch_ergebnis(auftrag, rechner, False, grund)
        ohne_antwort = a is not None and not rechner and not _angekommen(a)
        if (ohne_antwort and a.get('zustand') == 'ende_unbestaetigt'
                and datei is not None and not datei.exists()):
            return None  # Von Hand geloescht.
        eins = _unbestaetigt(auftrag, merk, rechner, grund)
        # Nie beantwortet und gemerkt: ab jetzt haelt allein die Datei es offen.
        if (ohne_antwort and a.get('zustand') in _ZU_PRUEFEN
                and datei is not None and datei.exists()):
            try:
                _zustand_setzen(a, 'ende_unbestaetigt', _STUMM, datei)
            except (OSError, KeyError) as fehler:
                eins['grund'] += '; Akte nicht schreibbar: ' + type(fehler).__name__
        return eins


def _abbrechen_alle(ziele, pause, *, warten=True, melden=None, netz_fehler=None,
                    vorlauf=None):
    """ziele: [(auftrag, pfad, puls, rechner, merk)]; erst alle senden, dann warten.

    Ein nicht leerer `vorlauf`: die Liste ist schon stumm, der Vorlauf fragt nicht.
    """
    if warten and len(ziele) > 1:
        # Sonst laeuft der zweite Auftrag weiter, solange der erste endet (oder
        # das Warten abgebrochen wird). Fehler meldet der Durchgang danach.
        if vorlauf is None:
            vorlauf = []  # Stumme Liste: nur einmal fragen; der Hauptlauf fragt neu.
        for ziel in ziele:
            _abbrechen_einen(*ziel, pause, warten=False, netz_fehler=vorlauf)
    if netz_fehler is None:
        netz_fehler = []
    ergebnisse = [_abbrechen_einen(*ziel, pause, warten=warten, melden=melden,
                                   netz_fehler=netz_fehler)
                  for ziel in ziele]
    return [e for e in ergebnisse if e is not None]


def abbrechen_ticket(ticket_nr, ordner, *, pause=time.sleep, warten=True, melden=None,
                     immer_fragen=False):
    """Offene Akten und gemerkte Enden der Ordner UND Liste; ausgeschaltet ohne beides kein Netz.

    Zuerst je Ordner die Ticket-Marke. `immer_fragen`: die Liste auch dann
    fragen (ein frueherer Stopp blieb unbestaetigt).
    """
    ergebnisse = []
    ziele = {}
    for wurzel in ordner:
        try:
            _marke_setzen(ticket_nr, wurzel)
        except OSError as exc:
            ergebnisse.append(_abbruch_ergebnis('-', None, False,
                                                'Abbruch-Marke nicht schreibbar: ' +
                                                type(exc).__name__))
    fremd = set()
    for wurzel in ordner:
        gehoert = None
        for pfad in [*_akten([wurzel]), *_akten([wurzel], '*' + MERK)]:
            try:
                a = _akte_lesen(pfad)
                akte = pfad.suffix == '.json'
                if akte and a['zustand'] not in _ZU_PRUEFEN:
                    continue
                # Datei-Grenze: vor E3 angelegte Akten haben keine Ticket-Nummer.
                nr = a.get('ticket_nr')
                if nr is None:
                    if gehoert is None:
                        gehoert = _zweig_ticket(wurzel) == str(ticket_nr)
                    if not gehoert:
                        if a['auftrag'] in fremd:
                            continue
                        fremd.add(a['auftrag'])
                        eins = _abbruch_ergebnis(a['auftrag'], a.get('rechner'), False,
                                                 'Akte ohne Ticket-Nummer')
                        eins['nicht_zuordenbar'] = True
                        ergebnisse.append(eins)
                        continue
                elif nr != ticket_nr:
                    continue
                if akte:
                    ziele[a['auftrag']] = (pfad, a['puls_abstand_s'], a.get('rechner'),
                                           (pfad.with_suffix(MERK), ticket_nr))
                else:
                    akte_pfad, puls, rechner, _ = ziele.get(a['auftrag'], (None,) * 4)
                    ziele[a['auftrag']] = (akte_pfad, puls, a.get('rechner') or rechner,
                                           (pfad, ticket_nr))
            except (OSError, ValueError, KeyError) as exc:
                ergebnisse.append(_abbruch_ergebnis(pfad.stem, None, False,
                                                    'Datei ' + str(pfad) + ' unlesbar: ' +
                                                    type(exc).__name__))
    if not ziele and not immer_fragen and not aktiv():
        return ergebnisse
    # Nur der erste Durchgang: er steht vor dem oertlichen Stopp.
    netz_fehler = None if warten else []
    vorlauf = []
    try:
        for auftrag in auftraege(ticket_nr):
            if auftrag not in fremd:
                datei = (Path(ordner[0]) / '_runtime/verteiler' / (auftrag + MERK)
                         if ordner else None)
                ziele.setdefault(auftrag, (None, None, None, (datei, ticket_nr)))
    except (OSError, VerteilerFehler, ValueError, KeyError) as exc:
        if isinstance(exc, OSError):
            (vorlauf if netz_fehler is None else netz_fehler).append('-')
        ergebnisse.append(_abbruch_ergebnis('-', None, False,
                                            'Auftragsliste nicht erreichbar: ' + _abbruch_grund(exc)))
    dran = []
    for auftrag, (pfad, puls, rechner, merk) in ziele.items():
        if puls is None and warten:
            try:
                puls = einstellungen()['puls_abstand_s']
            except (OSError, ValueError, KeyError) as exc:
                ergebnisse.append(_abbruch_ergebnis(auftrag, rechner, False,
                                                    'Einstellung unlesbar: ' + type(exc).__name__))
                continue
        dran.append((auftrag, pfad, puls, rechner, merk))
    return ergebnisse + _abbrechen_alle(dran, pause, warten=warten, melden=melden,
                                        netz_fehler=netz_fehler, vorlauf=vorlauf)


def abbrechen_vertreter(prozesse, ordner, *, pause=time.sleep, melden=None):
    """Nur die Auftraege genau dieser Vertreter-Prozesse ([pid, Startzeit])."""
    gesucht = [list(p) for p in prozesse if p]
    ergebnisse = []
    if not gesucht:
        return ergebnisse
    dran = []
    for pfad in _akten(ordner):
        try:
            a = _akte_lesen(pfad)
            kette = a.get('vertreter', ())  # Datei-Grenze: Akten von vor E3.
            if a['zustand'] not in _ZU_PRUEFEN or not any(k in gesucht for k in kette):
                continue
            dran.append((a['auftrag'], pfad, a['puls_abstand_s'], a.get('rechner'),
                         (pfad.with_suffix(MERK), a.get('ticket_nr'))))
        except (OSError, ValueError, KeyError) as exc:
            ergebnisse.append(_abbruch_ergebnis(pfad.stem, None, False,
                                                'Akte unlesbar: ' + type(exc).__name__))
    return ergebnisse + _abbrechen_alle(dran, pause, melden=melden)


def abbruch_zeilen(ergebnisse):
    zeilen = []
    for e in ergebnisse:
        if e.get('nicht_zuordenbar'):
            zeilen.append('[verteiler] Fern-Auftrag nicht zuordenbar (Akte ohne Ticket-Nummer), '
                          'nicht angerührt (unbestätigt): ' + e['auftrag'] + ' auf ' + e['rechner'])
        elif e['bestaetigt']:
            zeilen.append('[verteiler] Fern-Auftrag abgebrochen, Ende bestätigt: ' +
                          e['auftrag'] + ' auf ' + e['rechner'])
        else:
            zeilen.append('[verteiler] Fern-Auftrag läuft noch auf ' + e['rechner'] +
                          ' (unbestätigt): Auftrag ' + e['auftrag'] + '; ' + e['grund'])
    return zeilen


def _fortschritt_stderr(text):
    print(text, file=sys.stderr, flush=True)


def _ist_abbruch(exc):
    """Strg-C oder SystemExit: darf nur untergehen, wenn schon eine Ausnahme reist."""
    return isinstance(exc, (KeyboardInterrupt, SystemExit))


def baum_beenden(proc):
    """`kill_baum` fuer Abbruchwege: meldet ein unbelegtes Ende.

    Wirft nur einen Abbruch, und nur wenn der Aufrufer keine Ausnahme weiterreicht.
    """
    reicht_weiter = sys.exc_info()[1] is not None
    abbruch = None
    try:
        ende = adapter_puls.kill_baum(proc)
        if ende.voll_bestaetigt:
            return
        lage = ende.text()
    except BaseException as exc:  # auch zweites Strg-C: melden statt verdraengen
        lage = 'Abschuss-Fehler: ' + type(exc).__name__
        if _ist_abbruch(exc) and not reicht_weiter:
            abbruch = exc
    _melden(_fortschritt_stderr, '[verteiler] Prozessbaum-Ende unbestätigt (' + lage +
            '); ein überlebender Prozess kann noch einen Auftrag einreichen')
    if abbruch is not None:
        raise abbruch


def oertlich_dann_fern(oertlich, prozesse, ordner=None):
    """Oertlich aufraeumen, dann genau diese Vertreter fern abmelden.

    Die Abmeldung laeuft auch, wenn das oertliche Aufraeumen abbricht (zweites
    Strg-C, OSError). Dann wird das unbelegte Ende gemeldet und nicht geworfen,
    damit die Ursache des Aufrufers weiterreist; reicht er keine weiter, wird ein
    Strg-C/SystemExit nach der Abmeldung geworfen. Ausgeschaltet und ohne Kennung
    reist der Fehler wie ohne Verteiler weiter (keine Meldung, kein Netz).
    """
    reicht_weiter = sys.exc_info()[1] is not None
    abbruch = None
    try:
        oertlich()
    except BaseException as exc:
        if not any(prozesse) and not aktiv():
            raise
        _melden(_fortschritt_stderr, '[verteiler] Prozessbaum-Ende unbestätigt '
                '(Abschuss-Fehler: ' + type(exc).__name__ +
                '); ein überlebender Prozess kann noch einen Auftrag einreichen')
        if _ist_abbruch(exc) and not reicht_weiter:
            abbruch = exc
    finally:
        vertreter_abbrechen_und_melden(prozesse, ordner)
    if abbruch is not None:
        raise abbruch


def _rohre_schliessen(proc):
    """Rohre eines vielleicht noch lebenden Kindes schliessen, ohne zu warten.

    In einem eigenen Faden: unter Windows haelt ein lesender Faden die Sperre des
    Rohrs, `close()` blockierte sonst bis zum Ende des Kindes.
    """
    def schliessen():
        for rohr in (proc.stdin, proc.stdout, proc.stderr):
            try:
                if rohr is not None:
                    rohr.close()
            except (OSError, ValueError):
                pass  # Kaputtes Rohr: die Ausnahme des Aufrufers zaehlt.

    try:
        threading.Thread(target=schliessen, daemon=True).start()
    except BaseException as exc:  # Die Ursache des Aufrufers reist weiter.
        _melden(_fortschritt_stderr, '[verteiler] Rohre nicht geschlossen: ' + type(exc).__name__)


def lauf_vertreter(argv, **kwargs):
    """`subprocess.run` fuer einen Lauf, der ein Vertreter sein kann.

    Bei jeder Ausnahme (Strg-C, SystemExit, TimeoutExpired) endet erst der
    ganze Prozessbaum, dann wird genau dessen Fern-Auftrag abgebrochen; ein
    ueberlebender Enkel koennte sonst noch einreichen. Ausgeschaltet ist es
    `subprocess.run`.
    """
    if not aktiv():
        return subprocess.run(argv, **kwargs)
    eingabe = kwargs.pop('input', None)
    timeout = kwargs.pop('timeout', None)
    check = kwargs.pop('check', False)
    if kwargs.pop('capture_output', False):
        kwargs['stdout'] = kwargs['stderr'] = subprocess.PIPE
    if eingabe is not None:
        kwargs['stdin'] = subprocess.PIPE
    ordner = akten_ordner(kwargs.get('cwd'), argv=argv)
    gruppe = adapter_puls.prozessgruppe_kwargs()  # Voraussetzung fuer kill_baum.
    if 'creationflags' in gruppe:
        gruppe['creationflags'] |= kwargs.get('creationflags', 0)
    kwargs.update(gruppe)
    kennung = None
    abgebrochen = False
    proc = subprocess.Popen(argv, **kwargs)
    try:  # Ab hier ohne Luecke: auch `with` selbst ist ein Aufruf.
        kennung = kennung_falls_aktiv(proc)
        aus, fehl = proc.communicate(eingabe, timeout=timeout)
    except BaseException:
        abgebrochen = True
        oertlich_dann_fern(lambda: baum_beenden(proc), [kennung],
                           ordner)
        raise
    finally:
        if abgebrochen:  # Nie auf ein ueberlebendes Kind warten.
            proc.poll()
            _rohre_schliessen(proc)
        else:
            proc.__exit__(*sys.exc_info())  # Rohre schliessen und warten wie `with`.
    if check and proc.returncode:
        raise subprocess.CalledProcessError(proc.returncode, argv, aus, fehl)
    return subprocess.CompletedProcess(argv, proc.returncode, aus, fehl)


def akten_ordner(cwd=None, *, argv=()):
    """Ausdruecklicher Steuer-Ordner hat Vorrang vor dem Projekt-CWD."""
    steuer = None
    for i, wert in enumerate(argv):
        name, gleich, inhalt = str(wert).partition('=')
        if name in ('--control-root', '--steuer-root'):
            steuer = inhalt if gleich else argv[i + 1]
        if wert == '--':
            break
    wurzel = None if steuer is None else ticket_ordner_hier(steuer)
    if wurzel is None or not (wurzel / 'config/verteiler.json').is_file():
        wurzel = ticket_ordner_hier(cwd)
    return [] if wurzel is None else [wurzel]


def vertreter_abbrechen_und_melden(prozesse, ordner=None):
    """Fuer Abbruchwege: meldet jeden Fehler und verdraengt nie die Ursache.

    Reicht der Aufrufer keine Ausnahme weiter, wird ein Strg-C/SystemExit nach
    der Meldung geworfen; die Akte bleibt gemerkt bzw. offen.
    `ordner` darf eine Funktion sein: dann wird er erst hier ermittelt, sodass
    auch ein Abbruch dabei gemeldet wird.
    """
    reicht_weiter = sys.exc_info()[1] is not None
    abbruch = None
    try:
        if not any(prozesse):
            return []
        if ordner is None:
            ordner = akten_ordner
        if callable(ordner):
            ordner = ordner()
        ergebnisse = abbrechen_vertreter(prozesse, ordner, melden=_fortschritt_stderr)
    except BaseException as exc:  # auch zweites Strg-C: melden statt verdraengen
        ergebnisse = [_abbruch_ergebnis('-', None, False, 'Abbruch-Fehler: ' + type(exc).__name__)]
        if _ist_abbruch(exc) and not reicht_weiter:
            abbruch = exc
    try:
        for zeile in abbruch_zeilen(ergebnisse):
            print(zeile, file=sys.stderr, flush=True)
    except (OSError, ValueError):
        pass  # Kaputter Ausgabekanal darf die Ursache nicht verdraengen.
    if abbruch is not None:
        raise abbruch
    return ergebnisse


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description='Verteilte Auftraege starten oder abbrechen')
    unter = p.add_subparsers(dest='befehl', required=True)
    abbruch = unter.add_parser('abbrechen')
    abbruch.add_argument('--ticket', required=True)
    abbruch.add_argument('--steuer-root')
    lauf = unter.add_parser('lauf')
    lauf.add_argument('--steuer-root')
    lauf.add_argument('--ergebnis', action='append', default=[])
    lauf.add_argument('argv', nargs=argparse.REMAINDER)
    args = p.parse_args(argv)
    if args.befehl == 'lauf':
        return _lauf(args, p)
    treffer = re.fullmatch(r'(?:#|ticket-)?([0-9]+)', args.ticket)
    if treffer is None:
        p.error('--ticket erwartet eine Ticket-Nummer (<nr>, #<nr> oder ticket-<nr>)')
    nummer = treffer.group(1)
    wurzel = ticket_ordner_hier()
    # Projekt-Zweig bestimmt die Nummer, Steuerbaum beherbergt Marke und Akten.
    if args.steuer_root is not None:
        steuer = ticket_ordner_hier(args.steuer_root)
    elif wurzel is not None and (wurzel / 'config/verteiler.json').is_file():
        steuer = wurzel
    else:
        steuer = ticket_ordner_hier(ROOT)
    werkzeug_steuer = ticket_ordner_hier(ROOT)
    steuerbaeume = list(dict.fromkeys(r for r in (steuer, werkzeug_steuer)
                                     if r is not None and (r / 'config/verteiler.json').is_file()))
    for baum in list(steuerbaeume):
        haupt = Path(w.textgit(baum, 'worktree', 'list', '--porcelain', '-z')
                     .split('\0', 1)[0].removeprefix('worktree ')).resolve()
        if haupt not in steuerbaeume and (haupt / 'config/verteiler.json').is_file():
            steuerbaeume.append(haupt)
    zugeordnet = wurzel is not None and _zweig_ticket(wurzel) == nummer
    fremd = not zugeordnet or steuer is None or not (steuer / 'config/verteiler.json').is_file()
    # Projekt dient nur zur Ticket-Zuordnung. Akten und Marken gehoeren
    # ausschliesslich in den Steuerbaum, auch vor der ersten gepackten Akte.
    ergebnisse = abbrechen_ticket(nummer, steuerbaeume, melden=print)
    for zeile in abbruch_zeilen(ergebnisse):
        print(zeile)
    if not ergebnisse:
        print('[verteiler] Kein offener Fern-Auftrag fuer Ticket ' + nummer)
    if fremd:
        print('[verteiler] Dieser Ordner gehoert nicht zum Ticket ' + nummer + ' (Zweig): ein '
              'gerade packender Aufruf im Ticket-Ordner wurde nicht erreicht. '
              'Den Befehl im Ticket-Ordner wiederholen.')
    return 0 if not fremd and all(e['bestaetigt'] for e in ergebnisse) else 1


def _akte_speichern(a):
    w.json_schreiben(_akte_pfad(a), a)


def _akte_schreiben(a):
    # Ein noch laufender Vertreter darf eine Akte, deren offenes Ende nur noch
    # die Datei haelt, nicht zurueck auf 'offen' setzen - ausser die Liste hat
    # geantwortet. Wirklich erneutes Einreichen schreibt ueber _akte_speichern.
    # .get: geschrieben wird auch eine Akte, die noch keinen Zustand traegt.
    if a.get('zustand') in _ZU_PRUEFEN and not _angekommen(a):
        try:
            liegt = _akte_lesen(_akte_pfad(a))['zustand']
        except (OSError, ValueError, KeyError):
            liegt = None
        if liegt == 'ende_unbestaetigt':
            a = dict(a, zustand=liegt)
    _akte_speichern(a)


def _pfadwert(wert):
    p = Path(wert)
    # Wie der oertliche Prozess: relative Argumente beziehen sich auf sein CWD.
    return p.resolve()


def _lauf_pfadwert(wert):
    """Freie Argumente koennen pytest-IDs, Schalter oder gar keine Pfade sein."""
    schalter, gleich, inhalt = wert.partition('=')
    kandidat = inhalt if gleich and schalter.startswith('-') else wert
    try:
        pfad = kandidat.split('::', 1)[0]
        voll = _pfadwert(pfad)
        if '/' not in pfad and '\\' not in pfad and not voll.is_file():
            return None  # npm run build: ein Wort ist keine Ordner-Nennung.
        return voll
    except (OSError, ValueError):
        return None  # Betriebssystem-Grenze: freier Befehlstext, kein Pfad.


def _beigabe(pfad, blind, geheim):
    if geheim(str(pfad)):
        raise VerteilerFehler('Geheimnis-Dateiname: ' + pfad.name, 3)
    if not pfad.exists():
        raise VerteilerFehler('Genannter Pfad fehlt: ' + str(pfad))
    datei = pfad.name if pfad.is_file() else ''
    basis = pfad.parent if datei else pfad
    pfade = [pfad] if datei else sorted(p for p in w.nutzdateien(pfad, beiwerk_auslassen=False) if p.is_file())
    daten = {}
    for p in pfade:
        if geheim(str(p)):
            raise VerteilerFehler('Geheimnis-Dateiname: ' + p.name, 3)
        if p.is_symlink():
            raise VerteilerFehler('Beigabe ist Symlink: ' + str(p))
        daten[p.relative_to(basis).as_posix()] = base64.b64encode(p.read_bytes()).decode()
    return {'quelle': pfad.as_posix(), 'datei': datei, 'blind': blind, 'dateien': daten}


def _genannte_eingaben(root, pfad, daten, geheim, *, nur_ignoriert, beiwerk_auslassen=False):
    """Genannte Eingaben: nur ignoriertes Extra lesen, nie sauberen Bestand."""
    if not nur_ignoriert and not pfad.exists():
        raise VerteilerFehler('Genannter Pfad fehlt: ' + str(pfad))
    rel = pfad.relative_to(root).as_posix()
    if rel == '.':
        return set()  # Wurzel ist Arbeitsort, niemals ein genannter Eingabebaum.
    if pfad.is_dir():
        namen = {p.decode('utf-8') for p in w.git(
            root, '--literal-pathspecs', 'ls-files', '--others', '--ignored',
            '--exclude-standard', '-z', '--', rel).split(b'\0') if p}
        if not nur_ignoriert:
            namen.update(p.relative_to(root).as_posix() for p in
                         w.nutzdateien(pfad, beiwerk_auslassen=beiwerk_auslassen))
    elif pfad.is_file():
        namen = {rel}
        if nur_ignoriert and rel not in daten:
            ignoriert = w.git(root, '--literal-pathspecs', 'ls-files', '--others', '--ignored',
                              '--exclude-standard', '-z', '--', rel)
            if not ignoriert:
                namen.clear()
    else:
        namen = set()
    if beiwerk_auslassen and pfad.is_dir():
        namen = {p for p in namen if not w.beiwerk(p)}
    for p in namen:
        if p == w.META or p.startswith(w.META + '/'):
            raise VerteilerFehler('Reservierter Transportpfad: ' + p)
        if geheim(str(root / p)):
            raise VerteilerFehler('Geheimnis-Dateiname: ' + p, 3)
    daten.update(w.inhalte(root, namen))
    return namen


def _papier_karte(ticket, ordner):
    """Nur gegenchecks temporaere Wurzeln, dauerhafte Ordner bleiben echt."""
    return {(ticket / p).as_posix(): (ticket / '_runtime/@papier' / str(n)).as_posix()
            for n, p in enumerate(ordner)}


def _papier_inhalt(daten, karte):
    # Dateiformat-Grenze: binaere Beigaben bleiben bytegenau erhalten.
    try:
        text = daten.decode('utf-8')
    except UnicodeDecodeError:
        return daten
    return w.ersetzen(text, karte).encode('utf-8')


@contextmanager
def _ablage_sperre(ticket, puls_datei):
    """Ein Vertreter zur Zeit je Git-Ablage; Arbeitsbaeume teilen sie.

    Git vertraegt unter Windows kein gleichzeitiges Schreiben derselben Objekte.
    Betriebssystem-Sperre ohne Frist: sie endet auch mit dem Prozess.
    """
    ablage = w.textgit(ticket, 'rev-parse', '--path-format=absolute', '--git-common-dir')
    with open(Path(ablage) / 'ks-verteiler.lock', 'a+b') as f:
        f.seek(0)
        gemeldet = False
        while True:
            try:
                _os_lock_try(f)
                break
            except OSError as exc:
                # Nur "belegt" heisst warten; alles andere endet nie von selbst.
                if not isinstance(exc, (PermissionError, BlockingIOError)):
                    raise VerteilerFehler('verteiler_sperre_fehler: ' + type(exc).__name__ +
                                          ' errno ' + str(exc.errno)) from None
                text = '[verteiler] Warte auf einen anderen Auftrag an derselben Git-Ablage'
                if not gemeldet:
                    gemeldet = True
                    print(text, file=sys.stderr, flush=True)
                if puls_datei is not None:
                    adapter_puls.schreibe_puls(puls_datei, {'pid': os.getpid(), 'fremd_pid': os.getpid(),
                                             'zustand': 'wartet', 'text': text,
                                             'last_activity_at': time.time()})
                time.sleep(SPERRE_TAKT_S)
        try:
            yield
        finally:
            _os_unlock(f)


def packen(argv, *, ticket_ordner, server=None, blind_ordner=None, nur_fortsetzen=False,
           puls_datei=None):
    """Packen ohne Schieben; nach lokaler Aktensuche ggf. Projekt-origin pruefen.

    server ersetzt fuer Tests das Pflichtziel transport_server; nie origin.
    blind_ordner ist der ausdruecklich erlaubte externe Treue-Ordner.
    nur_fortsetzen sucht ausschliesslich eine passende Akte im Zustand
    uebernimmt; ohne Treffer None, niemals neuer Schnappschuss oder neue Akte.
    """
    ticket = Path(ticket_ordner).resolve()
    lauf = argv.lauf if isinstance(argv, LaufBefehl) else None
    arbeitsort = Path.cwd().resolve()
    arbeits_rel = arbeitsort.relative_to(ticket).as_posix() if arbeitsort.is_relative_to(ticket) else '.'
    config = einstellungen()
    server = _transport_server(config, server)
    scan, geheim = w.schutz(ROOT)
    werte = _argumente(argv) if lauf is None else {}  # Adapter-Schema gilt nicht fuer freie Befehle.
    if lauf is None and '--control-root' in werte and _pfadwert(werte['--control-root']) == ticket:
        cwd_root = ticket_ordner_hier(arbeitsort)
        if cwd_root is not None and cwd_root != ticket and (cwd_root / 'config/verteiler.json').is_file():
            # Nur mit ausdruecklichem Werkstueck ist der Aufrufbaum austauschbar.
            # Sonst wuerde der Adapter oertlich einen anderen Git-Stand bearbeiten.
            if '--workspace-root' not in werte:
                raise VerteilerFehler('Anderer Aufruf-Git-Stand: --workspace-root ausdruecklich angeben')
            arbeitsort = ticket / arbeitsort.relative_to(cwd_root)
            arbeits_rel = arbeitsort.relative_to(ticket).as_posix()
    projekt_root = _projekt_wurzel(argv, ticket, lauf=lauf is not None, arbeitsort=arbeitsort)
    # Eine ganze Git-Wurzel ist Arbeitsort, kein Ausschluss aller Eingaben.
    ausgabe_pfade = {_pfadwert(wert) for arg, wert in werte.items()
                    if arg == '--out-dir' and _pfadwert(wert) not in (ticket, projekt_root)}
    if not arbeitsort.is_relative_to(ticket) and (projekt_root is None or not arbeitsort.is_relative_to(projekt_root)):
        raise VerteilerFehler('Arbeitsordner liegt ausserhalb beider Git-Staende: ' + str(arbeitsort))
    projekt, projekt_daten = (None, {}) if projekt_root is None else _projekt_packen(projekt_root)
    if projekt is not None:
        projekt.update(texte=[], genannte_ziele=[], ausgabe_ziele=[])
    papier_ordner = []
    for arg in WURZEL_ARGUMENTE:
        if arg not in werte:
            continue
        p = _pfadwert(werte[arg])
        if (p.parent == ticket / '_runtime' and
                re.fullmatch(r'papier_[^/]+_[^/]+', p.name)):
            rel = p.relative_to(ticket).as_posix()
            if rel not in papier_ordner:
                papier_ordner.append(rel)
    papier_karte = _papier_karte(ticket, papier_ordner)
    papier_relkarte = {Path(p).relative_to(ticket).as_posix():
                       Path(z).relative_to(ticket).as_posix() for p, z in papier_karte.items()}
    head = w.textgit(ticket, 'rev-parse', 'HEAD')
    origin = _adresse_bereinigen(w.textgit(ticket, 'remote', 'get-url', 'origin'))
    zweig = re.match(r'ticket/(\d+)-', w.textgit(ticket, 'rev-parse', '--abbrev-ref', 'HEAD'))
    if projekt_root is not None:
        projekt_zweig = re.match(r'ticket/(\d+)-', w.textgit(projekt_root, 'rev-parse', '--abbrev-ref', 'HEAD'))
        if projekt_zweig is not None:
            zweig = projekt_zweig
    ticket_nr = None if zweig is None else zweig.group(1)
    main = w.textgit(ticket, 'for-each-ref', '--format=%(objectname)',
                     'refs/remotes/origin/main')
    origin_main = main if main else None
    repos = w.git_ordner(ticket, ignorierte=False)
    if repos:
        raise VerteilerFehler('Eigenes Git-Repo beim Packen: ' + ', '.join(repos))
    pfade = w.dateien(ticket)
    if any(p == w.META or p.startswith(w.META + '/') for p in pfade):
        raise VerteilerFehler('Reservierter Transportpfad existiert: ' + w.META)
    # Dateinamen vor dem ersten Lesen pruefen, auch bei ignorierten Beigaben.
    for p in pfade:
        if geheim(str(ticket / p)):
            raise VerteilerFehler('Geheimnis-Dateiname: ' + p, 3)
    # diff schreibt trotz --no-optional-locks Statdaten: nur die Kopie auffrischen.
    with w.mit_index_kopie(ticket) as env:
        geaendert = set(p.decode('utf-8') for p in w.git(
            ticket, '--no-optional-locks', 'diff', 'HEAD', '--no-renames', '--name-only', '-z', env=env).split(b'\0') if p)
    geaendert.update(p.decode('utf-8') for p in w.git(
        ticket, 'ls-files', '--others', '--exclude-standard', '-z').split(b'\0') if p)
    daten = w.inhalte(ticket, geaendert)
    texte = []
    beigaben = []
    befehl = []
    norm = []
    runtime_ziele = set()
    genannte_ziele = set()
    pruef_extra = set()
    blind = (None if lauf is not None else _blind_workspace(argv, ticket)) if blind_ordner is None else Path(blind_ordner).resolve()
    i = 0
    while i < len(argv):
        arg, gleich, wert = argv[i].partition('=')
        if lauf is None and arg in WEGLASSEN:
            i += 1 if gleich else 2
            continue
        if lauf is None and arg in DATEI_ARGUMENTE + WURZEL_ARGUMENTE:
            if not gleich:
                i += 1
                wert = argv[i]
            pfad = _pfadwert(wert)
            if projekt_root is not None and pfad.is_relative_to(projekt_root):
                rel = pfad.relative_to(projekt_root).as_posix()
                if rel != '.':
                    projekt['genannte_ziele'].append(rel)
                if arg == '--out-dir' and rel != '.':
                    projekt['ausgabe_ziele'].append(rel)
                if arg in DATEI_ARGUMENTE or (arg != '--out-dir' and rel.startswith('_runtime/') and pfad.exists()):
                    _genannte_eingaben(projekt_root, pfad, projekt_daten['dateien'], geheim,
                                      nur_ignoriert=False, beiwerk_auslassen=arg != '--stand-ordner')
                if arg in ('--prompt-file', '--papier-datei'):
                    projekt['texte'].append(rel)
                befehl += [arg, pfad.as_posix()]
                norm += [arg, '@projekt/' + pfad.relative_to(projekt_root).as_posix()]
                i += 1
                continue
            if arg in WURZEL_ARGUMENTE and not pfad.is_relative_to(ticket) and pfad != blind:
                raise VerteilerFehler('Wurzel ohne Git-Stand: ' + str(pfad))
            if pfad.is_relative_to(ticket):
                rel = pfad.relative_to(ticket).as_posix()
                if rel != '.':
                    genannte_ziele.add(rel)
                if arg in DATEI_ARGUMENTE or (arg != '--out-dir' and rel.startswith('_runtime/') and pfad.exists()):
                    pruef_extra.update(_genannte_eingaben(ticket, pfad, daten, geheim,
                                                         nur_ignoriert=False))
                if arg in ('--prompt-file', '--papier-datei'):
                    texte.append(rel)
                if rel.startswith('_runtime/'):
                    runtime_ziele.add(rel)
                befehl += [arg, pfad.as_posix()]
                norm += [arg, ('eingabetext:' + str(len(texte) - 1))
                         if arg in ('--prompt-file', '--papier-datei') else rel]
            else:
                bei = _beigabe(pfad, pfad == blind, geheim)
                bei['text'] = arg in ('--prompt-file', '--papier-datei')
                if not any(b['quelle'] == bei['quelle'] for b in beigaben):
                    beigaben.append(bei)
                befehl += [arg, pfad.as_posix()]
                index = next(n for n, b in enumerate(beigaben) if b['quelle'] == bei['quelle'])
                norm += [arg, 'beigabe:' + str(index)]
            i += 1
            continue
        # Reist mit, zaehlt aber nicht zu Identitaet und Fingerabdruck: der
        # Wahl-Grund aendert sich mit dem Kontostand, der Auftrag nicht.
        if lauf is None and arg in MITSCHRIFT_ARGUMENTE:
            befehl += [arg, wert if gleich else argv[i + 1]]
            i += 1 if gleich else 2
            continue
        if i == 0 and Path(argv[i]).name.lower() in ('python', 'python3', 'python.exe', Path(sys.executable).name.lower()):
            befehl.append('@python')
            norm.append('@python')
        else:
            pfad = _pfadwert(argv[i]) if lauf is None else _lauf_pfadwert(argv[i])
            befehl.append(argv[i])
            norm.append(w.ersetzen(argv[i], {ticket.as_posix(): '@ticket'}) if lauf is not None else argv[i])
            if pfad is not None and pfad.is_relative_to(ticket):
                rel = pfad.relative_to(ticket).as_posix()
                if rel.startswith('_runtime/'):
                    runtime_ziele.add(rel)
        i += 1
    if lauf is not None:
        runtime_ziele.update(lauf['ergebnisse'])
    # Auftragstext: genannte existierende Pfade unter Ticket mitnehmen.
    # Andere absolute Pfade sind nur Hinweise (z.B. Verbot des Hauptordners).
    hinweise = []
    auftragstexte = [daten[p].decode('utf-8') for p in texte]
    if projekt is not None:
        auftragstexte += [projekt_daten['dateien'][p].decode('utf-8') for p in projekt['texte']]
    auftragstexte += [base64.b64decode(b['dateien'][b['datei']]).decode('utf-8')
                      for b in beigaben if b['text'] and b['datei']]
    kandidaten = {}
    for text in auftragstexte:
        # Quoted paths may contain spaces; unquoted paths end at whitespace.
        # JSON-escaped prompt strings use the same delimiters after decoding.
        text = text.replace('\\"', '"').replace('\\\\', '/').replace('\\', '/')
        wurzeln = [ticket] if projekt_root is None else [ticket, projekt_root]
        anfang = '(?:' + '|'.join(re.escape(r.as_posix()) + '/' for r in wurzeln) + r'|(?:\./)?_runtime/)'
        muster = (r'''["'`](''' + anfang + r'''[^"'`\n]+)["'`]|(?<![\w/])(''' +
                  anfang + r'''[^\s"'`<>|]+)''')
        treffer_pfade = [(z or w, False) for z, w in re.findall(muster, text, flags=re.IGNORECASE)]
        # Relative Ordner sind nur Hinweise, niemals Ergebnis-Pflichten.
        treffer_pfade += [(z or w, True) for z, w in re.findall(
            r'''["'`]([^"'`\n]+)["'`]|([^\s"'`<>|]+)''', text)]
        for treffer, nur_hinweis in treffer_pfade:
            treffer = re.sub(r':\d+(?::\d+)?$', '', treffer.rstrip('.,;:)!?'))
            try:
                p = Path(treffer)
                if nur_hinweis and (p.is_absolute() or not p.parts or '..' in p.parts):
                    continue
                voll = (Path.cwd() / p).resolve()
                basis = (projekt_root if projekt_root is not None and voll.is_relative_to(projekt_root) else ticket)
                if not voll.is_relative_to(basis):
                    continue
                ist_ordner = voll.is_dir()
                if nur_hinweis and not ist_ordner:
                    continue
            except (OSError, ValueError):
                # Freitext, etwa Base64 oder ein ungueltiger Dateiname, ist kein Pfad.
                continue
            rel = voll.relative_to(basis).as_posix()
            if rel == '.':
                continue
            teile = [p.casefold() for p in Path(rel).parts]
            if '.git' in teile or teile[:2] == ['_runtime', 'verteiler']:
                continue
            schluessel = (basis, rel)
            if schluessel in kandidaten:
                nur_hinweis = nur_hinweis and kandidaten[schluessel][2]
            kandidaten[schluessel] = (voll, ist_ordner, nur_hinweis)
    for (basis, rel), (voll, ist_ordner, nur_hinweis) in kandidaten.items():
        ist_ausgabe = any(voll.is_relative_to(p) for p in ausgabe_pfade)
        if basis == projekt_root:
            if not nur_hinweis:
                projekt['genannte_ziele'].append(rel)
                if not ist_ausgabe and (voll.is_file() or (ist_ordner and rel.startswith('_runtime/'))):
                    _genannte_eingaben(basis, voll, projekt_daten['dateien'], geheim,
                                      nur_ignoriert=False, beiwerk_auslassen=True)
            continue
        if not nur_hinweis:
            genannte_ziele.add(rel)
            if rel.startswith('_runtime/'):
                runtime_ziele.add(rel.rstrip('/'))
        if ist_ordner and not rel.startswith('_runtime/'):
            ignoriert = w.git(ticket, '--literal-pathspecs', 'ls-files', '--others',
                             '--ignored', '--exclude-standard', '-z', '--', rel)
            mitreisend = w.git(ticket, '--literal-pathspecs', 'ls-files', '--cached',
                               '--others', '--exclude-standard', '-z', '--', rel) if ignoriert else b''
            if ignoriert and not mitreisend:
                hinweis = '[verteiler] Genannter ignorierter Ordner reist nicht mit: ' + voll.as_posix()
                hinweise.append(hinweis)
                print(hinweis, file=sys.stderr, flush=True)
        if not nur_hinweis and not ist_ausgabe and (voll.is_file() or (ist_ordner and rel.startswith('_runtime/'))):
            pruef_extra.update(_genannte_eingaben(ticket, voll, daten, geheim, nur_ignoriert=False))
    # Bestehende Pfadargumente ausserhalb der erlaubten Liste nicht still verlieren.
    for arg in befehl[1:]:
        if (arg == ticket.as_posix() or
                (arg.startswith('-') and (lauf is None or '=' not in arg))):
            continue
        voll = _pfadwert(arg) if lauf is None else _lauf_pfadwert(arg)
        if voll is None or any(voll.is_relative_to(p) for p in ausgabe_pfade):
            continue
        if lauf is not None and voll.is_relative_to(ticket):
            if voll.relative_to(ticket).as_posix() in lauf['ergebnisse']:
                continue  # Output-only: weder Eingabe lesen noch als solche pruefen.
        basis = projekt_root if projekt_root is not None and voll.is_relative_to(projekt_root) else ticket
        if voll == basis:
            continue
        if lauf is not None and voll.is_relative_to(basis):
            rel = voll.relative_to(basis).as_posix()
            if basis == projekt_root:
                projekt['genannte_ziele'].append(rel)
                _genannte_eingaben(basis, voll, projekt_daten['dateien'], geheim,
                                  nur_ignoriert=True, beiwerk_auslassen=True)
            elif rel not in lauf['ergebnisse']:
                pruef_extra.update(_genannte_eingaben(basis, voll, daten, geheim,
                                                      nur_ignoriert=True, beiwerk_auslassen=True))
                genannte_ziele.add(rel)
            continue
        if basis == projekt_root:
            continue
        elif voll.exists() and voll.is_file() and voll.is_relative_to(ticket):
            rel = voll.relative_to(ticket).as_posix()
            if lauf is not None and rel in set(pfade) - geaendert:
                continue
            if rel not in daten:
                bei = _beigabe(voll, False, geheim)
                daten[rel] = base64.b64decode(bei['dateien'][bei['datei']])
            pruef_extra.add(rel)
        elif (voll.exists() and not voll.is_relative_to(ticket) and
              not any(voll.as_posix().startswith(b['quelle']) for b in beigaben)):
            raise VerteilerFehler('Genannter Pfad ausserhalb des Pakets: ' + str(voll))
    # Nur offene Aenderungen/Beigaben scannen, nicht den unveraenderten Bestand
    # (dieser enthaelt die eigenen Muster des Scanners). Bei `lauf` reist eine
    # genannte Datei, die versioniert und gegen HEAD unveraendert ist, nur als
    # Bestand; neu, geaendert und ignoriert wird weiterhin geprueft.
    unveraenderter_bestand = (set(pfade) - geaendert) if lauf is not None else set()
    geaendert.update(texte)
    geaendert.update(pruef_extra)
    pruefdaten = {p: d for p, d in daten.items()
                  if (p in geaendert or p.startswith('_runtime/'))
                  and p not in unveraenderter_bestand}
    for nr, b in enumerate(beigaben):
        pruefdaten.update({f'beigabe/{nr}/{p}': base64.b64decode(d) for p, d in b['dateien'].items()})
    pruefdaten['befehl'] = json.dumps(befehl).encode()
    if lauf is not None:
        pruefdaten['lauf_umgebung'] = json.dumps(lauf['umgebung']).encode()
    funde = w.pruefen(pruefdaten, scan, geheim)
    if funde:
        raise VerteilerFehler('Geheimnis-Treffer: ' + ', '.join(funde), 3)
    if projekt is not None:
        projekt_inhalte = projekt_daten['dateien']
        funde = w.pruefen({p: d for p, d in projekt_inhalte.items() if d is not None}, scan, geheim)
        if funde:
            raise VerteilerFehler('Geheimnis-Treffer im Projekt: ' + ', '.join(funde), 3)
        projekt['summen'] = {p: None if d is None else w.summe(d) for p, d in projekt_inhalte.items()}
    summen = {p: w.summe(d) for p, d in daten.items()}
    # Fehlen = None, nicht der LF-Inhalt des Git-Index.
    for p in geaendert:
        if p not in summen:
            summen[p] = None
    fingerprint_daten = {p: s for p, s in summen.items()
                         if not any(p.startswith(x) for x in config['protokoll_ausgaben'])}
    if lauf is not None:
        for ziel in lauf['ergebnisse'].values():
            p = Path(ziel['pfad'])
            if p.is_relative_to(ticket):
                fingerprint_daten.pop(p.relative_to(ticket).as_posix(), None)
    # Pfadnamen der Eingabedateien sind zufaellig; nur deren Inhalt zaehlt.
    for p in texte:
        fingerprint_daten.pop(p, None)
    # Nur Pfadidentitaeten von Papieren normalisieren, nicht ihre Inhalte verlieren.
    fp_karte = {b['quelle']: '@beigabe/' + str(n) for n, b in enumerate(beigaben)}
    fp_karte.update({(ticket / p).as_posix(): '@eingabetext/' + str(n)
                     for n, p in enumerate(texte)})
    fp_karte.update(papier_karte)
    norm = [w.ersetzen(w.ersetzen(arg, papier_karte), papier_relkarte) for arg in norm]
    fingerprint_daten = {
        w.ersetzen(p, papier_relkarte):
        (w.summe(_papier_inhalt(daten[p], fp_karte))
         if p in daten and w.ersetzen(p, papier_relkarte) != p else s)
        for p, s in fingerprint_daten.items()}

    def aktuelle_summe(p):
        real = w.ersetzen(p, {z: q for q, z in papier_relkarte.items()})
        voll = ticket / real
        if not voll.is_file():
            return None
        roh = voll.read_bytes()
        return w.summe(_papier_inhalt(roh, fp_karte) if real != p else roh)

    def text_summe(roh):
        return w.summe(w.ersetzen(roh.decode('utf-8'), fp_karte).encode('utf-8'))

    beigaben_fp = []
    for b in beigaben:
        inhalt = {p: (text_summe(base64.b64decode(d)) if b['text'] else
                      w.summe(base64.b64decode(d))) for p, d in b['dateien'].items()}
        beigaben_fp.append({'blind': b['blind'], 'text': b['text'],
                            'inhalt': list(inhalt.values()) if b['datei'] else inhalt})
    identitaet = {'ticket': ticket.as_posix(), 'cwd': arbeits_rel, 'argv': norm, 'head': head,
                  'beigaben': beigaben_fp, 'server': server,
                  'origin': origin}
    if lauf is not None:
        identitaet['lauf_umgebung'] = lauf['umgebung']
    if projekt is not None:
        identitaet['projekt'] = {k: projekt[k] for k in ('ticket_ordner', 'head', 'origin')}
        identitaet['projekt']['cwd'] = (arbeitsort.relative_to(projekt_root).as_posix()
                                          if arbeitsort.is_relative_to(projekt_root) else None)
    identitaet = w.summe(json.dumps(identitaet, sort_keys=True).encode())
    text_summen = [text_summe(daten[p]) for p in texte]
    fp = w.summe(json.dumps({'identitaet': identitaet, 'dateien': fingerprint_daten,
                            'projekt': None if projekt is None else projekt['summen'],
                            'text_summen': text_summen},
                           sort_keys=True).encode())
    ordner = ticket / '_runtime/verteiler'
    if ordner.exists():
        for pfad in sorted(ordner.glob('*.json')):
            alt = json.loads(w.lesen_mit_wiederholung(pfad))
            halb = False
            if alt['zustand'] == 'übernimmt' and alt['identitaet'] == identitaet:
                vorher = alt['fingerprint_daten']
                ergebnisse = alt['ergebnis_summen']
                alte_papiere = {q: '_runtime/@papier/' + str(n)
                                for n, q in enumerate(alt.get('papier_ordner', []))}
                alte_texte = [w.ersetzen(p, alte_papiere) for p in alt['texte']]
                halb = (len(text_summen) == len(alt['text_summen']) and
                        all(s == alt['text_summen'][i] or
                            (alte_texte[i] in ergebnisse and s == ergebnisse[alte_texte[i]])
                            for i, s in enumerate(text_summen)) and
                        all((p in fingerprint_daten, fingerprint_daten.get(p)) ==
                            (p in vorher, vorher.get(p)) or
                            (p in ergebnisse and
                             aktuelle_summe(p) == ergebnisse[p])
                            for p in set(fingerprint_daten) | set(vorher)))
            if halb and projekt is not None:
                vorher_projekt = alt['projekt']['summen']
                resultate = alt['projekt_ergebnis_summen']
                halb = all(projekt['summen'].get(p) == vorher_projekt.get(p) or
                           (p in resultate and
                            (w.summe((projekt_root / p).read_bytes()) if (projekt_root / p).is_file() else None) == resultate[p])
                           for p in set(projekt['summen']) | set(vorher_projekt))
            if ((alt['fingerabdruck'] == fp or halb) and
                    alt['zustand'] in (('übernimmt',) if nur_fortsetzen else ('offen', 'übernimmt'))):
                print('[verteiler] offenen Auftrag wiedergefunden: ' + alt['auftrag'], file=sys.stderr)
                if lauf is not None:
                    # Ergebnisziele gehoeren diesem Aufruf, nicht der geteilten Akte.
                    alt['lauf'] = lauf
                if papier_ordner:
                    # Die Transportakte behaelt ihre Originalpfade. Nur die
                    # Rueckgabe wird auf die Wurzeln dieses Aufrufs gerichtet.
                    alt['papier_aktuell'] = papier_ordner
                    _akte_schreiben(alt)
                return alt
        if not nur_fortsetzen:
            print('[verteiler] kein offener Auftrag fuer diesen Stand; neuer Auftrag', file=sys.stderr)
    if nur_fortsetzen:
        return None
    auftrag = uuid.uuid4().hex
    if projekt is not None:
        projekt_daten = _projekt_buendel(projekt, projekt_daten, puls_datei)
    # Blindes Workspace zuerst auspacken; darunterliegende Papiere benutzen es.
    beigaben.sort(key=lambda b: not b['blind'])
    paket = {'ticket_ordner': ticket.as_posix(), 'head': head, 'argv': befehl,
             'origin': origin, 'origin_main': origin_main,
             'arbeits_rel': arbeits_rel, 'genannte_ziele': sorted(genannte_ziele | runtime_ziele),
             'blind_ordner': None if blind is None else blind.as_posix(),
             'beigaben': beigaben, 'texte': texte}
    if lauf is not None:
        paket['lauf'] = lauf
    if projekt is not None:
        paket['projekt'] = projekt
        paket['arbeitsordner'] = arbeitsort.as_posix()
        daten.update(projekt_daten)
    daten[w.META + '/auftrag.json'] = json.dumps(paket, ensure_ascii=True).encode()
    commit_daten = dict(daten)
    commit_daten.update({p: None for p, s in summen.items() if s is None})
    with _ablage_sperre(ticket, puls_datei):
        sha = w.commit(ticket, commit_daten, [head], schnappschuss=True)
    a = {'auftrag': auftrag, 'ticket_ordner': ticket.as_posix(), 'head': head, 'fingerabdruck': fp,
         'eingabe': sha, 'eingabe_ref': 'refs/ks-auftrag/' + auftrag + '/eingabe',
         'server': str(server), 'origin': origin, 'origin_main': origin_main,
         'main_ref': 'refs/ks-auftrag/' + auftrag + '/main', 'hinweise': hinweise,
         'summen': summen, 'runtime_ziele': sorted(runtime_ziele),
         'identitaet': identitaet, 'fingerprint_daten': fingerprint_daten,
         'texte': texte, 'text_summen': text_summen,
         'papier_ordner': papier_ordner, 'papier_aktuell': papier_ordner,
         'helfer_lauf': '--helfer-lauf' in argv,
         'zustand': 'offen', 'eingereicht': time.time(), 'ablehnungen': [],
         'ticket_nr': ticket_nr,
         'puls_abstand_s': config['puls_abstand_s']}
    if lauf is not None:
        a['lauf'] = lauf
    if projekt is not None:
        a['projekt'] = projekt
    _akte_schreiben(a)
    return a


def warten(auftrag, *, ticket_ordner, puls_datei, pause=time.sleep):
    """Warten ohne Stoppuhr; fertig ohne Ref ist ein eigener Fehlerweg."""
    a = json.loads(w.lesen_mit_wiederholung(Path(ticket_ordner) / '_runtime/verteiler' / (auftrag + '.json')))
    while True:
        stand = _lage_mit_wiederholung(a, puls_datei, pause)
        a['ablehnungen'] = stand['ablehnungen']
        a['rechner'] = stand['rechner']
        if stand['zuweisung'] or stand['rechner']:  # Je gesehen: kann nicht mehr neu ankommen.
            a['einreichen_beantwortet'] = True
        if 'grund' in stand:
            a['listen_grund'] = stand['grund']
        a['zuweisung'] = stand['zuweisung']
        _akte_schreiben(a)
        if stand['zustand'] in ('fertig', 'eigener_fehler'):
            if not stand['zuweisung']:
                eins = _zustand_setzen(a, 'beendet_ohne_ergebnis', _stellen_einmal(auftrag))
                raise VerteilerFehler('beendet_ohne_ergebnis: ' + str(stand['rechner']) +
                                     ' / keine Zuweisung' + _gemerkt_zeile(eins))
            ref = 'refs/ks-auftrag/' + auftrag + '/' + stand['zuweisung']
            try:
                vorhanden = w.textgit(ticket_ordner, 'ls-remote', a['server'], ref)
            except (OSError, w.TransportFehler):
                _hol_puls(a, puls_datei, 'ls-remote')
                pause(a['puls_abstand_s'])
                continue
            if not vorhanden:
                eins = _zustand_setzen(a, 'beendet_ohne_ergebnis', _stellen_einmal(auftrag))
                raise VerteilerFehler('beendet_ohne_ergebnis: ' + str(stand['rechner']) + ' / ' +
                                     stand['zuweisung'] + _gemerkt_zeile(eins))
            a['ergebnis_ref'] = ref
            _akte_schreiben(a)
            return a
        if stand['zustand'] == 'unbekannt':
            _verschwunden(a)
            raise VerteilerFehler('auftrag_verschwunden: ' + auftrag +
                                 '; neuer Aufruf reicht den aktuellen Stand neu ein')
        if stand['zustand'] == 'abgebrochen':
            # Nicht wiederaufnehmen; ob alles endete, belegt erst ein Abbruch.
            _zustand_setzen(a, 'abbruch_gesehen')
            raise VerteilerFehler('verteiler_abgebrochen: Auftrag abgebrochen: ' + auftrag)
        if puls_datei is not None:  # Direkter run-Aufruf hat keinen Puls-Leser.
            adapter_puls.schreibe_puls(puls_datei, {'pid': os.getpid(), 'fremd_pid': os.getpid(),
                                     'zustand': stand['zustand'],
                                     'text': json.dumps(stand, ensure_ascii=True),
                                     'last_activity_at': time.time()})
        pause(a['puls_abstand_s'])


def _lage_mit_wiederholung(a, puls_datei, pause=time.sleep, abfrage=None):
    while True:
        try:
            return (lage if abfrage is None else abfrage)(a['auftrag'])
        except OSError as exc:
            if isinstance(exc, HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                raise VerteilerFehler('auftragsliste_http_fehler: Status ' + str(exc.code)) from None
            text = '[verteiler] Lage-Verbindung unterbrochen; Abfrage wird wiederholt'
            a.setdefault('listen_aussetzer', []).append(text)
            _akte_schreiben(a)
            print(text, file=sys.stderr, flush=True)
            if puls_datei is not None:
                adapter_puls.schreibe_puls(puls_datei, {'pid': os.getpid(), 'fremd_pid': os.getpid(),
                                         'zustand': 'wartet', 'text': text,
                                         'last_activity_at': time.time()})
            pause(a['puls_abstand_s'])


def _alten_lauf_abwarten(a, puls_datei, pause=time.sleep):
    """Vor dem Neu-Einreichen auf das gemeldete Ende des alten Laufs warten.

    Keine Stoppuhr. Ein Rechner, der lost/unknown ist, haelt den Neustart nicht
    auf; das Ende bleibt dann gemerkt, ein spaeterer Stopp findet es.
    """
    while True:
        gemeldet = _lage_mit_wiederholung(a, puls_datei, pause, zuweisungen)
        stellen = gemeldet or []
        laufend = [z for z in stellen if z['status'] in ('running', 'pending')]
        if not laufend:
            break
        a['rechner'] = laufend[-1]['rechner']
        if puls_datei is not None:
            adapter_puls.schreibe_puls(puls_datei, {'pid': os.getpid(), 'fremd_pid': os.getpid(),
                                     'zustand': 'wartet',
                                     'text': '[verteiler] Alter Lauf endet noch auf ' +
                                             str(a['rechner']),
                                     'last_activity_at': time.time()})
        pause(a['puls_abstand_s'])
    weg = [z for z in stellen if z['status'] in ('lost', 'unknown')]
    if stellen:
        a['rechner'] = (weg or stellen)[-1]['rechner']
    datei = _akte_pfad(a).with_suffix(MERK)
    eins = _zustand_setzen(a, 'abgebrochen', gemeldet, datei)
    if eins is not None:
        print(abbruch_zeilen([eins])[0], file=sys.stderr, flush=True)
    if a['zustand'] != 'abgebrochen':
        raise VerteilerFehler('verteiler_ende_nicht_gemerkt: Auftrag: ' + a['auftrag'])
    if stellen and not weg:
        _vergessen(datei)


def _marke_pruefen(a, marken):
    """Seit Aufruf-Beginn abgebrochen: nichts (mehr) laufen lassen und enden."""
    if not _abgebrochen_seit(a, marken):
        return
    zeilen = []
    if a.get('listen_eingereicht'):
        # Jetzt eingereicht: ein frueher bestaetigter Abbruch gilt nicht mehr.
        _zustand_setzen(a, 'offen')
        pfad = _akte_pfad(a)
        eins = _abbrechen_einen(a['auftrag'], pfad, a['puls_abstand_s'], a.get('rechner'),
                                (pfad.with_suffix(MERK), a.get('ticket_nr')), time.sleep,
                                melden=_fortschritt_stderr)
        zeilen = [] if eins is None else abbruch_zeilen([eins])
    else:
        _zustand_setzen(a, 'abgebrochen')  # Nichts eingereicht.
    raise VerteilerFehler('; '.join(
        ['verteiler_abgebrochen: Auftrag abgebrochen: ' + a['auftrag']] + zeilen))


def _verschwunden(a):
    eins = _zustand_setzen(a, 'verschwunden', None)
    if a['zustand'] != 'verschwunden':
        raise VerteilerFehler('verteiler_ende_nicht_gemerkt: Auftrag: ' + a['auftrag'] +
                             _gemerkt_zeile(eins))
    if eins is not None:
        print(abbruch_zeilen([eins])[0], file=sys.stderr, flush=True)
    print('[verteiler] Auftrag verschwunden: ' + a['auftrag'] +
          '; aktueller Stand wird beim naechsten Aufruf neu eingereicht', file=sys.stderr)


def _hol_puls(a, puls_datei, schritt):
    text = '[verteiler] ' + schritt + ' fehlgeschlagen; Holen wird wiederholt'
    print(text, file=sys.stderr, flush=True)
    if puls_datei is not None:
        adapter_puls.schreibe_puls(puls_datei, {'pid': os.getpid(), 'fremd_pid': os.getpid(),
                                 'zustand': 'holt', 'text': text, 'last_activity_at': time.time()})


def _datei_uebernahme(a, stand, p, ziel, daten, rueckkarte, meldungen, ergebnis_ordner, *,
                       text=False, papier=False, papier_rueckkarte=None):
    """Ein Konflikt-/Ignoriert-/Textpfad-Vertrag fuer Steuerbaum und Werkstueck."""
    root = Path(stand['ticket_ordner'])
    voll = w.sicherer_pfad(root, ziel)
    if daten is None and voll.is_dir() and ziel not in ergebnis_ordner:
        raise VerteilerFehler('verteiler_konflikt: Ordner am Loeschziel: ' + ziel +
                             '; Auftrag: ' + a['auftrag'] + '; Ergebnis-Ref: ' + a['ergebnis_ref'])
    if daten is not None and text:
        daten = _papier_inhalt(daten, rueckkarte)
    aktuell_daten = voll.read_bytes() if voll.is_file() else None
    aktuell = None if aktuell_daten is None else w.summe(aktuell_daten)
    neu = None if daten is None else w.summe(daten)
    alt = stand['summen'].get(p) if ziel == p or papier else None
    if papier and aktuell_daten is not None:
        original = _papier_inhalt(aktuell_daten, {z: q for q, z in papier_rueckkarte.items()})
        if w.summe(original) == alt:
            alt = aktuell
    umgeleitet = False
    if ziel == p and p not in stand['summen'] and aktuell_daten is not None and aktuell != neu:
        ignoriert = w.git(root, '--literal-pathspecs', 'ls-files', '--others', '--ignored',
                          '--exclude-standard', '-z', '--', p)
        if ignoriert:
            # Bei zwei Staenden koennen beide denselben relativen Dateinamen
            # liefern. Getrennte Namensraeume verhindern Kollisionen im Aktenbaum.
            raum = ('steuer/' if root == Path(a['ticket_ordner']) else 'projekt/') if 'projekt' in a else ''
            ziel = '_runtime/verteiler/' + a['auftrag'] + '/' + raum + p
            voll = w.sicherer_pfad(a['ticket_ordner'], ziel)
            meldungen.append('[verteiler] Vorhandene ignorierte Datei bleibt: ' +
                             (root / p).as_posix() + '; Ergebnis: ' + voll.as_posix())
            aktuell = w.summe(voll.read_bytes()) if voll.is_file() else None
            alt = None
            umgeleitet = True
    passend = aktuell == alt
    if not umgeleitet and ziel == p and p not in stand['summen'] and aktuell != neu:
        eintrag = w.git(root, '--literal-pathspecs', 'ls-tree', '-z', stand['head'], '--', p)
        passend = aktuell is None and (not eintrag or eintrag.split()[1] == b'tree')
        if eintrag and aktuell_daten is not None:
            blob = w.textgit(root, 'hash-object', '--path=' + p, '--stdin', eingabe=aktuell_daten)
            kopf, name = eintrag.rstrip(b'\0').split(b'\t', 1)
            passend = name.decode('utf-8') == p and kopf.split()[2].decode() == blob
    if aktuell != neu and not passend:
        art = 'Projekt' if root != Path(a['ticket_ordner']) else 'Konflikt'
        raise VerteilerFehler('verteiler_konflikt: ' + art + ', nichts uebernommen: ' + p +
                             '; Auftrag: ' + a['auftrag'] + '; Ergebnis-Ref: ' + a['ergebnis_ref'])
    return (voll, daten, aktuell == neu), neu, umgeleitet


def _projekt_uebernahme(a, ergebnis, ref, rueckkarte, meldungen):
    """Nur planen; keine Platte schreiben, bis BEIDE Staende konfliktfrei sind."""
    projekt = a['projekt']
    schreiben, summen = [], {}
    resultate = ergebnis['projekt']['dateien']
    ergebnis_ordner = {elter.as_posix() for p, wert in resultate.items() if wert is not None
                       for elter in Path(p).parents}
    for p, vorhanden in resultate.items():
        daten = (None if vorhanden is None else
                 w.lesen(a['ticket_ordner'], ref, w.META + '/projekt_ergebnis/' + p))
        plan, neu, umgeleitet = _datei_uebernahme(
            a, projekt, p, p, daten, rueckkarte, meldungen, ergebnis_ordner,
            text=p in projekt['texte'])
        if not umgeleitet:
            summen[p] = neu
        schreiben.append(plan)
        rueckkarte[(Path(ergebnis['projekt']['kopie']) / p).as_posix()] = plan[0].as_posix()
    return schreiben, summen


def uebernehmen(a, *, pause=time.sleep, puls_datei=None):
    """Gesamten Konfliktcheck vor erstem Schreiben; bereits Gleiches ist erledigt."""
    ticket = Path(a['ticket_ordner'])
    fortsetzen = a['zustand'] == 'übernimmt'
    if not fortsetzen:
        stand = _lage_mit_wiederholung(a, puls_datei, pause)
        if stand['zuweisung'] != a['zuweisung'] or stand['zustand'] not in ('fertig', 'eigener_fehler'):
            raise VerteilerFehler('Zuweisung nicht mehr gueltig')
    while True:
        try:
            # Ab Beginn des Schreibens steht die Zuweisung lokal fest. Ein
            # vergessener Listenauftrag darf keinen neuen Modelllauf ausloesen.
            if fortsetzen and not w.textgit(ticket, 'ls-remote', a['server'], a['ergebnis_ref']):
                raise VerteilerFehler('ergebnis_ref_fehlt: Auftrag: ' + a['auftrag'] +
                                     '; Ergebnis-Ref: ' + a['ergebnis_ref'])
            with _ablage_sperre(ticket, puls_datei):
                ref = w.holen(ticket, a['server'], a['ergebnis_ref'])
            break
        except (OSError, w.TransportFehler):
            _hol_puls(a, puls_datei, 'fetch')
            pause(a['puls_abstand_s'])
    ergebnis = json.loads(w.lesen(ticket, ref, w.META + '/ergebnis.json'))
    if ergebnis['zuweisung'] != a['zuweisung']:
        raise VerteilerFehler('Ergebnis gehoert zu anderer Zuweisung')
    schreiben = []
    meldungen = []
    # Papier-Felder sind optional fuer vor dieser Erweiterung angelegte Akten.
    papier_ordner = a.get('papier_ordner', [])
    papier_aktuell = a.get('papier_aktuell', papier_ordner)
    papier_relkarte = dict(zip(papier_ordner, papier_aktuell))
    papier_rueckkarte = {(ticket / p).as_posix(): (ticket / z).as_posix()
                        for p, z in papier_relkarte.items()}
    rueckkarte = {neu: w.ersetzen(alt, papier_rueckkarte)
                 for alt, neu in ergebnis['karte'].items()}
    rueckkarte.update(papier_rueckkarte)
    rueckkarte.update({(Path(ergebnis['kopie']) / p).as_posix(): (ticket / z).as_posix()
                      for p, z in papier_relkarte.items()})
    papier_fpkarte = _papier_karte(ticket, papier_aktuell)
    papier_fpkarte.update({w.ersetzen((ticket / p).as_posix(), papier_rueckkarte):
                            '@eingabetext/' + str(n) for n, p in enumerate(a['texte'])})
    papier_fp_rel = {p: '_runtime/@papier/' + str(n) for n, p in enumerate(papier_ordner)}
    ergebnis_summen = {}
    if 'projekt' in a:
        a['projekt_ergebnis_summen'] = {}
        if 'projekt' in ergebnis:
            schreiben, a['projekt_ergebnis_summen'] = _projekt_uebernahme(
                a, ergebnis, ref, rueckkarte, meldungen)

    def zielpfad(p):
        neu = w.ersetzen(p, papier_relkarte)
        if neu != p:
            return neu
        if p.startswith('_runtime/') and not any(
                p == z or p.startswith(z.rstrip('/') + '/') for z in a['runtime_ziele']):
            return '_runtime/verteiler/' + a['auftrag'] + '/' + p[len('_runtime/'):]
        return p

    ergebnis_ordner = {elter.as_posix() for p, vorhanden in ergebnis['dateien'].items()
                       if vorhanden is not None for elter in Path(zielpfad(p)).parents}
    for p, vorhanden in ergebnis['dateien'].items():
        if 'projekt' in a and p.startswith(w.META + '/projekt_ergebnis/'):
            continue
        if 'lauf' in a and p in a['lauf']['ergebnisse']:
            # Output-only: fehlt sie nach dem Lauf, bleibt der Aufruf-Ort gleich.
            if vorhanden is None:
                continue
            ziel = a['lauf']['ergebnisse'][p]
            voll = Path(ziel['pfad'])
            daten = w.lesen(ticket, ref, p)
            aktuell = w.summe(voll.read_bytes()) if voll.is_file() else None
            neu = w.summe(daten)
            if voll.is_dir() or (aktuell != neu and aktuell != ziel['summe']):
                raise VerteilerFehler('verteiler_konflikt: Ergebnisziel: ' + str(voll))
            schreiben.append((voll, daten, aktuell == neu))
            continue
        ziel = zielpfad(p)
        daten = None if vorhanden is None else w.lesen(ticket, ref, p)
        papier = any(p == q or p.startswith(q + '/') for q in papier_ordner)
        plan, neu, umgeleitet = _datei_uebernahme(
            a, a, p, ziel, daten, rueckkarte, meldungen, ergebnis_ordner,
            text=p in a['texte'] or papier, papier=papier, papier_rueckkarte=papier_rueckkarte)
        voll, daten, erledigt = plan
        if papier:
            ergebnis_summen[w.ersetzen(p, papier_fp_rel)] = (
                None if daten is None else w.summe(_papier_inhalt(daten, papier_fpkarte)))
        elif ziel == p and not umgeleitet:
            ergebnis_summen[p] = neu
        schreiben.append((voll, daten, erledigt))
        rueckkarte[str(Path(ergebnis['kopie']) / p).replace('\\', '/')] = voll.as_posix()
    # Nur im Weg stehende Zielordner untersuchen, niemals den ganzen Bestand.
    loeschen = {voll for voll, daten, _ in schreiben if daten is None}
    ordner_entfernen = set()
    wurzeln = {ticket}
    if 'projekt' in a:
        wurzeln.add(Path(a['projekt']['ticket_ordner']))
    alte_ordner = {elter for p in loeschen for elter in p.parents if elter not in wurzeln}
    for voll, daten, _ in schreiben:
        if daten is None:
            continue
        for elter in voll.parents:
            if elter in wurzeln:
                break
            if elter.is_file() and elter not in loeschen:
                raise VerteilerFehler('verteiler_konflikt: Datei versperrt Ziel: ' + str(elter))
        if voll.is_dir():
            for wurzel, ordner, dateien in os.walk(voll, followlinks=False):
                wurzel = Path(wurzel)
                for name in dateien + ordner:
                    p = wurzel / name
                    if (p.is_symlink() or (p.is_dir() and p not in alte_ordner)
                            or (not p.is_dir() and p not in loeschen)):
                        raise VerteilerFehler('verteiler_konflikt: Fremder Inhalt im Zielordner: ' + str(p))
                ordner_entfernen.add(wurzel)
    # Ein Ergebnis belegt nicht das Ende einer alten Zuweisung daneben.
    stellen = _STUMM if fortsetzen else _stellen_einmal(a['auftrag'])
    a['ergebnis_summen'] = ergebnis_summen
    a['rechner'] = ergebnis['rechner']
    a['kopie'] = ergebnis['kopie']
    a['grund'] = ergebnis['grund']
    eins = _zustand_setzen(a, 'übernimmt', stellen)
    if a['zustand'] != 'übernimmt':
        raise VerteilerFehler('verteiler_ende_nicht_gemerkt: Auftrag: ' + a['auftrag'] +
                             _gemerkt_zeile(eins))
    if eins is not None:
        meldungen.append(abbruch_zeilen([eins])[0])
    for voll, daten, erledigt in schreiben:
        if daten is None and not erledigt:
            voll.unlink()
    for ordner in sorted(ordner_entfernen, key=lambda p: len(p.parts), reverse=True):
        ordner.rmdir()  # Ausschliesslich leer; kein rekursives Loeschen.
    for voll, daten, erledigt in schreiben:
        if daten is not None and not erledigt:
            w.atomar(voll, daten)
    _zustand_setzen(a, 'abgeholt')
    stderr = w.ersetzen(ergebnis['stderr'], rueckkarte)
    # Optionales Transportfeld: Fundorte nie in das oertliche Ticket uebersetzen.
    fundort = '; Rechner: ' + ergebnis['rechner'] + '; erhaltene Kopie: ' + ergebnis['kopie']
    if 'projekt' in ergebnis:
        fundort += '; erhaltene Projekt-Kopie: ' + ergebnis['projekt']['kopie']
    if ergebnis.get('nebenprodukte'):
        stderr += ('\n[verteiler] Erhaltene Nebenprodukte: ' + ', '.join(
            p + ' (' + grund + ')' for p, grund in ergebnis['nebenprodukte'].items()) + fundort)
    if meldungen:
        stderr += '\n' + '\n'.join(meldungen)
    if ergebnis['grund']:
        # Der Fundort ist ein echter Worker-Pfad, kein zurueckzuuebersetzender
        # Zielpfad des Tickets. Erst NACH der Pfaduebersetzung anhaengen.
        stderr += fundort
    if 'lauf' in a and not ergebnis['grund']:
        def rueck_bytes(feld):
            # surrogateescape erhaelt auch ungueltiges UTF-8 bytegenau; nur
            # Pfade werden wie bei Adapter-Ausgaben in einem Durchgang ersetzt.
            text = base64.b64decode(ergebnis[feld]).decode('utf-8', 'surrogateescape')
            return w.ersetzen(text, rueckkarte).encode('utf-8', 'surrogateescape')

        roh_stderr = rueck_bytes('stderr_bytes')
        if ergebnis.get('nebenprodukte'):
            roh_stderr += ('\n[verteiler] Erhaltene Nebenprodukte: ' + ', '.join(
                p + ' (' + grund + ')' for p, grund in ergebnis['nebenprodukte'].items()) + fundort).encode()
        if meldungen:
            roh_stderr += ('\n' + '\n'.join(meldungen)).encode('utf-8')
        return ModellErgebnis((ergebnis['exit_code'], rueck_bytes('stdout_bytes'), roh_stderr))
    rueckgabe = (ergebnis['exit_code'], w.ersetzen(ergebnis['stdout'], rueckkarte), stderr)
    if not ergebnis['grund']:
        return ModellErgebnis(rueckgabe)
    return rueckgabe


def _oertliche_commits_pruefen(a, puls_datei=None, *, nur_klon_refs=False):
    """Nur noch nicht auf dem Server erreichbare Geschichte vor Push pruefen."""
    ticket = Path(a['ticket_ordner'])
    scan, geheim = w.schutz(ROOT)
    origin = _adresse_bereinigen(w.textgit(ticket, 'remote', 'get-url', 'origin'))
    server_refs = [zeile.split() for zeile in
                   w.textgit(ticket, 'ls-remote', a['server']).splitlines()]
    origin_refs = (server_refs if origin == a['server'] else
                   [zeile.split() for zeile in w.textgit(ticket, 'ls-remote', origin).splitlines()])
    if nur_klon_refs:
        server_refs = [r for r in server_refs if r[1].startswith(('refs/heads/', 'refs/tags/'))]
        origin_refs = [r for r in origin_refs if r[1].startswith(('refs/heads/', 'refs/tags/'))]
    tips = {sha for sha, _ in server_refs + origin_refs}
    # Waehrend ein anderer Vertreter auspackt, ist eine Spitze schon da, ihre
    # Vorgaenger noch nicht: Nachsehen, Holen und Zaehlen nur nacheinander.
    with _ablage_sperre(ticket, puls_datei):
        # Server-Tips koennen oertlich fehlen oder Tags statt Commits sein.
        # Batch-Aufloesung und stdin vermeiden O(Refs) Prozesse / Windows-argv-Limit.
        def objekte(kennungen, *, aufloesen=False):
            if not kennungen:
                return []
            endung = '^{}' if aufloesen else ''
            return w.textgit(ticket, 'cat-file', '--batch-check',
                             eingabe=('\n'.join(sha + endung for sha in sorted(kennungen)) + '\n').encode()).splitlines()

        arten = {z.split()[0]: z.split()[1] for z in objekte(tips) if len(z.split()) == 3}
        # Vorhandene Tag-Objekte sind kein fehlender Commit. Nur wirklich
        # fehlende origin-Objekte zusammen holen, niemals fremde Transport-
        # Geschichte. Ist origin zugleich Transport, gilt wie bisher dessen
        # HEAD als veroeffentlichte Basis, nicht jeder fremde Transport-Ref.
        fehlend = {sha for sha, name in origin_refs
                   if (nur_klon_refs or origin != a['server'] or name == 'HEAD') and sha not in arten and
                   (name == 'HEAD' or name.startswith(('refs/heads/', 'refs/tags/')))}
        if fehlend:
            w.git(ticket, 'fetch', '-q', '--no-tags', '--no-write-fetch-head',
                  '--refmap=', '--stdin', origin,
                  eingabe=('\n'.join(sorted(fehlend)) + '\n').encode())
            arten = {z.split()[0]: z.split()[1] for z in objekte(tips) if len(z.split()) == 3}
        # ^{} schaelt auch verschachtelte annotierte Tags. Baeume/Blobs sind
        # keine Ausschluss-Revisionen; fehlende Transportobjekte bleiben fehlend.
        bekannt = {sha for sha, art in arten.items() if art == 'commit'}
        tags = {sha for sha, art in arten.items() if art == 'tag'}
        bekannt.update(z.split()[0] for z in objekte(tags, aufloesen=True)
                       if len(z.split()) == 3 and z.split()[1] == 'commit')
        startpunkte = [a['head']]
        if a['origin_main'] is not None:
            startpunkte.append(a['origin_main'])
        revisionen = startpunkte + ['^' + sha for sha in sorted(bekannt)]
        commits = w.textgit(ticket, 'rev-list', '--stdin',
                            eingabe=('\n'.join(revisionen) + '\n').encode()).splitlines()
    for sha in commits:
        # Raw-Commit enthaelt Nachricht und beide Verfasser-Zeilen. Kein
        # Treffer-Inhalt und keine Identitaet darf in die Diagnose gelangen.
        roh = w.git(ticket, 'cat-file', 'commit', sha)
        if w.pruefen({'commit': roh}, scan, geheim):
            raise VerteilerFehler('Geheimnis-Treffer; Commit: ' + sha, 3)
        namen = {p.decode('utf-8') for p in w.git(
            ticket, 'diff-tree', '-m', '--root', '--no-commit-id', '--no-renames',
            '--name-only', '-r', '-z', sha).split(b'\0') if p}
        for zeile in w.git(ticket, 'ls-tree', '-r', '-z', sha).split(b'\0'):
            if not zeile:
                continue
            kopf, name = zeile.split(b'\t', 1)
            p = name.decode('utf-8')
            if p == w.META or p.startswith(w.META + '/'):
                raise VerteilerFehler('Reservierter Transportpfad im Commit: ' + sha)
            if p not in namen or kopf.split()[1] != b'blob':
                continue
            if geheim(p):
                raise VerteilerFehler('Geheimnis-Datei: ' + p + '; Commit: ' + sha, 3)
            roh = w.git(ticket, 'cat-file', 'blob', kopf.split()[2].decode())
            if w.pruefen({p: roh}, scan, geheim):
                raise VerteilerFehler('Geheimnis-Treffer: ' + p + '; Commit: ' + sha, 3)
    return sorted(bekannt)


def _eigenen_abbrechen(a):
    """Der Vertreter endet mit eigenem Fehler: seinen offenen Auftrag beenden.

    Liefert den Zusatz zum Fehlertext ('' = nichts zu tun), damit der
    urspruengliche Grund erhalten bleibt. Nur Strg-C/SystemExit wird nach der
    Meldung geworfen: der Vertreter liefert sonst ein Ergebnis und nichts reist.
    """
    try:
        pfad = _akte_pfad(a)
        try:
            stand = _akte_lesen(pfad)
        except (OSError, ValueError):
            stand = a
        # Nie eingereicht oder schon zu Ende gefuehrt: nichts abbrechen.
        if not stand.get('listen_eingereicht') or stand.get('zustand') != 'offen':
            return ''
        eins = _abbrechen_einen(a['auftrag'], pfad, a['puls_abstand_s'], stand.get('rechner'),
                                (pfad.with_suffix(MERK), a.get('ticket_nr')), time.sleep,
                                melden=_fortschritt_stderr)
        zeilen = [] if eins is None else abbruch_zeilen([eins])
    except BaseException as exc:
        zeilen = abbruch_zeilen([_abbruch_ergebnis(a['auftrag'], a.get('rechner'), False,
                                                   'Abbruch-Fehler: ' + type(exc).__name__)])
        if _ist_abbruch(exc):
            _melden(_fortschritt_stderr, zeilen[0])
            raise
    return ''.join('; ' + z for z in zeilen)


def vertreten(argv, *, ticket_ordner, puls_datei):
    schritt = 'Transportziel'
    a = None

    def fehler(exit_code, grund):
        # Ab 'Uebernehmen' ist das Ergebnis fertig; beim Warten auf den alten
        # Lauf und nach einer Abbruch-Marke ist schon abgebrochen.
        if (a is not None and schritt not in ('Uebernehmen', 'Alten Lauf abwarten')
                and not grund.startswith('verteiler_abgebrochen')):
            grund += _eigenen_abbrechen(a)
        return exit_code, '', grund

    try:
        # Ganz am Anfang: nur spaeter geaenderte Marken gelten diesem Aufruf.
        marken = _marken_lesen(Path(ticket_ordner).resolve())
        _transport_server(einstellungen())
        schritt = 'Auftragsliste'
        # Erreichbarkeit vor Packen/Schieben pruefen, nie oertlich zurueckfallen.
        # Bei einer Listenstoerung bleibt eine halb fertige Uebernahme moeglich.
        liste = _liste()
        listen_fehler = None
        if not os.environ.get('KS_VERTEILER_LISTE'):
            try:
                if not liste.erreichbar():
                    listen_fehler = 'Nomad hat keinen erreichbaren Fuehrer'
            except (OSError, liste.NomadFehler):
                listen_fehler = 'Nomad-Zugang nicht erreichbar; Einrichtung pruefen'
        if listen_fehler is not None:
            ordner = Path(ticket_ordner).resolve() / '_runtime/verteiler'
            if any(json.loads(w.lesen_mit_wiederholung(p))['zustand'] == 'übernimmt'
                   for p in sorted(ordner.glob('*.json'))):
                schritt = 'Wiederfinden'
                a = packen(argv, ticket_ordner=ticket_ordner, nur_fortsetzen=True)
                if a is not None:
                    _vertreter_anmelden(a)
                    schritt = 'Uebernehmen'
                    return uebernehmen(a, puls_datei=puls_datei)
            raise VerteilerFehler('auftragsliste_nicht_erreichbar: ' + listen_fehler)
        while True:
            schritt = 'Packen'
            a = packen(argv, ticket_ordner=ticket_ordner, puls_datei=puls_datei)
            _vertreter_anmelden(a)
            if a['zustand'] == 'übernimmt':
                schritt = 'Uebernehmen'
                return uebernehmen(a, puls_datei=puls_datei)
            _marke_pruefen(a, marken)
            schritt = 'Auftragslage'
            stand = _lage_mit_wiederholung(a, puls_datei)
            # Vor diesem Aufruf abgebrochen (etwa aus einem anderen Ordner, nur
            # in der Liste): neu, nicht wieder aufnehmen.
            if not (a.get('listen_eingereicht') and
                    stand['zustand'] in ('unbekannt', 'abgebrochen')):
                break
            if stand['zustand'] == 'unbekannt':
                _verschwunden(a)
            else:
                schritt = 'Alten Lauf abwarten'
                _alten_lauf_abwarten(a, puls_datei)
        if stand['zustand'] == 'unbekannt':
            schritt = 'Oertliche Commits pruefen'
            _oertliche_commits_pruefen(a, puls_datei)
            schritt = 'Eingabe schieben'
            refs = [a['eingabe'] + ':' + a['eingabe_ref']]
            if a['origin_main'] is not None:
                refs.append(a['origin_main'] + ':' + a['main_ref'])
            w.git(ticket_ordner, 'push', '-q', a['server'], *refs)
            config = einstellungen()
            arbeitsordner = (Path(ticket_ordner).resolve() / '_runtime/verteiler'
                             if config['arbeitsordner'] is None else Path(config['arbeitsordner']))
            angaben = dict(a, worker_klon=config['worker_klon'],
                           arbeitsordner=str(arbeitsordner),
                           status_datei=str(arbeitsordner / 'status' / (a['auftrag'] + '.json')))
            schritt = 'Einreichen'
            while True:
                _marke_pruefen(a, marken)
                # Vor der Provider-Grenze persistieren: auch bei verloren gegangener
                # Antwort darf der naechste Aufruf einen verschwundenen Job erkennen.
                # Erst nach der Marke: ein nie eingereichter Auftrag gilt nicht als einer.
                a['listen_eingereicht'] = True
                _akte_speichern(a)
                try:
                    einreichen(a['auftrag'], angaben)
                    a['einreichen_beantwortet'] = True
                    _akte_schreiben(a)
                    break
                except VerteilerFehler as exc:
                    # Eindeutig abgelehnt statt unklarer Netz-Ausgang: nicht
                    # als offenen Auftrag beim naechsten Aufruf wiederfinden.
                    eins = _zustand_setzen(a, 'einreichen_abgelehnt', _ABGELEHNT)
                    raise VerteilerFehler(str(exc) + _gemerkt_zeile(eins), exc.exit_code) from None
                except OSError as exc:
                    if isinstance(exc, HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                        eins = _zustand_setzen(a, 'einreichen_abgelehnt', _ABGELEHNT)
                        raise VerteilerFehler('auftragsliste_http_fehler: Status ' + str(exc.code) +
                                             _gemerkt_zeile(eins)) from None
                    text = '[verteiler] Einreich-Antwort verloren; dieselbe Kennung wird wiedergefunden'
                    a.setdefault('listen_aussetzer', []).append(text)
                    a['einreichen_ohne_antwort'] = True
                    _akte_schreiben(a)
                    _hol_puls(a, puls_datei, 'Einreichen')
                    time.sleep(a['puls_abstand_s'])
                    if _lage_mit_wiederholung(a, puls_datei)['zustand'] != 'unbekannt':
                        a['einreichen_beantwortet'] = True  # Die Liste fuehrt ihn: angekommen.
                        _akte_schreiben(a)
                        break
                    # Unklarer Ausgang: nur dieselbe CAS-Kennung erneut einreichen.
            _marke_pruefen(a, marken)
        schritt = 'Warten'
        a = warten(a['auftrag'], ticket_ordner=ticket_ordner, puls_datei=puls_datei)
        if isinstance(argv, LaufBefehl):
            # warten liest die geteilte Akte neu; ihre Ziele koennen von einem
            # wortgleichen anderen Aufruf stammen. Nur unsere Ziele beschreiben.
            a['lauf'] = argv.lauf
        schritt = 'Uebernehmen'
        return uebernehmen(a, puls_datei=puls_datei)
    except VerteilerFehler as exc:
        return fehler(exc.exit_code, str(exc))
    except w.TransportFehler as exc:
        return fehler(1, 'verteiler_eigener_fehler: ' + schritt + ': ' + str(exc))
    except Exception as exc:
        # Prozess-/Provider-Grenze: fremder Ausnahmetext darf Inhalt tragen.
        return fehler(1, 'verteiler_eigener_fehler: ' + schritt + ': ' + type(exc).__name__)


if __name__ == '__main__':
    code = main()
    w.prozess_ende(code)
