#!/usr/bin/env python3
"""Startmessung (W8, Ticket #1864): zaehlt neu gestartete Prozesse in einem Zeitfenster.

Zweck: Starts je Programmname, bereinigte Kommandozeile, Programmpfad und Elternkette
erfassen, ohne Administratorrechte (psutil-Abfrage alle --schritt Sekunden; Methode der
Messung 2 aus W8). Nur lesend: es werden keine Prozesse
beendet oder veraendert; ein per `--` angegebener Befehl wird nur gestartet und
abgewartet. Prozesse, die kuerzer leben als der Abtastschritt, koennen fehlen
(Untergrenze der Zahlen).
Gespeichert wird von einer Kommandozeile (argv, cmd, chain, befehl) nur: das Programm;
hoechstens zwei Woerter (einfache Unterbefehle bis 32 Zeichen oder ein Skript-Pfad, nach dem
keines mehr folgt) bis zum ersten Schalter oder unbekannten Teil; der Modulname nach
`python -m`; Schalter-Namen (Wert nach = oder : als ***; bei einem Bindestrich nur die ersten
zwei Zeichen). Alles andere wird ***. Der Programmpfad (exe) bleibt unveraendert.
Bewusst bleibende Grenze: Ein Geheimnis im Programmpfad selbst oder als eines der ersten zwei
Woerter bleibt lesbar.

Aufrufe:
  python kurzlebig_messen.py --dauer 600 --aus ergebnis.json
  python kurzlebig_messen.py --aus e.json -- python -m pytest tests/x.py   (misst bis Befehlsende)
Optionen: --dauer S (Hoechstdauer; ohne Befehl Pflicht, mit Befehl 0 = bis Befehlsende),
--schritt S (Abtastung, Standard 0.5), --cwd ORDNER (fuer den Befehl).

Dauer-Modus (GL-4b, Ticket #2682): `--prom-datei PFAD` schreibt die CPU-Zeit kurzlebiger
Prozesse laufend als Prometheus-Zaehler in eine Textfile-Datei (windows_exporter-
Textfile-Collector). `--dauer 0` = unbegrenzt. Je Durchlauf werden nur PID-Liste, create_time und, solange ein
Prozess juenger als die Kurz-Grenze ist, Name und cpu_times gelesen (Klasse Leser; ein Voll-
scan mit cpu_times kostete ~10 s CPU je Durchlauf) (keine Kommandozeile, kein Pfad, keine Elternkette: Eigenlast). Ein
Prozess gilt als beendet, sobald er in einem Durchlauf fehlt; zaehlt er unter
`--kurz-grenze` Lebensdauer (letzte Sichtung minus create_time), wird seine zuletzt gesehene
CPU-Zeit (user+system) addiert:
  ks_kurzlebig_cpu_seconds_total{name}, ks_kurzlebig_starts_total{name},
  ks_kurzlebig_eigen_cpu_seconds_total, ks_kurzlebig_letzter_lauf_timestamp_seconds.
Aufruf (Beispiel):
  python kurzlebig_messen.py --prom-datei <Textfile-Ordner>/ks_kurzlebig.prom --dauer 0 --schritt 2
Haelt ein Leser (windows_exporter) die Zieldatei offen, scheitert das Ersetzen mit
PermissionError: Meldung auf stderr, der Lauf geht weiter, der naechste Schreibtakt versucht
es neu (nachgestellt 2026-12-30). Jeder andere Fehler wirft.
Neue Standardwerte (Wert · Quelle · Konsequenz):
  --kurz-grenze 15 s · Raster des windows_exporter-Scrapes (prometheus.yml.vorlage:4) ·
    laenger lebende Prozesse sieht der process-Collector ohnehin; kuerzer = hier gezaehlt.
  --max-namen 20 · Bauch (Kardinalitaets-Bremse, nicht gemessen) · die ersten 20 beobachteten
    Namen (Reihenfolge des ersten kurzlebigen Endes, nicht nach CPU) bekommen eine eigene
    Reihe, alle weiteren landen in name="andere". Ein einmal zugelassener Name bleibt, damit
    die Zaehler monoton steigen (ein Rangwechsel nach CPU wuerde Zaehler fallen lassen).
  --prom-schritt 15 s · Scrape-Raster (s. o.) · haeufigeres Schreiben wuerde nie gelesen.
  --schritt (Abfrage) behaelt den Standard 0.5 s (Messung 2); im Dauerbetrieb ist 2 s der
    empfohlene Wert (Eigenlast/erfasste CPU 0,25 gegen 0,38 bei 1 s; Messung 3 aus W8).
Grenzen: (1) Untergrenze: Prozesse, die zwischen zwei Abfragen starten und enden, fehlen;
CPU nach der letzten Sichtung fehlt. (2) Restrisiko Doppelzaehlung: ein Prozess unter
15 s, den der Exporter trotzdem einmal sah, steht in beiden Quellen. (3) Beim Start schon
laufende Prozesse werden mitgefuehrt; endet einer unter der Grenze, zaehlt er. (4) Neustart
des Skripts setzt die Zaehler auf 0 (Prometheus rate() faengt das ab).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from itertools import pairwise

import psutil

from start_hilfe import verborgen_kwargs

# Erlaubnisliste: gespeichert wird nur, was hier passt; alles andere wird ***.
UNTERBEFEHL = re.compile(r'[A-Za-z0-9_-]{1,32}')
SKRIPT = re.compile(r'(?is)(?!.*(?:://|=)).*\.(?:py|ps1|js|cmd|bat|sh)')
SCHALTER = re.compile(r'(?s)(--[A-Za-z0-9-]{0,32}|/[A-Za-z?][A-Za-z0-9_-]{0,31}|-[A-Za-z?]?)([=:].*)?')
ANGEHAENGT = re.compile(r'(?s)-[A-Za-z?].+')  # ein Bindestrich: der Rest kann ein Wert sein
MODUL = re.compile(r'[A-Za-z_][A-Za-z0-9_.]{0,63}')
PYTHON = re.compile(r'(?i)(?:.*[\\/])?py(?:thon[0-9.]*w?)?(?:\.exe)?')
HOSTSCHRITT = 15


def bereinigen(argumente):
    """Befehlszeile nach Erlaubnisliste: Programm, hoechstens zwei Unterbefehle/Skript vor dem
    ersten Schalter, Modul nach `python -m`, Schalter-Namen. Jeder andere Teil wird ***."""
    if not argumente:
        return []
    python = PYTHON.fullmatch(argumente[0]) is not None
    out, frei = [argumente[0]], 2  # noch lesbare Woerter nach dem Programm
    for davor, x in pairwise(argumente):
        schalter = SCHALTER.fullmatch(x)
        if ANGEHAENGT.fullmatch(x):
            frei = 0
            out.append(x[:2] + '***')
        elif schalter:
            frei = 0
            name, wert = schalter.groups()
            out.append(name + wert[0] + '***' if wert else name)
        elif python and davor == '-m' and MODUL.fullmatch(x):
            out.append(x)
        else:
            # Nach einem Skript oder unbekannten Teil kann jedes weitere Wort ein Wert sein.
            skript = SKRIPT.fullmatch(x)
            lesbar = frei > 0 and not x.startswith('-') and bool(skript or UNTERBEFEHL.fullmatch(x))
            out.append(x if lesbar else '***')
            frei = frei - 1 if lesbar and not skript else 0
    return [x[:300] for x in out]


def info(p):
    try:
        with p.oneshot():
            try:
                roh = p.cmdline()
            except (psutil.Error, OSError):
                roh = []
            av = bereinigen(roh)
            try:
                exe = p.exe()
            except (psutil.Error, OSError):
                exe = ''
            return dict(pid=p.pid, ppid=p.ppid(), name=p.name(), ct=p.create_time(),
                        exe=exe, cmd=' '.join(av)[:300], argv=av[:12],
                        models='models' in roh[:12])
    except (psutil.Error, OSError):
        return None


def hostprobe(t):
    c = psutil.cpu_times()
    return dict(t=t, user=c.user, system=c.system, idle=c.idle,
                interrupt=getattr(c, 'interrupt', 0), dpc=getattr(c, 'dpc', 0))


def zaehlung(neu):
    namen = Counter(n['name'] for n in neu)
    gh = Counter()
    gl = Counter()
    for n in neu:
        low = n['name'].lower()
        teile = n.get('argv', [])
        if low in ('gh.exe', 'gh'):
            gh[' '.join(t for t in teile[1:3] if not t.startswith('-')) or '(ohne)'] += 1
        if low in ('gitleaks.exe', 'gitleaks'):
            gl[n['exe'] or '(Pfad unbekannt)'] += 1
    oc = sum(1 for n in neu if n['name'].lower().startswith('opencode') and n.get('models'))
    tl = sum(1 for n in neu if n['name'].lower() in ('tasklist.exe', 'tasklist'))
    return dict(je_name=dict(namen.most_common()), gh_unterbefehle=dict(gh.most_common()),
                gitleaks_pfade=dict(gl.most_common()), opencode_models=oc, tasklist=tl)


class Leser:
    """Dauer-Modus: liest je Durchlauf [(pid, create_time, name_klein|None, cpu_s|None)].

    Eigenlast (gemessen 2026-11-19, ~1000 Prozesse, Windows): ein Durchlauf mit
    cpu_times fuer alle kostet ~10 s CPU je Durchlauf (~9 ms je Prozess). Dauer-Modus
    (Messung 3 aus W8, Probe 2): Eigenlast je Durchlauf
    ~0,63-0,73 s CPU (190,3 CPU-s / 300 Durchlaeufe bei Takt 1 s; 109,5 CPU-s / 150 bei 2 s).
    Die fruehere Zahl "~0,8 s" fuer create_time+name allein ist dort nicht belegt und entfaellt.
    Nur Prozesse juenger als die Kurz-Grenze koennen je gezaehlt werden (Lebensdauer >=
    Alter bei erster Sichtung). Deshalb: PID-Liste je Durchlauf (psutil.pids), create_time
    einmal je neuer PID, Name und cpu_times nur solange der Prozess juenger als die Grenze
    ist; danach (None, None). Grenze: PID-Wiederverwendung innerhalb eines Schritts
    bleibt unerkannt (create_time wird fuer bekannte PIDs nicht neu gelesen). Folge:
    PID-Wiederverwendung zwischen zwei Abfragen verschmilzt zwei Prozesse zu einem
    (Untergrenze). Bewusst nicht abgefangen, weil die Startzeit-Pruefung je bekannter
    PID Eigenlast kostet.
    NoSuchProcess: Prozess ist beendet, Eintrag faellt weg. AccessDenied auf einem schon
    bekannten Prozess: er lebt weiter, sein letzter lesbarer Stand (Name, CPU, create_time)
    bleibt gefuehrt und wird erst bei Verschwinden gezaehlt; war er nie lesbar, wird er nicht
    gezaehlt. Alles andere fliegt laut.
    """

    def __init__(self, kurz_grenze):
        self.grenze = kurz_grenze
        self.bekannt = {}   # pid -> [create_time|None (nicht lesbar), name|None, alt, letzter_cpu|None]

    def lies(self, jetzt):
        out = []
        neu = {}
        for pid in psutil.pids():
            e = self.bekannt.get(pid)
            try:
                if e is None:
                    ct = psutil.Process(pid).create_time()
                    e = [ct, None, jetzt - ct >= self.grenze, None]
                neu[pid] = e
                if e[0] is None:
                    continue
                if not e[2] and jetzt - e[0] >= self.grenze:
                    e[2] = True
                if e[2]:
                    out.append((pid, e[0], None, None))
                    continue
                p = psutil.Process(pid)
                if e[1] is None:
                    e[1] = os.path.basename(p.name()).lower()
                c = p.cpu_times()
                e[3] = c.user + c.system
                out.append((pid, e[0], e[1], e[3]))
            except psutil.NoSuchProcess:
                neu.pop(pid, None)
            except psutil.AccessDenied:
                if e is None:
                    neu[pid] = [None, None, True, None]   # nie lesbar: nicht zaehlen
                elif e[0] is not None and not e[2] and e[3] is not None:
                    out.append((pid, e[0], e[1], e[3]))   # lebt weiter, letzter Stand
        self.bekannt = neu
        return out


def prom_label(s):
    return s.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')


class Kurzlebig:
    """Zaehlt CPU-Zeit und Starts beendeter, kurzlebiger Prozesse (monotone Zaehler)."""

    def __init__(self, kurz_grenze=15.0, max_namen=20):
        self.kurz_grenze = kurz_grenze
        self.max_namen = max_namen
        self.lebend = {}      # (pid, create_time) -> [name, cpu, letzte_sichtung]
        self.cpu = {}         # Reihenname -> CPU-s
        self.starts = {}      # Reihenname -> Anzahl

    def _reihe(self, name):
        if name in self.cpu:
            return name
        if len([n for n in self.cpu if n != 'andere']) < self.max_namen:
            self.cpu[name] = 0.0
            self.starts[name] = 0
            return name
        self.cpu.setdefault('andere', 0.0)
        self.starts.setdefault('andere', 0)
        return 'andere'

    def schritt(self, prozesse, jetzt):
        gesehen = set()
        for pid, ct, name, cpu in prozesse:
            key = (pid, ct)
            gesehen.add(key)
            self.lebend[key] = [name, cpu, jetzt]
        for key in [k for k in self.lebend if k not in gesehen]:
            name, cpu, letzte = self.lebend.pop(key)
            # ohne CPU-Wert (als alt gefuehrt) nie zaehlen, auch wenn die Uhr zurueckspringt
            if cpu is not None and letzte - key[1] < self.kurz_grenze:
                r = self._reihe(name)
                self.cpu[r] += cpu
                self.starts[r] += 1

    def render(self, eigen_cpu_s, jetzt):
        z = ['# HELP ks_kurzlebig_cpu_seconds_total CPU-Zeit beendeter Prozesse unter der Kurz-Grenze (Untergrenze, letzte Sichtung).',
             '# TYPE ks_kurzlebig_cpu_seconds_total counter']
        z += [f'ks_kurzlebig_cpu_seconds_total{{name="{prom_label(n)}"}} {self.cpu[n]!r}' for n in sorted(self.cpu)]
        z += ['# HELP ks_kurzlebig_starts_total Anzahl beendeter Prozesse unter der Kurz-Grenze (Untergrenze).',
              '# TYPE ks_kurzlebig_starts_total counter']
        z += [f'ks_kurzlebig_starts_total{{name="{prom_label(n)}"}} {self.starts[n]}' for n in sorted(self.starts)]
        z += ['# HELP ks_kurzlebig_eigen_cpu_seconds_total Eigene Prozess-CPU des Messskripts.',
              '# TYPE ks_kurzlebig_eigen_cpu_seconds_total counter',
              f'ks_kurzlebig_eigen_cpu_seconds_total {eigen_cpu_s!r}',
              '# HELP ks_kurzlebig_letzter_lauf_timestamp_seconds Zeitpunkt des letzten Schreibens.',
              '# TYPE ks_kurzlebig_letzter_lauf_timestamp_seconds gauge',
              f'ks_kurzlebig_letzter_lauf_timestamp_seconds {jetzt!r}']
        return '\n'.join(z) + '\n'


def reste_entfernen(pfad):
    """Liegen gebliebene Zwischendateien dieser Zieldatei entfernen: nur das eigene
    mkstemp-Muster `<Zielname>.<8 Zeichen>.tmp` im selben Ordner."""
    ordner = os.path.dirname(os.path.abspath(pfad))
    muster = re.compile(re.escape(os.path.basename(pfad)) + r'\.[a-z0-9_]{8}\.tmp')
    for name in os.listdir(ordner):
        if muster.fullmatch(name):
            try:
                os.unlink(os.path.join(ordner, name))
            except PermissionError as exc:
                print('Zwischendatei noch gesperrt: %s' % exc, file=sys.stderr, flush=True)


def prom_schreiben(pfad, text):
    """Atomar schreiben (Muster scripts/testlast_erfassung.py:129-134: Staging + os.replace).

    Bewusst nicht utils.atomic_write_text: das legt eine *.prev.prom-Kopie neben die Datei,
    der Textfile-Collector wuerde sie als zweite Quelle lesen (doppelte Serien).
    Das Staging endet nicht auf .prom. False: das Ersetzen war gesperrt (PermissionError),
    die alte Datei steht noch.
    """
    ordner = os.path.dirname(os.path.abspath(pfad))
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(pfad) + '.', suffix='.tmp', dir=ordner)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.replace(tmp, pfad)
        except PermissionError as exc:
            print('Schreiben ausgesetzt, naechster Schreibtakt versucht es neu: %s' % exc,
                  file=sys.stderr, flush=True)
            try:
                os.unlink(tmp)
            except PermissionError as weg:
                print('Zwischendatei bleibt vorerst liegen: %s' % weg, file=sys.stderr, flush=True)
            return False
        reste_entfernen(pfad)
        return True
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def dauer_modus(a):
    me = psutil.Process()
    me0 = me.cpu_times()
    k = Kurzlebig(a.kurz_grenze, a.max_namen)
    leser = Leser(a.kurz_grenze)
    t0 = time.time()
    naechstes = t0 + a.prom_schritt
    geschrieben = 0

    def schreiben(jetzt):
        c = me.cpu_times()
        return prom_schreiben(a.prom_datei, k.render((c.user - me0.user) + (c.system - me0.system), jetzt))

    while True:
        now = time.time()
        if a.dauer and now - t0 >= a.dauer:
            break
        k.schritt(leser.lies(now), now)
        if now >= naechstes:
            geschrieben += schreiben(now)
            naechstes += a.prom_schritt
        dt = time.time() - now
        if dt < a.schritt:
            time.sleep(a.schritt - dt)
    geschrieben += schreiben(time.time())
    c = me.cpu_times()
    eigen = (c.user - me0.user) + (c.system - me0.system)
    print(f'dauer {time.time() - t0:.1f}s geschrieben {geschrieben} starts {sum(k.starts.values())} '
          f'cpu_s {sum(k.cpu.values()):.1f} eigen_cpu_s {eigen:.2f}')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dauer', type=float, default=None)
    ap.add_argument('--aus', default=None)
    ap.add_argument('--schritt', type=float, default=0.5)
    ap.add_argument('--cwd', default=None)
    ap.add_argument('--prom-datei', default=None)
    ap.add_argument('--kurz-grenze', type=float, default=15.0)
    ap.add_argument('--max-namen', type=int, default=20)
    ap.add_argument('--prom-schritt', type=float, default=15.0)
    ap.add_argument('befehl', nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    befehl = a.befehl[1:] if a.befehl[:1] == ['--'] else a.befehl
    if a.prom_datei:
        if befehl:
            ap.error('--prom-datei und Befehl schliessen sich aus')
        if a.dauer is None:
            ap.error('--prom-datei braucht --dauer (0 = unbegrenzt)')
        return dauer_modus(a)
    if not a.aus:
        ap.error('--aus ist Pflicht (ohne --prom-datei)')
    if not befehl and not a.dauer:
        ap.error('ohne Befehl ist --dauer Pflicht')
    dauer = a.dauer or 0.0
    me = psutil.Process()
    cache = {}
    for p in psutil.process_iter():
        i = info(p)
        if i:
            cache[(i['pid'], i['ct'])] = i
    t0 = time.time()
    new = {}
    host = [hostprobe(0)]
    next_host = t0 + HOSTSCHRITT
    me0 = me.cpu_times()
    loops = 0
    kind = None
    rc = None
    if befehl:
        # Kein eigenes Fenster (#5245); die Ausgabe des Befehls bleibt ueber die geerbten Kanaele sichtbar.
        kind = subprocess.Popen(befehl, cwd=a.cwd, stdin=0, stdout=1, stderr=2, **verborgen_kwargs())
    while True:
        now = time.time()
        if dauer and now - t0 >= dauer:
            break
        if kind is not None and kind.poll() is not None:
            rc = kind.returncode
            break
        loops += 1
        seen = set()
        for p in psutil.process_iter():
            try:
                key = (p.pid, p.create_time())
            except (psutil.Error, OSError):
                continue
            seen.add(key)
            if key not in cache:
                i = info(p)
                if not i:
                    continue
                cache[key] = i
                if key[1] >= t0 - 1:
                    new[key] = dict(i, first_seen=now - t0, last_seen=now - t0, ended=None)
            if key in new:
                new[key]['last_seen'] = time.time() - t0
        for k, n in new.items():
            if n['ended'] is None and k not in seen:
                n['ended'] = time.time() - t0
        if now >= next_host:
            host.append(hostprobe(now - t0))
            next_host += HOSTSCHRITT
        dt = time.time() - now
        if dt < a.schritt:
            time.sleep(a.schritt - dt)
    if kind is not None and rc is None and kind.poll() is None:
        print('Hoechstdauer erreicht, Befehl laeuft weiter (wird nicht beendet), PID %d' % kind.pid, file=sys.stderr)
    host.append(hostprobe(time.time() - t0))
    me1 = me.cpu_times()

    def eltern(i):
        c = [v for k, v in cache.items() if k[0] == i['ppid'] and v['ct'] <= i['ct'] + 0.01]
        return max(c, key=lambda v: v['ct']) if c else None

    res = []
    for n in new.values():
        ch, cur = [], n
        for _ in range(10):
            par = eltern(cur)
            if not par:
                break
            ch.append(dict(pid=par['pid'], name=par['name'], cmd=par['cmd']))
            cur = par
        res.append(dict(n, chain=ch))
    out = dict(dauer_s=time.time() - t0, schritt_s=a.schritt, schleifen=loops, kerne=psutil.cpu_count(),
               befehl=bereinigen(befehl), befehl_rc=rc,
               eigen_cpu_s=(me1.user - me0.user) + (me1.system - me0.system), eigen_pid=me.pid,
               zaehlung=zaehlung(res), host=host, neue_prozesse=res)
    with open(a.aus, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False)
    z = out['zaehlung']
    print('dauer %.1fs neue Prozesse %d rc=%s' % (out['dauer_s'], len(res), rc))
    print('gh:', z['gh_unterbefehle'], 'gitleaks:', z['gitleaks_pfade'], 'opencode models:', z['opencode_models'], 'tasklist:', z['tasklist'])
    return 0 if rc in (None, 0) else rc


if __name__ == '__main__':
    sys.exit(main())
