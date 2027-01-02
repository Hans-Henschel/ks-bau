"""Worker-Texte mit eigenen Werten lesen; Git-Muster auf Gleichlauf pruefen.

Keine Zugangsdaten: die Namensliste enthaelt nur neutrale Vorgaben oder null.
Ohne @@{...} liest einsetzen() keine Werte; die Orts-Wahl liest nur den Rechner-Schalter.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PureWindowsPath
import re
import string
import subprocess
import sys
from xml.sax.saxutils import escape
import xml.etree.ElementTree as ET

# Auch als scripts.worker_werte und als allein kopiertes Skript benutzbar.
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import ablage_zustand
from ks_ort_git import git_umgebung
from worker_ablage import WorkerFehler
from worker_tafel import werkstatt_pruefen, werkstatt_wurzel

VORGABE = Path(__file__).resolve().parents[1] / 'config/worker_werte.json'
RECHNER_DATEI = 'worker_werte_rechner.json'
NAME = re.compile(r'[A-Z0-9_]+\Z')
# Ohne Eintrag in der Rechner-Datei aus der Regel alt/neu in `wurzeln` berechnet, relativ zum System-Ort.
GRUNDKOPIE_NAMEN = ('BOT_HAUPT_ORDNER', 'BOT_KOPIE_ORDNER')


class WorkerTemplate(string.Template):
    delimiter = '@@'
    flags = 0
    # Template erwartet escaped/named; (?!) laesst beide nie treffen: nur @@{NAME}, kein Escape/Kurzname.
    pattern = r'@@(?:(?P<escaped>(?!))|(?P<named>(?!))|\{(?P<braced>[A-Z0-9_]+)\}|(?P<invalid>\{))'


def _json(roh, herkunft):
    try:
        obj = json.loads(roh)
    except (ValueError, UnicodeError) as exc:
        raise WorkerFehler('Kaputte Werte-Datei %s: %s' % (herkunft, exc)) from exc
    if not isinstance(obj, dict) or type(obj.get('version')) is not int or obj['version'] != 1 or not isinstance(obj.get('werte'), dict):
        raise WorkerFehler('Werte-Datei %s: erwartet version 1 und werte-Objekt' % herkunft)
    return obj['werte']


def _bytes(datei):
    try:
        return Path(datei).read_bytes()
    except OSError as exc:
        raise WorkerFehler('Datei nicht lesbar: %s: %s' % (datei, exc)) from exc


def _einzeilig(wert):
    return (isinstance(wert, str) and '@@{' not in wert
            and not any(c in wert for c in '\r\n\v\f\x85\u2028\u2029'))


def laden(vorgabe=None, werte=None):
    """Namensliste und Rechner-Datei laden, Rechner vor neutraler Vorgabe."""
    vorgabe = VORGABE if vorgabe is None else vorgabe
    namen = _json(_bytes(vorgabe), vorgabe)
    return _mit_rechnerwerten(namen, werte)[0]


def _mit_rechnerwerten(namen, werte):
    """Ein Lade- und Pruefweg fuer Datei- und Index-Namenslisten."""
    datei = Path(ablage_zustand.pfad(RECHNER_DATEI) if werte is None else werte)
    eigene = _json(_bytes(datei), datei) if datei.exists() or werte is not None else {}
    return _werte_validieren(namen, eigene, datei), datei


def _grundkopie_ordner(name):
    """Pfad der Grundkopie unter dem System-Ort mit `/`; nicht bestimmbar oder ausserhalb: WorkerFehler."""
    import wurzeln
    try:
        # Wie `wurzeln.loesch_schutz`: ohne Ortsvariable gilt der ueber Git gefundene Hauptordner (`env={}`).
        # Ist das die Werkzeug-Kopie, waeren beide Werte falsch.
        if (not any((os.environ.get(n) or '').strip() for n in wurzeln.ENV_SYSTEM_ORT)
                and wurzeln.ist_werkzeug_klon(wurzeln.systemorte(env={}).hauptordner)):
            raise WorkerFehler('Wert %s nicht bestimmbar: ohne KS_SYSTEM_ORT gaelte die Werkzeug-Kopie als '
                               'Hauptordner' % name)
        orte = wurzeln.systemorte()
        pfad =(orte.hauptordner if name == 'BOT_HAUPT_ORDNER'
                else wurzeln.code_grundkopie(orte.fremd_ordner))
    except wurzeln.WurzelFehler as exc:
        raise WorkerFehler('Wert %s nicht bestimmbar: %s' % (name, exc)) from exc
    for meldung in orte.meldungen:
        print('WARNUNG · %s: %s' % (name, meldung), file=sys.stderr)
    try:
        rel = Path(pfad).relative_to(orte.system_ort).as_posix()
    except ValueError as exc:
        raise WorkerFehler('Wert %s nicht bestimmbar: %s liegt nicht unter dem System-Ort %s' %
                           (name, pfad, orte.system_ort)) from exc
    if rel == '.':
        raise WorkerFehler('Wert %s nicht bestimmbar: %s ist der System-Ort selbst' % (name, pfad))
    return rel


def _einsetzen(text, herkunft, werte, datei):
    tpl = WorkerTemplate(text)
    if not tpl.is_valid():
        raise WorkerFehler('Ungueltiger Platzhalter in %s (erwartet @@{NAME})' % herkunft)
    namen = tpl.get_identifiers()
    # Nur benutzte Namen berechnen; ein Eintrag (auch ein leerer) geht vor.
    werte = dict(werte, **{n: _grundkopie_ordner(n) for n in namen
                           if n in GRUNDKOPIE_NAMEN and n in werte and werte[n] is None})
    for n in GRUNDKOPIE_NAMEN:
        # Stehen unzitiert in Bash-Regeln hinter BOT_ORT_BASH.
        if n in namen and (werte.get(n) or '').strip() and (
                not re.fullmatch(r'[^/\\:\s]+(?:/[^/\\:\s]+)*', werte[n])
                or any(t.endswith('.') for t in werte[n].split('/'))):
            raise WorkerFehler('Wert %s in %s: erwartet Ordner/Unterordner unter dem System-Ort, mit /, ohne '
                               'Leerzeichen, Laufwerk, . oder .. (Quelle %s)' % (n, datei, herkunft))
    fehlt = sorted(n for n in namen if not (werte.get(n) or '').strip())
    if fehlt:
        raise WorkerFehler('Fehlende oder leere Werte in %s: %s; eintragen in %s' %
                           (herkunft, ', '.join(fehlt), datei))
    # Nur benutzte Pfade pruefen: ein fremder Auftrag darf unabhaengig bleiben.
    for n in namen:
        form = (r'//[a-z]/[^/\\]+(?:/[^/\\]+)*' if n.endswith('_RECHTE') else
                r'[A-Z]:/[^/\\]+(?:/[^/\\]+)*' if n == 'BOT_ORT_BASH' else None)
        if form is not None and not re.fullmatch(form, werte[n]):
            erwartet = 'X:/Ordner' if n == 'BOT_ORT_BASH' else '//x/Ordner'
            raise WorkerFehler('Wert %s in %s: erwartet %s mit Schraegstrichen, ohne '
                               'abschliessenden Schraegstrich (Quelle %s)' %
                               (n, datei, erwartet, herkunft))
        if n == 'BOT_ORT_BASH' and re.search(r'\s', werte[n]):
            raise WorkerFehler('Wert %s in %s: BOT_ORT_BASH steht unzitiert in Bash-Regeln, '
                               'erwartet X:/Ordner ohne Leerzeichen (Quelle %s)' %
                               (n, datei, herkunft))
        if form is not None:
            teile = [t for t in re.split(r'[/\\]', werte[n]) if t]
            # Windows schneidet End-Punkte eines Teilstuecks ab; eine Sperre wie
            # //x/Probe. wuerde deshalb ins Leere gehen.
            ungueltig = [t for t in teile if t in ('.', '..') or t != t.strip()
                         or t.endswith('.')]
            if ungueltig:
                erwartet = ('X:/Ordner ohne Leerzeichen' if n == 'BOT_ORT_BASH'
                            else '//x/Ordner, Leerzeichen mitten im Teilstueck erlaubt')
                raise WorkerFehler('Wert %s in %s: kein Teilstueck . oder .., kein '
                                   'Rand-Leerzeichen und kein End-Punkt, erwartet %s '
                                   '(Quelle %s)' %
                                   (n, datei, erwartet, herkunft))
    suffix = Path(herkunft).suffix.lower()
    if suffix == '.xml':
        ungueltig = sorted(n for n in namen if '--' in werte[n])
        if ungueltig:
            raise WorkerFehler('Werte mit -- in %s: %s; -- ist in XML-Kommentaren verboten (Werte-Datei %s)' %
                               (herkunft, ', '.join(ungueltig), datei))
    ersetzt = {n: escape(werte[n]) if suffix == '.xml' else
               json.dumps(werte[n], ensure_ascii=False)[1:-1] if suffix == '.json' else werte[n]
               for n in namen}
    fertig = tpl.substitute(ersetzt)
    if '@@{' in fertig:
        raise WorkerFehler('Offener Platzhalter nach Einsetzen in %s (Naht zwischen Wert und Text)' % herkunft)
    if suffix == '.xml':
        try:
            ET.fromstring(fertig)
        except ET.ParseError as exc:
            raise WorkerFehler('Ungueltiges XML nach Einsetzen in %s (Namen: %s; Werte-Datei %s): %s' %
                               (herkunft, ', '.join(namen), datei, exc)) from exc
    return fertig


def einsetzen(text, herkunft):
    """Fertiger Text oder WorkerFehler, niemals eine teilweise Ersetzung."""
    if '@@{' not in text:
        return text
    # Tippfehler auch ohne Zugriff auf Werte als solche melden.
    if not WorkerTemplate(text).is_valid():
        raise WorkerFehler('Ungueltiger Platzhalter in %s (erwartet @@{NAME})' % herkunft)
    return _einsetzen(text, herkunft, laden(), ablage_zustand.pfad(RECHNER_DATEI))


def text_ort():
    """Rechnerweiter Schalter; fehlende Datei/Feld bedeutet unveraendert Werkstatt."""
    datei = Path(ablage_zustand.pfad(RECHNER_DATEI))
    if not datei.exists():
        return 'werkstatt'
    roh = _bytes(datei)
    _json(roh, datei)  # derselbe Datei-Vertrag wie beim Laden eigener Werte
    ort = json.loads(roh).get('text_ort', 'werkstatt')
    if ort not in ('werkstatt', 'werkzeug'):
        raise WorkerFehler('Werte-Datei %s: Feld text_ort erwartet werkstatt oder werkzeug' % datei)
    return ort


def text_wurzel(bisher):
    """Nur Texte umschalten; explizite Leser-Orte und Werkstatt-Daten bleiben beim Aufrufer."""
    if text_ort() == 'werkstatt':
        return bisher
    return werkstatt_pruefen(Path(__file__).resolve().parents[1])


def lesen(rel, wurzel=None):
    """rel zaehlt ab docs/worker; bytegetreue UTF-8-Dekodierung ohne newline-Umsetzung."""
    rel = str(rel)
    win = PureWindowsPath(rel)
    if not rel or Path(rel).is_absolute() or win.anchor or '..' in win.parts or '..' in Path(rel).parts:
        raise WorkerFehler('Worker-Pfad muss relativ ohne .. sein: %s' % rel)
    root = werkstatt_pruefen(text_wurzel(werkstatt_wurzel()) if wurzel is None else wurzel)
    basis = (root / 'docs/worker').resolve()
    datei = basis / rel
    if not datei.resolve().is_relative_to(basis):
        raise WorkerFehler('Worker-Pfad verlaesst docs/worker: %s' % rel)
    try:
        text = _bytes(datei).decode('utf-8')
    except UnicodeError as exc:
        raise WorkerFehler('Kein UTF-8: %s' % datei) from exc
    return einsetzen(text, datei)


def _git(repo, *args, optional=False):
    from start_hilfe import verborgen_kwargs
    try:
        p = subprocess.run(['git', '-C', str(repo), *args], capture_output=True,
                           stdin=subprocess.DEVNULL, env=git_umgebung(), **verborgen_kwargs())
    except OSError as exc:
        raise WorkerFehler('Git nicht lesbar: %s' % exc) from exc
    if p.returncode:
        if optional:
            return None
        raise WorkerFehler('Git in %s: %s' % (repo, p.stderr.decode('utf-8', errors='replace').strip()))
    return p.stdout


def gleichlauf(werkstatt, muster=None, werte=None, stand='origin/main'):
    """Nur Git-Index des Musters gegen Git-Stand der Werkstatt, keine Arbeitskopien."""
    muster = Path(__file__).resolve().parents[1] if muster is None else muster
    index = _git(muster, 'ls-files', '-z', '--', 'docs/worker').decode('utf-8').split('\0')
    index = [p for p in index if p]
    musterdateien = {p: _git(muster, 'show', ':' + p) for p in index}
    nicht_index = [p for p in _git(muster, 'ls-files', '--others', '--exclude-standard', '-z',
                                  '--', 'docs/worker').decode('utf-8').split('\0') if p]
    for p in nicht_index:
        print('%s: nicht im Index' % p)
    if not musterdateien:
        print('nichts verglichen: kein Muster im Git-Index')
        return 2
    liste = _git(muster, 'show', ':config/worker_werte.json')
    namen = _json(liste, 'Git-Index config/worker_werte.json')
    geladen, datei = _mit_rechnerwerten(namen, werte)
    bestand = {p for p in _git(werkstatt, 'ls-tree', '-r', '--name-only', '-z', stand,
                               '--', 'docs/worker').decode('utf-8').split('\0') if p}
    abweichung = bool(nicht_index)
    verglichen = 0
    for p, roh in sorted(musterdateien.items()):
        if p not in bestand:
            print('%s: nur im Produkt' % p)
            continue
        fertig = roh
        if b'@@{' in roh:
            try:
                text = roh.decode('utf-8')
            except UnicodeError as exc:
                raise WorkerFehler('Kein UTF-8: %s' % p) from exc
            fertig = _einsetzen(text, p, geladen, datei).encode('utf-8')
        alt = _git(werkstatt, 'show', stand + ':' + p, optional=True)
        if alt is None:
            print('%s: nicht lesbar in Werkstatt' % p)
            abweichung = True
            continue
        verglichen += 1
        if fertig != alt:
            a, b = fertig.split(b'\n'), alt.split(b'\n')
            zeile = next((i for i, (x, y) in enumerate(zip(a, b), 1) if x != y), min(len(a), len(b)) + 1)
            print('%s: Zeile %d abweichend' % (p, zeile))
            abweichung = True
    print('%d verglichen; %d noch nicht umgezogen' % (verglichen, len(bestand - set(musterdateien))))
    if not verglichen:
        print('nichts verglichen: keine gemeinsame Datei')
        return 2
    return 1 if abweichung else 0


def _werte_validieren(namen, eigene, datei):
    """Validierung der gleichen Formen fuer Git-Index und Dateien."""
    for n, e in namen.items():
        if (not NAME.fullmatch(n) or not isinstance(e, dict) or not isinstance(e.get('zweck'), str)
                or 'vorgabe' not in e or (e['vorgabe'] is not None and not _einzeilig(e['vorgabe']))):
            raise WorkerFehler('Ungueltige Namensliste: %s' % n)
    unbekannt = sorted(set(eigene) - set(namen))
    if unbekannt:
        raise WorkerFehler('Unbekannte Namen in %s: %s' % (datei, ', '.join(unbekannt)))
    for n, w in eigene.items():
        if not _einzeilig(w):
            raise WorkerFehler('Wert %s in %s muss einzeiliger Text ohne @@{ sein' % (n, datei))
    return {n: eigene.get(n, e['vorgabe']) for n, e in namen.items()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='befehl', required=True)
    aus = sub.add_parser('ausgeben')
    aus.add_argument('rel')
    aus.add_argument('--wurzel')
    aus.add_argument('--ziel')
    gl = sub.add_parser('gleichlauf')
    gl.add_argument('--werkstatt', required=True)
    gl.add_argument('--muster')
    gl.add_argument('--werte')
    gl.add_argument('--stand', default='origin/main')
    a = ap.parse_args(argv)
    try:
        if a.befehl == 'gleichlauf':
            return gleichlauf(a.werkstatt, a.muster, a.werte, a.stand)
        fertig = lesen(a.rel, a.wurzel).encode('utf-8')
        if a.ziel:
            Path(a.ziel).write_bytes(fertig)
        else:
            if os.name == 'nt':
                import msvcrt
                msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
            sys.stdout.buffer.write(fertig)
        return 0
    except (WorkerFehler, OSError, UnicodeError) as exc:
        print('FEHLER: %s' % exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
