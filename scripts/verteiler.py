#!/usr/bin/env python3
"""E1: Stand packen, Auftragsliste bedienen und konfliktfrei uebernehmen.

Betroffene Stellen/Abhaengigkeiten: verteiler_worker (Transport), secret_scan,
Namens-Riegel und adapter_puls (benutzt); startkoordination (Worker-Einlass).
cli_adapter.cmd_run verzweigt hierher; build und gegencheck geben am Einlass frei.
Externe Liste: Python-Datei mit einreichen(auftrag, angaben), lage(auftrag),
abbrechen(auftrag). Keine Liste bedeutet lauten Fehler, niemals lokalen Lauf.
"""
from __future__ import annotations

import base64
from functools import lru_cache
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import verteiler_worker as w

ROOT = Path(__file__).resolve().parents[1]
DATEI_ARGUMENTE = ('--prompt-file', '--papier-datei', '--stand-ordner')
WURZEL_ARGUMENTE = ('--workspace-root', '--control-root')
WEGLASSEN = ('--main-root', '--puls-datei')


class VerteilerFehler(RuntimeError):
    def __init__(self, grund, exit_code=1):
        super().__init__(grund)
        self.exit_code = exit_code


class ModellErgebnis(tuple):
    """Drei Rueckgabewerte wie bisher; Herkunft ist ein fertiger Adapter-Lauf."""


def ist_transportstoerung(*gruende):
    """Verteiler-/Listenfehler sind weder Modell- noch Pruefer-Ausfaelle."""
    return any(str(g).startswith(('verteiler_', 'auftragsliste_')) for g in gruende)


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


def projekt_ticket(argv, ticket_ordner):
    """Teil 2 kann Projekt-Tickets mit Meldezeile oertlich fahren.

    Ein externer --workspace-root ist hier bewusst Projekt-Auskunft; der blinde
    Treue-Ordner wird bei packen ueber blind_ordner ausdruecklich zugelassen.
    """
    werte = _argumente(argv)
    if '--workspace-root' not in werte:
        return False
    p = _pfadwert(werte['--workspace-root'])
    return not p.is_relative_to(Path(ticket_ordner).resolve()) and _blind_workspace(argv, ticket_ordner) is None


def _blind_workspace(argv, ticket_ordner):
    werte = _argumente(argv)
    if werte.get('--pruef-art') != 'treue' or '--workspace-root' not in werte:
        return None
    p = _pfadwert(werte['--workspace-root'])
    if p.is_relative_to(Path(ticket_ordner).resolve()):
        return None
    # Derselbe Vertrag wie _blind_basis_anlegen: ausserhalb jedes Git-Baums.
    if any((elter / '.git').exists() for elter in (p, *p.parents)):
        raise VerteilerFehler('Blinder Treue-Ordner liegt in einem Git-Baum')
    return p


def _argumente(argv):
    werte = {}
    i = 0
    bekannte = DATEI_ARGUMENTE + WURZEL_ARGUMENTE + WEGLASSEN + ('--pruefung-id', '--pruef-art')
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


def _akte_schreiben(a):
    w.json_schreiben(Path(a['ticket_ordner']) / '_runtime/verteiler' / (a['auftrag'] + '.json'), a)


def _pfadwert(wert):
    p = Path(wert)
    # Wie der oertliche Prozess: relative Argumente beziehen sich auf sein CWD.
    return p.resolve()


def _beigabe(pfad, blind, geheim):
    if geheim(str(pfad)):
        raise VerteilerFehler('Geheimnis-Dateiname: ' + pfad.name, 3)
    if not pfad.exists():
        raise VerteilerFehler('Genannter Pfad fehlt: ' + str(pfad))
    datei = pfad.name if pfad.is_file() else ''
    basis = pfad.parent if datei else pfad
    pfade = [pfad] if datei else sorted(p for p in w.nutzdateien(pfad) if p.is_file())
    daten = {}
    for p in pfade:
        if geheim(str(p)):
            raise VerteilerFehler('Geheimnis-Dateiname: ' + p.name, 3)
        if p.is_symlink():
            raise VerteilerFehler('Beigabe ist Symlink: ' + str(p))
        daten[p.relative_to(basis).as_posix()] = base64.b64encode(p.read_bytes()).decode()
    return {'quelle': pfad.as_posix(), 'datei': datei, 'blind': blind, 'dateien': daten}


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


