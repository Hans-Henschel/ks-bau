#!/usr/bin/env python3
"""Gleicht Sperren-Verzeichnis und wirkliche Durchsetzer in beide Richtungen ab.

Vertrag: main(argv) und --wurzel (sonst Repo-Wurzel relativ zu __file__). Nur
Standardbibliothek, auch als Kopie im Runner-Temp lauffähig. Dateien zählen nur
mit exakter Schreibweise aus git ls-files. Exit 0: sauber, 1: Abweichung,
2: fehlende, kaputte oder unerwartet geformte Eingabe, auch interne Fehler.

Grenzen: Prüft nicht, ob ein Wächter wirklich anhält oder die Lücken-Texte
stimmen. ks-gate-Schritte und Ruleset werden nicht einzeln abgeglichen.
[Server] wird nur auf Form geprüft; Satz-Kennungen bleiben ungeprüft.
Fängt Auseinanderlaufen von Liste und Einstellungen, nicht Bedingungen ohne
Job in .mergify.yml (etwa Label ks-notweg), if/continue-on-error fremder
Workflow-Jobs, Änderungen im Inneren eines Durchsetzers oder Benutzer- und
lokale settings-Dateien. Rechte je Agent in opencode.json
(agent.<name>.permission) und Anzeigenamen (name:) von Workflow-Jobs werden
nicht gelesen. Workflow-Jobs werden nur als Job-Schlüssel geprüft. Streng
werden nur die in job_bedingungen genannten Workflows gelesen; alle anderen
Workflows werden lediglich nach gleichnamigen Jobs durchsucht.
`status`: Commit-Status, den ein Skript setzt; geprueft werden Datei und
Funktion, nicht das Setzen.
Sperren-Go gilt nur fuer Sperren und zugeordnete Haken, OpenCode-Verbote und
Jobs (Basis oder Kopf, bei Ersatz alte und neue Zeile). Reines Inventar ist
frei; unbekannte Listen und nicht zuordenbare Haken bleiben go-pflichtig.
Kein YAML-Vollparser: liest die eingerückten queue_rules und check-Bedingungen;
eine nicht lesbare Regel oder fehlende Jobs sind Eingabefehler, niemals Grün.
"""

import argparse
import ast
from collections import Counter
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

VERZEICHNIS = 'scripts/sperren_verzeichnis.json'
MARKEN = {'Haken Claude', 'Haken andere', 'CI', 'Server', 'Skript', 'Graph', 'Sammel', 'Melder'}
GO_ZEILE = re.compile(
    r'Sperren-Go:\s+(?P<datum>\d{4}-\d{2}-\d{2})\s+sha:(?P<sha>[0-9a-f]{12})\s+'
    r'(?:„(?P<wort_de>[^“\r\n]+)“|"(?P<wort_ascii>[^"\r\n]+)")\s+'
    r'https://github\.com/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)/'
    r'(?:issues|pull)/(?P<nummer>[1-9][0-9]*)#issuecomment-(?P<kommentar>[1-9][0-9]*)\s*')
GO_REPO = ('Hans-Henschel', 'kalter-stern')
GO_BASIS_REF = 'refs/remotes/origin/main'
# W11 E3: Netzaufruf im Pflicht-Job, Ablauf ist R3, keine Entwarnung.
GO_ZEIT = 30


class Eingabefehler(ValueError):
    """Die Eingabe kann nicht vollständig geprüft werden."""


def objekt(wert, ort):
    if not isinstance(wert, dict):
        raise Eingabefehler(f'{ort}: Objekt erwartet')
    return wert


def liste(wert, ort):
    if not isinstance(wert, list):
        raise Eingabefehler(f'{ort}: Liste erwartet')
    return wert


def text(wert, ort, leer=False):
    if not isinstance(wert, str) or (not leer and not wert.strip()):
        raise Eingabefehler(f'{ort}: Text erwartet')
    return wert


def texte(wert, ort):
    return [text(x, ort) for x in liste(wert, ort)]


def pfad(wert, ort):
    wert = text(wert, ort)
    if '\\' in wert or wert.startswith('/') or ':' in wert or '..' in wert.split('/'):
        raise Eingabefehler(f'{ort}: relativer Repo-Pfad mit / erwartet: {wert}')
    return wert


def json_lesen(quelle, rel):
    """Auch Git-Objekte unter demselben strengen JSON-Vertrag lesen."""
    def eindeutig(paare):
        d = {}
        for k, v in paare:
            if k in d:
                raise Eingabefehler(f'{rel}: doppeltes Feld {k}')
            d[k] = v
        return d
    try:
        return json.loads(quelle, object_pairs_hook=eindeutig)
    except ValueError as exc:
        raise Eingabefehler(f'{rel}: {exc}') from exc


def lies_json(wurzel, rel):
    try:
        quelle = (wurzel / rel).read_text(encoding='utf-8-sig')
    except OSError as exc:
        raise Eingabefehler(f'{rel}: {exc}') from exc
    return json_lesen(quelle, rel)