def packen(argv, *, ticket_ordner, server=None, blind_ordner=None, nur_fortsetzen=False):
    """Nur lokal packen; schiebt NICHT. Rueckgabe ist die persistierte Akte.

    server ersetzt fuer Tests das Pflichtziel transport_server; nie origin.
    blind_ordner ist der ausdruecklich erlaubte externe Treue-Ordner.
    nur_fortsetzen sucht ausschliesslich eine passende Akte im Zustand
    uebernimmt; ohne Treffer None, niemals neuer Schnappschuss oder neue Akte.
    """
    ticket = Path(ticket_ordner).resolve()
    arbeits_rel = Path.cwd().resolve().relative_to(ticket).as_posix()
    config = einstellungen()
    server = _transport_server(config, server)
    scan, geheim = w.schutz(ROOT)
    werte = _argumente(argv)  # Werte pruefen, bevor Dateien gelesen werden.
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
    blind = _blind_workspace(argv, ticket) if blind_ordner is None else Path(blind_ordner).resolve()
    i = 0
    while i < len(argv):
        arg, gleich, wert = argv[i].partition('=')
        if arg in WEGLASSEN:
            i += 1 if gleich else 2
            continue
        if arg in DATEI_ARGUMENTE + WURZEL_ARGUMENTE:
            if not gleich:
                i += 1
                wert = argv[i]
            pfad = _pfadwert(wert)
            if arg in WURZEL_ARGUMENTE and not pfad.is_relative_to(ticket) and pfad != blind:
                raise VerteilerFehler('Projekt-Ordner gehoert zu E4: ' + str(pfad))
            if pfad.is_relative_to(ticket):
                rel = pfad.relative_to(ticket).as_posix()
                genannte_ziele.add(rel)
                if arg in DATEI_ARGUMENTE or (rel.startswith('_runtime/') and pfad.exists()):
                    bei = _beigabe(pfad, False, geheim)
                    for p, b64 in bei['dateien'].items():
                        ziel = (pfad.parent if bei['datei'] else pfad) / p
                        relativ = ziel.relative_to(ticket).as_posix()
                        daten[relativ] = base64.b64decode(b64)
                        pruef_extra.add(relativ)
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
        if arg == '--pruefung-id':
            befehl += [arg, wert if gleich else argv[i + 1]]
            i += 1 if gleich else 2
            continue
        if i == 0 and Path(argv[i]).name.lower() in ('python', 'python3', 'python.exe', Path(sys.executable).name.lower()):
            befehl.append('@python')
            norm.append('@python')
        else:
            pfad = _pfadwert(argv[i])
            befehl.append(argv[i])
            norm.append(argv[i])
            if pfad.is_relative_to(ticket):
                rel = pfad.relative_to(ticket).as_posix()
                if rel.startswith('_runtime/'):
                    runtime_ziele.add(rel)
        i += 1
    # Auftragstext: genannte existierende Pfade unter Ticket mitnehmen.
    # Andere absolute Pfade sind nur Hinweise (z.B. Verbot des Hauptordners).
    hinweise = []
    auftragstexte = [daten[p].decode('utf-8') for p in texte]
    auftragstexte += [base64.b64decode(b['dateien'][b['datei']]).decode('utf-8')
                      for b in beigaben if b['text'] and b['datei']]
    kandidaten = {}
    for text in auftragstexte:
        # Quoted paths may contain spaces; unquoted paths end at whitespace.
        # JSON-escaped prompt strings use the same delimiters after decoding.
        text = text.replace('\\"', '"').replace('\\\\', '/').replace('\\', '/')
        anfang = '(?:' + re.escape(ticket.as_posix()) + r'/|(?:\./)?_runtime/)'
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
                if not voll.is_relative_to(ticket):
                    continue
                ist_ordner = voll.is_dir()
                if nur_hinweis and not ist_ordner:
                    continue
            except (OSError, ValueError):
                # Freitext, etwa Base64 oder ein ungueltiger Dateiname, ist kein Pfad.
                continue
            rel = voll.relative_to(ticket).as_posix()
            teile = [p.casefold() for p in Path(rel).parts]
            if '.git' in teile or teile[:2] == ['_runtime', 'verteiler']:
                continue
            if rel in kandidaten:
                nur_hinweis = nur_hinweis and kandidaten[rel][2]
            kandidaten[rel] = (voll, ist_ordner, nur_hinweis)
    for rel, (voll, ist_ordner, nur_hinweis) in kandidaten.items():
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
        if not nur_hinweis and (voll.is_file() or (ist_ordner and rel.startswith('_runtime/'))):
            bei = _beigabe(voll, False, geheim)
            for name, b64 in bei['dateien'].items():
                ziel = (voll.parent if bei['datei'] else voll) / name
                relativ = ziel.relative_to(ticket).as_posix()
                daten[relativ] = base64.b64decode(b64)
                pruef_extra.add(relativ)
    # Bestehende Pfadargumente ausserhalb der erlaubten Liste nicht still verlieren.
    for arg in befehl[1:]:
        if arg.startswith('-') or arg == ticket.as_posix():
            continue
        voll = _pfadwert(arg)
        if voll.exists() and voll.is_file() and voll.is_relative_to(ticket):
            rel = voll.relative_to(ticket).as_posix()
            if rel not in daten:
                bei = _beigabe(voll, False, geheim)
                daten[rel] = base64.b64decode(bei['dateien'][bei['datei']])
            pruef_extra.add(rel)
        elif voll.exists() and voll.is_file() and not any(voll.as_posix().startswith(b['quelle']) for b in beigaben):
            raise VerteilerFehler('Genannter Pfad ausserhalb des Pakets: ' + str(voll))
    # Nur offene Aenderungen/Beigaben scannen, nicht den unveraenderten Bestand
    # (dieser enthaelt die eigenen Muster des Scanners).
    geaendert.update(texte)
    geaendert.update(pruef_extra)
    pruefdaten = {p: d for p, d in daten.items() if p in geaendert or p.startswith('_runtime/')}
    for nr, b in enumerate(beigaben):
        pruefdaten.update({f'beigabe/{nr}/{p}': base64.b64decode(d) for p, d in b['dateien'].items()})
    pruefdaten['befehl'] = json.dumps(befehl).encode()
    funde = w.pruefen(pruefdaten, scan, geheim)
    if funde:
        raise VerteilerFehler('Geheimnis-Treffer: ' + ', '.join(funde), 3)
    summen = {p: w.summe(d) for p, d in daten.items()}
    # Fehlen = None, nicht der LF-Inhalt des Git-Index.
    for p in geaendert:
        if p not in summen:
            summen[p] = None
    fingerprint_daten = {p: s for p, s in summen.items()
                         if not any(p.startswith(x) for x in config['protokoll_ausgaben'])}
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
    identitaet = w.summe(json.dumps(identitaet, sort_keys=True).encode())
    text_summen = [text_summe(daten[p]) for p in texte]
    fp = w.summe(json.dumps({'identitaet': identitaet, 'dateien': fingerprint_daten,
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
            if ((alt['fingerabdruck'] == fp or halb) and
                    alt['zustand'] in (('übernimmt',) if nur_fortsetzen else ('offen', 'übernimmt'))):
                print('[verteiler] offenen Auftrag wiedergefunden: ' + alt['auftrag'], file=sys.stderr)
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
    # Blindes Workspace zuerst auspacken; darunterliegende Papiere benutzen es.
    beigaben.sort(key=lambda b: not b['blind'])
    paket = {'ticket_ordner': ticket.as_posix(), 'head': head, 'argv': befehl,
             'origin': origin, 'origin_main': origin_main,
             'arbeits_rel': arbeits_rel, 'genannte_ziele': sorted(genannte_ziele | runtime_ziele),
             'blind_ordner': None if blind is None else blind.as_posix(),
             'beigaben': beigaben, 'texte': texte}
    daten[w.META + '/auftrag.json'] = json.dumps(paket, ensure_ascii=True).encode()
    commit_daten = dict(daten)
    commit_daten.update({p: None for p, s in summen.items() if s is None})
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
         'puls_abstand_s': config['puls_abstand_s']}
    _akte_schreiben(a)
    return a


def warten(auftrag, *, ticket_ordner, puls_datei, pause=time.sleep):
    """Warten ohne Stoppuhr; fertig ohne Ref ist ein eigener Fehlerweg."""
    from adapter_puls import schreibe_puls
    a = json.loads(w.lesen_mit_wiederholung(Path(ticket_ordner) / '_runtime/verteiler' / (auftrag + '.json')))
    while True:
        stand = _lage_mit_wiederholung(a, puls_datei, pause)
        a['ablehnungen'] = stand['ablehnungen']
        a['rechner'] = stand['rechner']
        if 'grund' in stand:
            a['listen_grund'] = stand['grund']
        a['zuweisung'] = stand['zuweisung']
        _akte_schreiben(a)
        if stand['zustand'] in ('fertig', 'eigener_fehler'):
            if not stand['zuweisung']:
                a['zustand'] = 'beendet_ohne_ergebnis'
                _akte_schreiben(a)
                raise VerteilerFehler('beendet_ohne_ergebnis: ' + str(stand['rechner']) + ' / keine Zuweisung')
            ref = 'refs/ks-auftrag/' + auftrag + '/' + stand['zuweisung']
            try:
                vorhanden = w.textgit(ticket_ordner, 'ls-remote', a['server'], ref)
            except (OSError, w.TransportFehler):
                _hol_puls(a, puls_datei, 'ls-remote')
                pause(a['puls_abstand_s'])
                continue
            if not vorhanden:
                a['zustand'] = 'beendet_ohne_ergebnis'
                _akte_schreiben(a)
                raise VerteilerFehler('beendet_ohne_ergebnis: ' + str(stand['rechner']) + ' / ' + stand['zuweisung'])
            a['ergebnis_ref'] = ref
            _akte_schreiben(a)
            return a
        if stand['zustand'] == 'unbekannt':
            _verschwunden(a)
            raise VerteilerFehler('auftrag_verschwunden: ' + auftrag +
                                 '; neuer Aufruf reicht den aktuellen Stand neu ein')
        if stand['zustand'] == 'abgebrochen':
            a['zustand'] = 'abgebrochen'
            _akte_schreiben(a)
            raise VerteilerFehler('Auftrag abgebrochen: ' + auftrag)
        if puls_datei is not None:  # Direkter run-Aufruf hat keinen Puls-Leser.
            schreibe_puls(puls_datei, {'pid': os.getpid(), 'fremd_pid': os.getpid(),
                                     'zustand': stand['zustand'],
                                     'text': json.dumps(stand, ensure_ascii=True),
                                     'last_activity_at': time.time()})
        pause(a['puls_abstand_s'])


def _lage_mit_wiederholung(a, puls_datei, pause=time.sleep):
    from adapter_puls import schreibe_puls
    while True:
        try:
            return lage(a['auftrag'])
        except OSError as exc:
            if isinstance(exc, HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                raise VerteilerFehler('auftragsliste_http_fehler: Status ' + str(exc.code)) from None
            text = '[verteiler] Lage-Verbindung unterbrochen; Abfrage wird wiederholt'
            a.setdefault('listen_aussetzer', []).append(text)
            _akte_schreiben(a)
            print(text, file=sys.stderr, flush=True)
            if puls_datei is not None:
                schreibe_puls(puls_datei, {'pid': os.getpid(), 'fremd_pid': os.getpid(),
                                         'zustand': 'wartet', 'text': text,
                                         'last_activity_at': time.time()})
            pause(a['puls_abstand_s'])


def _verschwunden(a):
    a['zustand'] = 'verschwunden'
    _akte_schreiben(a)
    print('[verteiler] Auftrag verschwunden: ' + a['auftrag'] +
          '; aktueller Stand wird beim naechsten Aufruf neu eingereicht', file=sys.stderr)


def _hol_puls(a, puls_datei, schritt):
    from adapter_puls import schreibe_puls
    text = '[verteiler] ' + schritt + ' fehlgeschlagen; Holen wird wiederholt'
    print(text, file=sys.stderr, flush=True)
    if puls_datei is not None:
        schreibe_puls(puls_datei, {'pid': os.getpid(), 'fremd_pid': os.getpid(),
                                 'zustand': 'holt', 'text': text, 'last_activity_at': time.time()})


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
    ignoriert = {p.decode('utf-8') for p in w.git(
        ticket, 'ls-files', '--others', '--ignored', '--exclude-standard', '-z').split(b'\0') if p}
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
        ziel = zielpfad(p)
        voll = w.sicherer_pfad(ticket, ziel)
        if vorhanden is None and voll.is_dir() and ziel not in ergebnis_ordner:
            raise VerteilerFehler('verteiler_konflikt: Ordner am Loeschziel: ' + ziel +
                                 '; Auftrag: ' + a['auftrag'] + '; Ergebnis-Ref: ' + a['ergebnis_ref'])
        daten = None if vorhanden is None else w.lesen(ticket, ref, p)
        papier = any(p == q or p.startswith(q + '/') for q in papier_ordner)
        if daten is not None and (p in a['texte'] or papier):
            # Geaenderte Text-Eingaben enthalten noch Worker-Pfade; vor Hash und
            # Schreiben zurueckuebersetzen. Unveraenderte Eingaben fehlen im Delta.
            daten = _papier_inhalt(daten, rueckkarte)
        aktuell_daten = voll.read_bytes() if voll.is_file() else None
        aktuell = w.summe(aktuell_daten) if aktuell_daten is not None else None
        alt = a['summen'].get(p) if ziel == p or papier else None
        if papier and aktuell_daten is not None:
            # Eingaben duerfen Pfade auf den neuen Papierordner enthalten.
            # Zum Konfliktvergleich wieder in die Originalschreibweise bringen.
            original = _papier_inhalt(aktuell_daten, {z: q for q, z in papier_rueckkarte.items()})
            if w.summe(original) == alt:
                alt = aktuell
        neu = None if daten is None else w.summe(daten)
        if ziel == p and p not in a['summen'] and p in ignoriert and aktuell != neu:
            ziel = '_runtime/verteiler/' + a['auftrag'] + '/' + p
            voll = w.sicherer_pfad(ticket, ziel)
            meldungen.append('[verteiler] Vorhandene ignorierte Datei bleibt: ' +
                             (ticket / p).as_posix() + '; Ergebnis: ' + voll.as_posix())
            aktuell = w.summe(voll.read_bytes()) if voll.is_file() else None
            alt = None
        passend = aktuell == alt
        if ziel == p and p not in a['summen'] and aktuell != neu:
            # Saubere Dateien sind durch HEAD vertreten. hash-object benutzt
            # die echten Checkout-Regeln, insbesondere CRLF/Clean-Filter.
            eintrag = w.git(ticket, '--literal-pathspecs', 'ls-tree', '-z', a['head'], '--', p)
            passend = aktuell is None and (not eintrag or eintrag.split()[1] == b'tree')
            if eintrag and aktuell_daten is not None:
                blob = w.textgit(ticket, 'hash-object', '--path=' + p, '--stdin',
                                 eingabe=aktuell_daten)
                kopf, name = eintrag.rstrip(b'\0').split(b'\t', 1)
                passend = name.decode('utf-8') == p and kopf.split()[2].decode() == blob
        if aktuell != neu and not passend:
            raise VerteilerFehler('verteiler_konflikt: Konflikt, nichts uebernommen: ' + ziel +
                                 '; Auftrag: ' + a['auftrag'] + '; Ergebnis-Ref: ' + a['ergebnis_ref'])
        if papier:
            ergebnis_summen[w.ersetzen(p, papier_fp_rel)] = (
                None if daten is None else w.summe(_papier_inhalt(daten, papier_fpkarte)))
        elif ziel == p:
            ergebnis_summen[p] = neu
        schreiben.append((voll, daten, aktuell == neu))
        rueckkarte[str(Path(ergebnis['kopie']) / p).replace('\\', '/')] = voll.as_posix()
    # Nur im Weg stehende Zielordner untersuchen, niemals den ganzen Bestand.
    loeschen = {voll for voll, daten, _ in schreiben if daten is None}
    ordner_entfernen = set()
    alte_ordner = {elter for p in loeschen for elter in p.parents if elter != ticket}
    for voll, daten, _ in schreiben:
        if daten is None:
            continue
        for elter in voll.parents:
            if elter == ticket:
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
    a['zustand'] = 'übernimmt'
    a['ergebnis_summen'] = ergebnis_summen
    a['rechner'] = ergebnis['rechner']
    a['kopie'] = ergebnis['kopie']
    a['grund'] = ergebnis['grund']
    _akte_schreiben(a)
    for voll, daten, erledigt in schreiben:
        if daten is None and not erledigt:
            voll.unlink()
    for ordner in sorted(ordner_entfernen, key=lambda p: len(p.parts), reverse=True):
        ordner.rmdir()  # Ausschliesslich leer; kein rekursives Loeschen.
    for voll, daten, erledigt in schreiben:
        if daten is not None and not erledigt:
            w.atomar(voll, daten)
    a['zustand'] = 'abgeholt'
    _akte_schreiben(a)
    stderr = w.ersetzen(ergebnis['stderr'], rueckkarte)
    # Optionales Transportfeld: Fundorte nie in das oertliche Ticket uebersetzen.
    if ergebnis.get('nebenprodukte'):
        stderr += ('\n[verteiler] Erhaltene Nebenprodukte: ' + ', '.join(ergebnis['nebenprodukte']) +
                   '; Rechner: ' + ergebnis['rechner'] + '; erhaltene Kopie: ' + ergebnis['kopie'])
    if meldungen:
        stderr += '\n' + '\n'.join(meldungen)
    if ergebnis['grund']:
        # Der Fundort ist ein echter Worker-Pfad, kein zurueckzuuebersetzender
        # Zielpfad des Tickets. Erst NACH der Pfaduebersetzung anhaengen.
        stderr += '; Rechner: ' + ergebnis['rechner'] + '; erhaltene Kopie: ' + ergebnis['kopie']
    rueckgabe = (ergebnis['exit_code'], w.ersetzen(ergebnis['stdout'], rueckkarte), stderr)
    if not ergebnis['grund']:
        return ModellErgebnis(rueckgabe)
    return rueckgabe


def _oertliche_commits_pruefen(a):
    """Nur noch nicht auf dem Server erreichbare Geschichte vor Push pruefen."""
    ticket = Path(a['ticket_ordner'])
    scan, geheim = w.schutz(ROOT)
    origin = _adresse_bereinigen(w.textgit(ticket, 'remote', 'get-url', 'origin'))
    server_refs = [zeile.split() for zeile in
                   w.textgit(ticket, 'ls-remote', a['server']).splitlines()]
    origin_refs = (server_refs if origin == a['server'] else
                   [zeile.split() for zeile in w.textgit(ticket, 'ls-remote', origin).splitlines()])
    tips = {sha for sha, _ in server_refs + origin_refs}
    # Server-Tips koennen oertlich fehlen oder Tags statt Commits sein.
    # Batch-Aufloesung und stdin vermeiden O(Refs) Prozesse / Windows-argv-Limit.
    bekannt = set()
    if tips:
        antwort = w.textgit(ticket, 'cat-file', '--batch-check',
                           eingabe=('\n'.join(sorted(tips)) + '\n').encode())
        for zeile in antwort.splitlines():
            felder = zeile.split()
            if len(felder) == 3 and felder[1] == 'commit':
                bekannt.add(felder[0])
    # Tracking-Refs sind kein Nachweis. Fremde Transport-Historie nie holen;
    # nur origin darf fehlendes HEAD liefern, ohne Ref/FETCH_HEAD zu schreiben.
    for sha, name in origin_refs:
        if name == 'HEAD' and sha not in bekannt:
            w.git(ticket, 'fetch', '-q', '--no-tags', '--no-write-fetch-head',
                  '--refmap=', origin, sha)
            bekannt.add(sha)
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
            if p not in namen or kopf.split()[1] != b'blob':
                continue
            if geheim(p):
                raise VerteilerFehler('Geheimnis-Datei: ' + p + '; Commit: ' + sha, 3)
            roh = w.git(ticket, 'cat-file', 'blob', kopf.split()[2].decode())
            if w.pruefen({p: roh}, scan, geheim):
                raise VerteilerFehler('Geheimnis-Treffer: ' + p + '; Commit: ' + sha, 3)


def vertreten(argv, *, ticket_ordner, puls_datei):
    schritt = 'Transportziel'
    try:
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
                    schritt = 'Uebernehmen'
                    return uebernehmen(a, puls_datei=puls_datei)
            raise VerteilerFehler('auftragsliste_nicht_erreichbar: ' + listen_fehler)
        schritt = 'Packen'
        a = packen(argv, ticket_ordner=ticket_ordner)
        if a['zustand'] == 'übernimmt':
            schritt = 'Uebernehmen'
            return uebernehmen(a, puls_datei=puls_datei)
        schritt = 'Auftragslage'
        stand = _lage_mit_wiederholung(a, puls_datei)
        if stand['zustand'] == 'unbekannt':
            if a.get('listen_eingereicht'):
                _verschwunden(a)
                a = packen(argv, ticket_ordner=ticket_ordner)
            schritt = 'Oertliche Commits pruefen'
            _oertliche_commits_pruefen(a)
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
            # Vor der Provider-Grenze persistieren: auch bei verloren gegangener
            # Antwort darf der naechste Aufruf einen verschwundenen Job erkennen.
            a['listen_eingereicht'] = True
            _akte_schreiben(a)
            while True:
                try:
                    einreichen(a['auftrag'], angaben)
                    break
                except VerteilerFehler:
                    # Eindeutig abgelehnt statt unklarer Netz-Ausgang: nicht
                    # als offenen Auftrag beim naechsten Aufruf wiederfinden.
                    a['zustand'] = 'einreichen_abgelehnt'
                    _akte_schreiben(a)
                    raise
                except OSError as exc:
                    if isinstance(exc, HTTPError) and 400 <= exc.code < 500 and exc.code != 429:
                        raise VerteilerFehler('auftragsliste_http_fehler: Status ' + str(exc.code)) from None
                    text = '[verteiler] Einreich-Antwort verloren; dieselbe Kennung wird wiedergefunden'
                    a.setdefault('listen_aussetzer', []).append(text)
                    _akte_schreiben(a)
                    _hol_puls(a, puls_datei, 'Einreichen')
                    time.sleep(a['puls_abstand_s'])
                    if _lage_mit_wiederholung(a, puls_datei)['zustand'] != 'unbekannt':
                        break
                    # Unklarer Ausgang: nur dieselbe CAS-Kennung erneut einreichen.
        schritt = 'Warten'
        a = warten(a['auftrag'], ticket_ordner=ticket_ordner, puls_datei=puls_datei)
        schritt = 'Uebernehmen'
        return uebernehmen(a, puls_datei=puls_datei)
    except VerteilerFehler as exc:
        return exc.exit_code, '', str(exc)
    except w.TransportFehler as exc:
        return 1, '', 'verteiler_eigener_fehler: ' + schritt + ': ' + str(exc)
    except Exception as exc:
        # Prozess-/Provider-Grenze: fremder Ausnahmetext darf Inhalt tragen.
        return 1, '', 'verteiler_eigener_fehler: ' + schritt + ': ' + type(exc).__name__