def dateiliste(wurzel):
    # Standardbibliotheks-Entsprechung von verborgen_kwargs; kein Repo-Import.
    lauf = subprocess.run(
        ['git', '-C', str(wurzel), 'ls-files', '-z'], capture_output=True,
        stdin=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if lauf.returncode:
        raise Eingabefehler('git ls-files gescheitert: ' + lauf.stderr.decode('utf-8', 'replace'))
    dateien = set(lauf.stdout.decode('utf-8').split('\0')) - {''}
    if not dateien:
        raise Eingabefehler('git ls-files liefert keine Dateien')
    return dateien


def pruefe_form(verz):
    objekt(verz, VERZEICHNIS)
    if type(verz.get('version')) is not int or verz['version'] != 1:
        raise Eingabefehler(f'{VERZEICHNIS}: version 1 erwartet')
    text(verz.get('_hinweis'), '_hinweis')
    for name, wert in verz.items():
        if name not in {'_hinweis', 'version', 'sperren_go'}:
            liste(wert, name)  # Auch kuenftige Listen ganz vergleichen, nie still ignorieren.
    for nr, zeile in enumerate(liste(verz.get('sperren_go', []), 'sperren_go'), 1):
        go_lesen(zeile, f'sperren_go[{nr}]')
    for s in liste(verz.get('sperren'), 'sperren'):
        objekt(s, 'Sperre')
        k = text(s.get('kennung'), 'kennung')
        if 'einordnung' in s and type(s['einordnung']) is not bool:
            raise Eingabefehler(k + '.einordnung: bool erwartet')
        for feld in ('sperre', 'deckung', 'wirkung'):
            text(s.get(feld), k + '.' + feld)
        text(s.get('luecke'), k + '.luecke', leer=True)
        texte(s.get('saetze'), k + '.saetze')
        for t in texte(s.get('tests'), k + '.tests'):
            pfad(t, k + '.tests')
        if 'beispiel' in s:
            text(s['beispiel'], k + '.beispiel')
        for feld in ('durchsetzer', 'melder'):
            for d in liste(s.get(feld), k + '.' + feld):
                objekt(d, k + '.' + feld)
                text(d.get('marke'), k + '.marke')
                for name in ('datei', 'symbol', 'job', 'einstellung', 'zusatz'):
                    if name in d:
                        text(d[name], k + '.' + name)
                if 'datei' in d:
                    pfad(d['datei'], k)
                if 'starter' in d:
                    pfad(d['starter'], k + '.starter')
                for name in ('deny', 'sammel'):
                    if name in d:
                        texte(d[name], k + '.' + name)
    for o in liste(verz.get('blockt_ohne_sperre'), 'blockt_ohne_sperre'):
        objekt(o, 'blockt_ohne_sperre')
        for name in ('werkzeug', 'haelt_an_bei'):
            text(o.get(name), name)
        for name in ('dateien', 'deny', 'jobs', 'haken'):
            texte(o.get(name), o['werkzeug'] + '.' + name)
        for f in o['dateien']:
            pfad(f, o['werkzeug'])
        for sym in liste(o.get('symbole'), o['werkzeug'] + '.symbole'):
            objekt(sym, 'symbol')
            pfad(sym.get('datei'), 'symbol.datei')
            text(sym.get('symbol'), 'symbol.symbol')
        if 'saetze' in o:
            texte(o['saetze'], 'saetze')
        if 'ueberspringbar' in o and type(o['ueberspringbar']) is not bool:
            raise Eingabefehler('ueberspringbar: bool erwartet')
    for m in liste(verz.get('meldet_nur'), 'meldet_nur'):
        objekt(m, 'meldet_nur')
        text(m.get('haken'), 'meldet_nur.haken')
        text(m.get('grund'), 'meldet_nur.grund')
        if 'starter' in m:
            pfad(m['starter'], 'meldet_nur.starter')
    for h in liste(verz.get('haken_eintraege'), 'haken_eintraege'):
        objekt(h, 'haken_eintraege')
        text(h.get('ereignis'), 'haken_eintraege.ereignis')
        text(h.get('matcher'), 'haken_eintraege.matcher', leer=True)
        hook = objekt(h.get('haken'), 'haken_eintraege.haken')
        if text(hook.get('type'), 'haken_eintraege.haken.type') == 'command':
            text(hook.get('command'), 'haken_eintraege.haken.command')
        gruppe = objekt(h.get('gruppe'), 'haken_eintraege.gruppe')
        if 'hooks' in gruppe or gruppe.get('matcher', '') != h['matcher']:
            raise Eingabefehler('haken_eintraege: Gruppe ohne hooks und mit gleichem Matcher erwartet')
    for j in liste(verz.get('job_bedingungen'), 'job_bedingungen'):
        objekt(j, 'job_bedingungen')
        for feld in ('regel', 'abschnitt', 'job', 'art'):
            text(j.get(feld), 'job_bedingungen.' + feld)
        if j['abschnitt'] not in {'queue_conditions', 'merge_conditions'} or j['art'] not in {'pflicht', 'ueberspringbar', 'status'}:
            raise Eingabefehler('job_bedingungen: unbekannter Abschnitt oder unbekannte Art')
        if j['art'] == 'status':
            if j['abschnitt'] != 'queue_conditions' or 'workflow' in j:
                raise Eingabefehler('job_bedingungen.status: nur queue_conditions, kein workflow')
            datei = pfad(j.get('datei'), 'job_bedingungen.datei')
            symbol = text(j.get('symbol'), 'job_bedingungen.symbol')
            if not datei.endswith(('.py', '.ps1')):
                raise Eingabefehler('job_bedingungen.datei: status-Setzer braucht .py oder .ps1')
            if datei.endswith('.py') and not symbol.endswith('()'):
                raise Eingabefehler('job_bedingungen.symbol: Python-status-Setzer braucht Funktion mit ()')
        else:
            workflow = pfad(j.get('workflow'), 'job_bedingungen.workflow')
            if not re.fullmatch(r'\.github/workflows/[^/]+\.ya?ml', workflow):
                raise Eingabefehler('job_bedingungen.workflow: Workflow-Datei erwartet')
    for o in liste(verz.get('opencode_deny'), 'opencode_deny'):
        objekt(o, 'opencode_deny')
        text(o.get('werkzeug'), 'opencode_deny.werkzeug')
        text(o.get('muster'), 'opencode_deny.muster', leer=True)
        text(o.get('gehoert_zu'), 'opencode_deny.gehoert_zu')


def genau(obj):
    """JSON-Vergleich samt Feldtypen, unabhängig von der Schlüsselfolge."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def go_lesen(zeile, ort):
    text(zeile, ort)
    treffer = GO_ZEILE.fullmatch(zeile)
    if treffer is None or '\n' in zeile or '\r' in zeile:
        raise Eingabefehler(f'{ort}: ungueltige Sperren-Go-Zeile: {zeile!r}')
    try:
        date.fromisoformat(treffer['datum'])
    except ValueError as exc:
        raise Eingabefehler(f'{ort}: ungueltiges Kalenderdatum: {zeile!r}') from exc
    wort = treffer['wort_de'] if treffer['wort_de'] is not None else treffer['wort_ascii']
    wort = ' '.join(wort.split())
    if len(wort) < 2 and not wort.isalnum():
        raise Eingabefehler(f'{ort}: Wortlaut braucht mindestens 2 Zeichen oder einen Buchstaben oder eine Ziffer: {zeile!r}')
    return treffer


def sperren_abdruck(name, art, zeile):
    """Oeffentlicher Fingerabdruck: genau([Listenname, Art, volle Zeile])."""
    return hashlib.sha256(genau([name, art, zeile]).encode('utf-8')).hexdigest()[:12]


def zeilen_schluessel(name, zeile):
    felder = {'sperren': ('kennung',), 'blockt_ohne_sperre': ('werkzeug',),
              'meldet_nur': ('haken',), 'opencode_deny': ('werkzeug', 'muster'),
              'job_bedingungen': ('regel', 'abschnitt', 'job')}
    if name == 'haken_eintraege':
        hook = zeile['haken']
        return genau([zeile['ereignis'], zeile['matcher'],
                      hook['command'] if 'command' in hook else hook])
    if name in felder:
        return genau([zeile[f] for f in felder[name]])
    return genau(zeile)  # Kuenftige Liste: ganze Zeile, keine unbelegten Feldannahmen.


def go_aenderungen(alt, neu):
    """Alle Aenderungen samt Go-Pflicht; Ersatz bewahrt auch die alte Zuordnung."""
    sperren = [s for verz in (alt, neu) for s in verz['sperren']]
    kennungen = {s['kennung'] for s in sperren}
    durchsetzer = [d for s in sperren for d in s['durchsetzer'] + s['melder']]
    jobs = {d['job'] for d in durchsetzer if 'job' in d}
    pfade = {d[feld] for d in durchsetzer for feld in ('datei', 'starter') if feld in d}
    # Wie abgleichen(): gleichnamige Shell-Huelle/Python-Datei im selben Ordner.
    pfade |= {str(Path(p).with_suffix(endung)).replace('\\', '/')
              for p in pfade if p.endswith(('.sh', '.py')) for endung in ('.sh', '.py')}

    def pflicht(name, zeile):
        if name in {'blockt_ohne_sperre', 'meldet_nur'}:
            return False
        if name == 'opencode_deny':
            return zeile['gehoert_zu'] in kennungen
        if name == 'job_bedingungen':
            return zeile['job'] in jobs
        if name == 'haken_eintraege':
            if 'command' not in zeile['haken']:
                return True  # Ohne Befehl ist keine Skript-Zuordnung moeglich.
            genannt = haken_pfade(zeile['haken']['command'])
            return not genannt or bool(pfade.intersection(genannt))
        return True  # Sperren und unbekannte kuenftige Listen bleiben Pflicht.

    ergebnis = []
    for name in sorted((alt.keys() | neu.keys()) - {'_hinweis', 'version', 'sperren_go'}):
        gruppen = []
        for verz in (alt, neu):
            gruppe = {}
            for zeile in verz.get(name, []):  # Eine neue/gestrichene oberste Liste ist erlaubt.
                gruppe.setdefault(zeilen_schluessel(name, zeile), Counter())[genau(zeile)] += 1
            gruppen.append(gruppe)
        vorher, nachher = gruppen
        for key in sorted(vorher.keys() | nachher.keys()):
            alte = vorher.get(key, Counter())
            neue = nachher.get(key, Counter())
            weg = sorted((alte - neue).elements())
            dazu = sorted((neue - alte).elements())
            # Die ersten alten Zeilen werden durch die neuen ersetzt; Rest ist Streichung.
            for art, zeilen in (('neu', dazu), ('weg', weg[len(dazu):])):
                for nr, roh in enumerate(zeilen):
                    zeile = json.loads(roh)
                    braucht_go = pflicht(name, zeile)
                    if art == 'neu' and nr < len(weg):
                        braucht_go |= pflicht(name, json.loads(weg[nr]))
                    ergebnis.append((name, key, art, sperren_abdruck(name, art, zeile), braucht_go))
    return ergebnis


def go_basis(wurzel):
    """Zwei Git-Aufrufe im Normalfall, hoechstens drei bei fehlenden Refs."""
    # Der oeffentliche --wurzel-Vertrag umfasst auch reine Eingabekopien.
    # Ohne Git-Metadaten gibt es dort nachweislich keine Vergleichsbasis.
    if not (wurzel / '.git').exists():
        return None

    def git(*args):
        return subprocess.run(
            ['git', '-C', str(wurzel), *args], capture_output=True,
            stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)

    basis = git('merge-base', GO_BASIS_REF, 'HEAD')
    if basis.returncode:
        # Nur nachgewiesen fehlende Refs duerfen den lokalen Warnweg nehmen.
        refs = [git('rev-parse', '--verify', '--quiet', ref + '^{commit}')
                for ref in (GO_BASIS_REF, 'HEAD')]
        if any(r.returncode == 1 for r in refs) and all(r.returncode in {0, 1} for r in refs):
            return None
        raise Eingabefehler('Sperren-Go: merge-base nicht bestimmbar: ' +
                            basis.stderr.decode('utf-8', 'replace'))
    sha = basis.stdout.decode('ascii').strip()
    if not re.fullmatch(r'[0-9a-f]{40,64}', sha):
        raise Eingabefehler('Sperren-Go: ungueltige merge-base-Ausgabe')
    lauf = git('show', sha + ':' + VERZEICHNIS)
    if lauf.returncode:
        raise Eingabefehler('Sperren-Go: Verzeichnis der Basis unlesbar: ' +
                            lauf.stderr.decode('utf-8', 'replace'))
    alt = json_lesen(lauf.stdout.decode('utf-8-sig'), VERZEICHNIS + ' (Basis)')
    pruefe_form(alt)
    return alt


def wort_im_kommentar(wort, kommentar):
    # Gleichlauf mit _wort_im_kommentar() im Ziel-Karten-Haken: der Wortlaut steht vollstaendig in Anfuehrungszeichen.
    # sha-Kennungen weichen \x00, damit kein Zitat neu zusammengefuegt wird.
    rest = ' '.join(re.sub(r'sha:[0-9a-fA-F]+', '\x00', kommentar).split())
    return any(auf + wort + zu in rest for auf, zu in (('„', '“'), ('"', '"'), ('“', '”'), ('«', '»')))


def go_link(treffer, wurzel):
    """Eine gh-Lesung. Ein Fehler oder eine unlesbare Antwort ist R3."""
    try:
        lauf = subprocess.run(
            ['gh', 'api', f'repos/{treffer["owner"]}/{treffer["repo"]}/issues/comments/{treffer["kommentar"]}'],
            cwd=str(wurzel), capture_output=True, text=True, encoding='utf-8',
            stdin=subprocess.DEVNULL, timeout=GO_ZEIT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        if lauf.returncode:
            return 'gh-Lesung gescheitert'
        obj = json_lesen(lauf.stdout, 'gh-Kommentar')
        issue = text(objekt(obj, 'gh-Kommentar').get('issue_url'), 'issue_url')
        body = text(obj.get('body'), 'body', leer=True)
        if obj.get('author_association') not in ('OWNER', 'MEMBER', 'COLLABORATOR'):
            return 'Kommentar nicht belegt: author_association muss OWNER, MEMBER oder COLLABORATOR sein'
        # Nur eigenstaendige Bot-Zeilen sperren, nicht Zitat oder Erwaehnung.
        # Koepfe aus review_antrag.py, ohne Import (autarke Skript-Kopie).
        # Auch eine unvollstaendige Bot-Zeile ist keine persoenliche Freigabe.
        if re.search(r'^[ \t]*(?:\*\*Vom Review-Bot abgenommen am|'
                     r'## (?:Bot-Entscheid|Antrag an Review-Bot)(?=\s|$))', body, re.MULTILINE):
            return 'Review-Bot-Kommentar belegt keine Sperren-Go-Zeile'
        wort = treffer['wort_de'] if treffer['wort_de'] is not None else treffer['wort_ascii']
        if (issue.endswith('/issues/' + treffer['nummer'])
                and wort_im_kommentar(' '.join(wort.split()), body)
                and re.search(r'(?<!\w)sha:' + treffer['sha'] + r'(?![0-9a-fA-F])', body)):
            return None
        return 'Kommentar belegt Nummer, Wortlaut und sha nicht'
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return f'Kommentar nicht lesbar ({type(exc).__name__})'


def go_pruefen(wurzel, neu, link_pruefen):
    alt = go_basis(wurzel)
    if alt is None:
        return [], ['::warning::Sperren-Go: ungeprueft, keine Vergleichsbasis']
    funde = []
    alt_go = Counter(' '.join(z.split()) for z in alt.get('sperren_go', []))
    neu_go = Counter(' '.join(z.split()) for z in neu.get('sperren_go', []))
    for zeile, anzahl in (alt_go - neu_go).items():
        funde.append(f'R3 sperren_go/Historie: alte Go-Zeile fehlt oder wurde geaendert ({anzahl}): {zeile}')
    alte_paare = set()
    for zeile in alt_go:
        treffer = go_lesen(zeile, 'sperren_go (Basis)')
        alte_paare.add((treffer['kommentar'], treffer['sha']))
    neue = []
    neue_paare = set()
    for zeile in (neu_go - alt_go).elements():
        treffer = go_lesen(zeile, 'sperren_go')
        paar = (treffer['kommentar'], treffer['sha'])
        if zeile in alt_go or paar in alte_paare:
            funde.append(f'R3 sperren_go/wiederverwendet: alte Freigabe (Text oder Kommentar/sha-Paar): {zeile}')
        elif paar in neue_paare:
            funde.append(f'R3 sperren_go/wiederverwendet: neues Kommentar/sha-Paar mehrfach: {zeile}')
        else:
            neue_paare.add(paar)
            neue.append((zeile, treffer))
    ungeprueft = 0
    for nr, (name, key, art, sha, pflicht) in enumerate(go_aenderungen(alt, neu), 1):
        ort = name + '/' + ','.join(str(x) for x in json.loads(key)) if name in {
            'sperren', 'blockt_ohne_sperre', 'meldet_nur', 'haken_eintraege',
            'opencode_deny', 'job_bedingungen'} else name + '/' + key
        passend = next((i for i, (_, t) in enumerate(neue) if t['sha'] == sha), None)
        if passend is None:
            if not pflicht:
                continue  # Freiwillige passende Go-Zeilen werden unten trotzdem geprueft.
            funde.append(f'R3 {ort}: {art}, neue Go-Zeile fehlt (Aenderung {nr}); sha:{sha}; '
                         f'Sperren-Go: <Datum> sha:{sha} „<Hans-Wortlaut>“ <Kommentar-Link>')
            continue
        zeile, treffer = neue.pop(passend)
        if (treffer['owner'], treffer['repo']) != GO_REPO:
            funde.append(f'R3 {ort}: falsches Repo im Kommentar-Link: {zeile}')
        elif link_pruefen or os.environ.get('GH_TOKEN'):
            fehler = go_link(treffer, wurzel)
            if fehler:
                funde.append(f'R3 {ort}: {fehler}: {zeile}')
        else:
            ungeprueft += 1
    for zeile, _ in neue:
        funde.append(f'R3 sperren_go/ohne_Aenderung: neue Go-Zeile passt zu keiner Aenderung: {zeile}')
    warnungen = [f'::warning::Sperren-Go: Link ungeprueft ({ungeprueft})'] if ungeprueft else []
    return funde, warnungen


def haken_eintrag(ereignis, gruppe, haken):
    return {'ereignis': ereignis, 'matcher': gruppe.get('matcher', ''),
            'gruppe': {k: v for k, v in gruppe.items() if k != 'hooks'},
            'haken': haken}


def fremde_workflow_jobs(quelle):
    """Sucht Job-Schlüssel ohne Formvertrag für fremde Workflow-Dateien."""
    aktiv = False
    zeilen = []
    for zeile in quelle.splitlines():
        if not zeile.strip() or zeile.lstrip().startswith('#'):
            continue
        if re.fullmatch(r'''(?:jobs|'jobs'|"jobs"):\s*(?:#.*)?''', zeile):
            aktiv = True
            continue
        if not aktiv:
            continue
        if not zeile[0].isspace():
            aktiv = False
            continue
        zeilen.append(zeile)
    if not zeilen:
        return []
    einzug = min(len(z) - len(z.lstrip()) for z in zeilen)
    jobs = []
    for zeile in zeilen:
        if len(zeile) - len(zeile.lstrip()) != einzug:
            continue
        treffer = re.match(r'''\s+(?:([A-Za-z_][\w-]*)|'([A-Za-z_][\w-]*)'|"([A-Za-z_][\w-]*)"):\s*(?:.*)$''', zeile)
        if treffer:
            jobs.append(next(g for g in treffer.groups() if g is not None))
    return jobs


def workflow_jobs(wurzel, dateien, streng):
    """Nur benannte Workflows haben einen Formvertrag; fremde nur durchsuchen."""
    ergebnis = {}
    for rel in sorted(f for f in dateien if re.fullmatch(r'\.github/workflows/[^/]+\.ya?ml', f)):
        quelle = (wurzel / rel).read_text(encoding='utf-8-sig')
        if rel not in streng:
            for job in fremde_workflow_jobs(quelle):
                ergebnis.setdefault(job, set()).add(rel)
            continue
        aktiv = False
        jobs = []
        koepfe = 0
        for zeile in quelle.splitlines():
            if not zeile.strip() or zeile.lstrip().startswith('#'):
                continue
            if re.match(r'^jobs\s*:', zeile):
                if not re.fullmatch(r'jobs:\s*(?:#.*)?', zeile):
                    raise Eingabefehler(rel + ': jobs nicht lesbar')
                koepfe += 1
                aktiv = True
                continue
            if not aktiv:
                continue
            if not zeile[0].isspace():
                aktiv = False
                continue
            if '\t' in zeile[:len(zeile) - len(zeile.lstrip())]:
                raise Eingabefehler(rel + ': Job-Einrückung nicht lesbar')
            if len(zeile) - len(zeile.lstrip()) <= 2:
                treffer = re.fullmatch(r'  ([A-Za-z_][\w-]*):\s*(?:#.*)?', zeile)
                if not treffer:
                    raise Eingabefehler(rel + ': Job nicht lesbar: ' + zeile.strip())
                jobs.append(treffer[1])
            elif not jobs:
                raise Eingabefehler(rel + ': Job-Schlüssel nicht lesbar')
        if koepfe != 1 or not jobs or len(jobs) != len(set(jobs)):
            raise Eingabefehler(rel + ': keine eindeutige jobs-Liste')
        for job in jobs:
            ergebnis.setdefault(job, set()).add(rel)
    return ergebnis


def haken_pfade(command):
    return re.findall(r'(?<!\w)scripts/(?:[\w.-]+/)*[\w.-]+\.(?:sh|py)\b', command)


def haken_lesen(settings):
    ergebnis = {}
    starter = set()
    eintraege = Counter()
    block_starter = set()
    for ereignis, gruppen in objekt(settings.get('hooks'), 'settings.hooks').items():
        text(ereignis, 'Haken.ereignis')
        for gruppe in liste(gruppen, 'hooks.' + ereignis):
            gruppe = objekt(gruppe, 'Hakengruppe')
            text(gruppe.get('matcher', ''), 'Haken.matcher', leer=True)
            for h in liste(gruppe.get('hooks'), 'hooks'):
                h = objekt(h, 'Haken')
                typ = text(h.get('type'), 'Haken.type')
                if typ == 'command':
                    text(h.get('command'), 'Haken.command')
                eintraege[genau(haken_eintrag(ereignis, gruppe, h))] += 1
                if 'command' not in h:
                    continue
                cmd = text(h['command'], 'Haken.command')
                pfade = haken_pfade(cmd)
                starter.update(pfade)
                if ereignis in {'PreToolUse', 'Stop'}:
                    block_starter.update(pfade)
                # Auch ein fremder Befehl bleibt in der zugeordneten Menge.
                for name in [Path(p).stem for p in pfade] or [cmd]:
                    ergebnis.setdefault(name, set()).add(ereignis)
    return ergebnis, starter, eintraege, block_starter


def mergify_lesen(wurzel):
    quelle = (wurzel / '.mergify.yml').read_text(encoding='utf-8-sig')
    block = re.search(r'^queue_rules:[ \t]*\n((?:[ \t]+[^\n]*\n|\s*\n|#[^\n]*\n)*)', quelle + '\n', re.M)
    if not block:
        raise Eingabefehler('.mergify.yml: queue_rules nicht lesbar')
    # Jede Listenzeile beginnt eine Regel, unabhaengig von der Schluesselfolge.
    bloecke = re.split(r'^  - ', block[1], flags=re.M)
    if bloecke[0].strip() or len(bloecke) == 1:
        raise Eingabefehler('.mergify.yml: keine lesbaren Regeln')
    regeln, alle, ueberspringbar = [], set(), set()
    bedingungen = Counter()
    for rohblock in bloecke[1:]:
        zeilen = [('    ' + rohblock).splitlines()[0]] + rohblock.splitlines()[1:]
        zeilen = [z.split('#', 1)[0].rstrip() for z in zeilen]
        namen = [m[1] for z in zeilen if (m := re.fullmatch(r'    name:\s*([\w.-]+)', z))]
        if len(namen) != 1 or any(r['name'] == namen[0] for r in regeln):
            raise Eingabefehler('.mergify.yml: Regel ohne eindeutigen lesbaren name')
        regel = {'name': namen[0], 'merge': set(), 'merge_gelesen': set(), 'abschnitte': set()}
        regeln.append(regel)
        bereich = None
        gruppen = []
        for z in zeilen:
            if not z.strip():
                continue
            abschnitt = re.fullmatch(r'    (queue_conditions|merge_conditions):', z)
            if abschnitt:
                bereich = abschnitt[1]
                if bereich in regel['abschnitte']:
                    raise Eingabefehler('.mergify.yml: doppelter Abschnitt ' + bereich)
                regel['abschnitte'].add(bereich)
                continue
            if re.match(r'^    \S', z):
                bereich = None
            if not bereich:
                continue
            if z.startswith('      - '):
                gruppen.append((bereich, []))
            job = re.fullmatch(r'( +)- check-(success|skipped)\s*=\s*([\w.-]+)', z)
            if job:
                if not gruppen or gruppen[-1][0] != bereich:
                    raise Eingabefehler('.mergify.yml: Job ohne eigene Bedingung')
                einzug, art, name = job.groups()
                gruppen[-1][1].append((art, name, len(einzug) == 6))
                alle.add(name)
                if bereich == 'merge_conditions':
                    regel['merge_gelesen'].add(name)
                if art == 'skipped':
                    ueberspringbar.add(name)
                elif bereich == 'merge_conditions' and len(einzug) == 6:
                    regel['merge'].add(name)
            elif 'check-' in z:
                raise Eingabefehler('.mergify.yml: check-Bedingung nicht lesbar: ' + z.strip())
            elif gruppen and re.fullmatch(r' {10}- label\s*=\s*[\w:.-]+', z):
                gruppen[-1][1].append(('label', '', False))
            elif gruppen and z != '      - or:':
                # Andere Verschachtelungen sind weder Pflicht noch Status.
                gruppen[-1][1].append(('andere', '', False))
        for abschnitt, gruppe in gruppen:
            for name in {j for art, j, _ in gruppe if art in {'success', 'skipped'}}:
                if gruppe == [('success', name, True)]:
                    art = 'pflicht'
                elif sorted(gruppe) == [('skipped', name, False), ('success', name, False)]:
                    art = 'ueberspringbar'
                elif (abschnitt == 'queue_conditions'
                      and gruppe.count(('success', name, False)) == 1
                      and all(e == ('success', name, False) or e[0] == 'label' for e in gruppe)):
                    art = 'status'
                else:
                    art = 'verschachtelt'
                bedingungen[(regel['name'], abschnitt, name, art)] += 1
    if not regeln or not alle or any(not r['merge_gelesen'] or r['abschnitte'] != {'queue_conditions', 'merge_conditions'} for r in regeln):
        raise Eingabefehler('.mergify.yml: keine vollständigen Regeln mit Jobs gelesen')
    return regeln, alle, ueberspringbar, bedingungen


class Symbole:
    """Jede Quelldatei höchstens einmal lesen und parsen, einschließlich Methoden."""

    def __init__(self, wurzel):
        self.wurzel = wurzel
        self.cache = {}

    def vorhanden(self, datei, symbol):
        if not datei.endswith(('.py', '.ps1')):
            return True
        if datei not in self.cache:
            quelle = (self.wurzel / datei).read_text(encoding='utf-8-sig')
            if datei.endswith('.py'):
                baum = ast.parse(quelle, filename=datei)
                funktionen = {n.name for n in ast.walk(baum) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
                konstanten = set()
                for n in baum.body:
                    ziele = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AnnAssign) else []
                    konstanten.update(x.id for ziel in ziele for x in ast.walk(ziel) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store))
                self.cache[datei] = (funktionen, konstanten)
            else:
                self.cache[datei] = {m.lower() for m in re.findall(r'^\s*function\s+(?:global:|script:)?([\w-]+)\s*(?:\{|\()', quelle, re.I | re.M)}
        if datei.endswith('.ps1'):
            return symbol.removesuffix('()').lower() in self.cache[datei]
        funktionen, konstanten = self.cache[datei]
        return symbol[:-2] in funktionen if symbol.endswith('()') else symbol in konstanten


def abgleichen(wurzel):
    verz = lies_json(wurzel, VERZEICHNIS)
    pruefe_form(verz)
    settings = objekt(lies_json(wurzel, '.claude/settings.json'), 'settings')
    deny_ist = set(texte(objekt(settings.get('permissions'), 'permissions').get('deny'), 'permissions.deny'))
    haken, starter, haken_ist, block_starter = haken_lesen(settings)
    policy = objekt(lies_json(wurzel, 'scripts/hooks/deny_policy.json'), 'deny_policy')
    opencode = objekt(lies_json(wurzel, 'opencode.json'), 'opencode')
    einordnung = liste(lies_json(wurzel, 'scripts/einordnung_regeln.json'), 'einordnung_regeln')
    drei_ist = {text(objekt(e, 'einordnung').get('id'), 'einordnung.id') for e in einordnung}
    regeln, jobs_ist, skipped, jobs_ist_genau = mergify_lesen(wurzel)
    dateien = dateiliste(wurzel)
    symbole = Symbole(wurzel)
    workflows = workflow_jobs(wurzel, dateien, {j['workflow'] for j in verz['job_bedingungen'] if 'workflow' in j})
    funde = set()

    def fund(richtung, kennung, grund):
        funde.add(f'{richtung} {kennung}: {grund}')

    if 'disableAllHooks' in settings and type(settings['disableAllHooks']) is not bool:
        raise Eingabefehler('settings.disableAllHooks: bool erwartet')
    if settings.get('disableAllHooks') is True:
        fund('R1', 'disableAllHooks', 'Alle Claude-Haken sind abgeschaltet')

    # OpenCode und Claude haben getrennte, ausdrücklich zugeordnete Listen.
    oc_ist = set()
    for tool, wert in objekt(opencode.get('permission'), 'opencode.permission').items():
        if isinstance(wert, dict):
            for muster, entscheid in wert.items():
                text(entscheid, 'opencode.permission.' + tool)
                if entscheid == 'deny':
                    oc_ist.add((tool, muster))
        else:
            text(wert, 'opencode.permission.' + tool)
            if wert == 'deny':
                oc_ist.add((tool, ''))

    for f in starter:
        if f not in dateien:
            fund('R1', Path(f).stem, 'Starter-Datei fehlt im Git-Verzeichnis: ' + f)

    def datei_pruefen(k, f, sym=None):
        if f not in dateien:
            fund('R1', k, 'Datei fehlt im Git-Verzeichnis: ' + f)
        elif sym and not symbole.vorhanden(f, sym):
            fund('R1', k, f'Symbol {sym} fehlt in {f}')

    sperren = verz['sperren']
    kennungen = [s['kennung'] for s in sperren]
    for k in set(kennungen):
        if kennungen.count(k) != 1:
            fund('R1', k, 'Kennung ist nicht eindeutig')
    einordnung_soll = {s['kennung'] for s in sperren if s.get('einordnung') is True}
    for k in einordnung_soll.symmetric_difference(drei_ist):
        fund('R1', k, 'Einordnungs-Kennung stimmt nicht mit einordnung_regeln.json ueberein')

    ds = [(s['kennung'], d) for s in sperren for d in s['durchsetzer'] + s['melder']]
    block = verz['blockt_ohne_sperre']
    deny_liste = {x for _, d in ds for x in d.get('deny', [])} | {x for o in block for x in o['deny']}
    jobs_liste = {d['job'] for _, d in ds if 'job' in d} | {x for o in block for x in o['jobs']}
    datei_liste = {d['datei'] for _, d in ds if 'datei' in d} | {f for o in block for f in o['dateien']}
    haken_block = {Path(f).stem for f in datei_liste} | {h for o in block for h in o['haken']}
    melder = {m['haken'] for m in verz['meldet_nur']}

    haken_soll = Counter(genau(h) for h in verz['haken_eintraege'])
    jobs_soll = Counter((j['regel'], j['abschnitt'], j['job'], j['art']) for j in verz['job_bedingungen'])
    for richtung, unterschied in [('R1', haken_soll - haken_ist), ('R2', haken_ist - haken_soll)]:
        for roh, anzahl in unterschied.items():
            h = json.loads(roh)
            ereignis, matcher = h['ereignis'], h['matcher']
            hook = h['haken']
            command = hook.get('command')
            namen = (', '.join(Path(p).stem for p in haken_pfade(command)) or command
                     if command is not None else ereignis + ' ' + hook['type'])
            fund(richtung, namen, f'Haken-Eintrag {ereignis}, Matcher {matcher!r}, vollständig {roh}: {anzahl} mal nur ' +
                 ('im Verzeichnis' if richtung == 'R1' else 'in settings'))
    for richtung, unterschied in [('R1', jobs_soll - jobs_ist_genau), ('R2', jobs_ist_genau - jobs_soll)]:
        for (regel, abschnitt, job, art), anzahl in unterschied.items():
            fund(richtung, job, f'Regel {regel}, {abschnitt}, {art}: {anzahl} mal nur ' +
                 ('im Verzeichnis' if richtung == 'R1' else 'in .mergify.yml'))

    for j in verz['job_bedingungen']:
        if j['art'] == 'status':
            datei_pruefen(j['job'], j['datei'], j['symbol'])
            if j['job'] in workflows:
                fund('R1', j['job'], 'Workflow-Job ist kein Skript-Status; gefunden: ' +
                     ', '.join(sorted(workflows[j['job']])))
            continue
        job, workflow = j['job'], j['workflow']
        datei_pruefen(job, workflow)
        if workflows.get(job, set()) != {workflow}:
            fund('R1', job, 'Job muss in genau dieser einen versionierten Workflow-Datei stehen: ' + workflow +
                 '; gefunden: ' + (', '.join(sorted(workflows.get(job, set()))) or 'nirgends'))

    for s in sperren:
        k = s['kennung']
        blockende = [d for d in s['durchsetzer'] if d['marke'] != 'Melder']
        erwartet = 'blockt' if blockende else 'meldet' if s['melder'] or s['durchsetzer'] else 'keins'
        if s['wirkung'] != erwartet:
            fund('R1', k, f'Wirkung muss {erwartet} sein')
        if s['deckung'] not in ({'ja', 'teil'} if blockende else {'keine'}):
            fund('R1', k, 'Deckung passt nicht zu den Durchsetzern')
        if not blockende and not s['luecke'].strip():
            fund('R1', k, 'ohne Durchsetzer ist eine benannte Luecke Pflicht')
        if s['deckung'] == 'teil' and not s['luecke'].strip():
            fund('R1', k, 'Teil-Deckung braucht eine benannte Luecke')
        for m in s['melder']:
            if m['marke'] != 'Melder':
                fund('R1', k, 'melder darf nur die Marke Melder fuehren')
        for t in s['tests']:
            datei_pruefen(k, t)
    for k, d in ds:
        marke = d['marke']
        if marke not in MARKEN:
            fund('R1', k, 'unbekannte Marke ' + marke)
        f = d.get('datei')
        if f:
            if f.endswith(('.py', '.ps1')) and not d.get('symbol'):
                fund('R1', k, 'Python-/PowerShell-Durchsetzer braucht symbol: ' + f)
            datei_pruefen(k, f, d.get('symbol'))
        if 'starter' in d:
            datei_pruefen(k, d['starter'])
        if marke not in {'Server', 'Sammel'} and not f:
            fund('R1', k, 'Durchsetzer braucht eine Datei')
        if marke == 'Server' and not d.get('einstellung'):
            fund('R1', k, 'Server braucht eine benannte Einstellung')
        if marke == 'Sammel':
            if not d.get('sammel'):
                fund('R1', k, 'Sammel braucht Verweise')
            for ref in d.get('sammel', []):
                if ref not in kennungen:
                    fund('R1', k, 'Sammel-Verweis unbekannt: ' + ref)
                elif not any(x['kennung'] == ref and any(
                        d['marke'] in MARKEN - {'Sammel', 'Melder'}
                        for d in x['durchsetzer']) for x in sperren):
                    fund('R1', k, 'Sammel-Verweis ohne eigenen blockenden Durchsetzer: ' + ref)
        if marke == 'Haken Claude' and f:
            if f == '.claude/settings.json':
                if not d.get('deny'):
                    fund('R1', k, 'Haken Claude in .claude/settings.json braucht nicht leeres deny')
            elif f not in block_starter and not (f.endswith('.py') and f[:-3] + '.sh' in block_starter):
                fund('R1', k, 'Haken nicht unter PreToolUse oder Stop eingehaengt: ' + f)
        for muster in d.get('deny', []):
            if muster not in deny_ist:
                fund('R1', k, 'permissions.deny fehlt: ' + muster)
        if marke == 'CI':
            job = d.get('job')
            if not job:
                fund('R1', k, 'CI-Durchsetzer braucht einen Job')
            elif job in skipped or any(job not in r['merge'] for r in regeln):
                fund('R1', k, f'Job {job} ist nicht in jeder Regel zwingend mit check-success verlangt oder ist ueberspringbar')
    for o in block:
        for name in o['haken']:
            if name not in haken:
                fund('R1', o['werkzeug'], 'Haken nicht eingehaengt: ' + name)
        for muster in o['deny']:
            if muster not in deny_ist:
                fund('R1', o['werkzeug'], 'permissions.deny fehlt: ' + muster)
        for f in o['dateien']:
            datei_pruefen(o['werkzeug'], f)
        for sym in o['symbole']:
            datei_pruefen(o['werkzeug'], sym['datei'], sym['symbol'])
        for job in o['jobs']:
            if job not in jobs_ist:
                fund('R1', o['werkzeug'], 'Job fehlt: ' + job)
            if job in skipped and not o.get('ueberspringbar'):
                fund('R1', o['werkzeug'], 'Job ist ueberspringbar: ' + job)
    for name in haken.keys() - haken_block - melder:
        fund('R2', name, 'Haken steht in keiner Liste')
    for m in verz['meldet_nur']:
        if 'starter' in m:
            datei_pruefen(m['haken'], m['starter'])
    for name in melder:
        if name in haken_block:
            fund('R2', name, 'meldet_nur und blockend zugleich gelistet')
        if name not in haken:
            fund('R2', name, 'meldet_nur ist nicht mehr eingehaengt')
    for muster in deny_ist - deny_liste:
        fund('R2', muster, 'permissions.deny steht in keiner Liste')

    zuordnungen = {}
    besitzer = set(kennungen) | {o['werkzeug'] for o in block}
    for o in verz['opencode_deny']:
        token = (o['werkzeug'], o['muster'])
        k = o['gehoert_zu']
        if k not in besitzer:
            fund('R1', k, 'OpenCode-Zuordnung ist unbekannt')
        if token in zuordnungen:
            fund('R1', k, 'OpenCode-Verbot doppelt gelistet: ' + ':'.join(token))
        zuordnungen[token] = k
    oc_soll = set(zuordnungen)
    for token in oc_soll - oc_ist:
        fund('R1', zuordnungen[token], 'OpenCode deny fehlt in opencode.json: ' + ':'.join(token).rstrip(':'))
    for token in oc_ist - oc_soll:
        fund('R2', ':'.join(token).rstrip(':'), 'opencode deny steht in keiner Liste')

    policy_ids = set()
    policy_oc = set()
    for res in liste(policy.get('resources'), 'deny_policy.resources'):
        res = objekt(res, 'resource')
        rid = text(res.get('id'), 'resource.id')
        if rid in policy_ids:
            raise Eingabefehler('deny_policy: doppelte id ' + rid)
        policy_ids.add(rid)
        claude = set(texte(res.get('claude_deny', []), rid + '.claude_deny'))
        for muster in claude - deny_liste:
            fund('R2', muster, f'deny_policy {rid} steht in keiner Liste')
        for key, werte in res.items():
            if key.startswith('opencode_') and key.endswith('_deny'):
                tool = key[len('opencode_'):-len('_deny')]
                for muster in texte(werte, rid + '.' + key):
                    token = (tool, muster)
                    policy_oc.add(token)
                    if token not in oc_soll:
                        fund('R2', ':'.join(token), f'deny_policy {rid} steht nicht in opencode_deny')
                    if token not in oc_ist:
                        fund('R1', rid, 'OpenCode deny fehlt in opencode.json: ' + ':'.join(token))
    # Ganze Werkzeuge (task/question) haben kein Muster in der Ressourcen-Policy.
    for token in {t for t in oc_soll if t[1]} - policy_oc:
        fund('R1', zuordnungen[token], 'OpenCode deny fehlt in deny_policy.json: ' + ':'.join(token))
    for job in jobs_ist - jobs_liste:
        fund('R2', job, 'Job steht in keiner Liste')
    for f in dateien:
        if re.fullmatch(r'scripts/hooks/[^/]+_gate_adapter\.py', f) and f not in datei_liste:
            fund('R2', f, 'Adapter steht in keiner Liste')
    zahlen = (len(sperren), sum(len(s['durchsetzer']) for s in sperren),
              sum(not s['durchsetzer'] for s in sperren),
              len(haken), len(deny_ist), len(jobs_ist))
    return sorted(funde), zahlen


def ausgabe(zeile):
    # Nur die Ausgabe-Grenze ersetzt nicht darstellbare Zeichen, nie Eingaben.
    kodierung = getattr(sys.stdout, 'encoding', None) or 'ascii'
    print(zeile.encode(kodierung, 'backslashreplace').decode(kodierung))


def main(argv=None):
    try:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--wurzel', type=Path, default=Path(__file__).resolve().parents[1])
        parser.add_argument('--link-pruefen', action='store_true', help='Neue Sperren-Go-Links mit gh lesen')
        args = parser.parse_args(argv)
        funde, zahlen = abgleichen(args.wurzel)
        go_funde, warnungen = go_pruefen(args.wurzel, lies_json(args.wurzel, VERZEICHNIS), args.link_pruefen)
        funde = sorted(funde + go_funde)
        for zeile in funde:
            ausgabe(zeile)
        if funde:
            for zeile in warnungen:
                ausgabe(zeile)
            ausgabe(f'{len(funde)} Befunde: Verzeichnis-Zeile nachziehen oder Durchsetzer wiederherstellen.')
            return 1
        ausgabe('OK: %d Sperren, %d Durchsetzer, %d ohne Durchsetzer, %d Haken, %d deny, %d Jobs.' % zahlen)
        for zeile in warnungen:
            ausgabe(zeile)
        return 0
    except Exception as exc:
        ausgabe(f'Eingabefehler: {type(exc).__name__}: {exc}')
        return 2


if __name__ == '__main__':
    sys.exit(main())
