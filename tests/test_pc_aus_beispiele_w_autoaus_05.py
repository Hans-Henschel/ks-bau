"""Beispiel-Tests der Welle W-AUTOAUS-05 (Ticket #3111), geschrieben VOR dem Bau.

Ein Test je ausführbarem Beispiel zur Abnahme (Nummern wie im Bau-Auftrag, Abschnitt „Beispiele“).
Keine Beispiel-Tests (Prüfer von Hand nach dem Bau): 6 (Fenster mit Vorbelegung) und 7 (Knopf im
Fenster in der Vorwarnung); die Fenster-Anteile von 11 ebenso. Das Skript-Verhalten dahinter
(Stopp-Datei, `shutdown /a`) ist in 11, 14 und 16 getestet.

Nur Fake-Nähte: kein echter `shutdown`, kein echtes `orca`, keine echte Uhr, kein echter Schlaf.
Vertrag der neuen Nähte (siehe Bau-Auftrag, Abschnitt „Nähte-Vertrag“):
  orca_liste()                       -> geparstes `orca agent list --json` MIT Hülle {id, ok, result}
  orca_senden(sitzungs_id, betreff, text) -> None oder Fehlergrund (str)
  stopp_da()                         -> UTC-/zeitzonenbehaftetes datetime des Stopp-Zeitstempels oder None
  shutdown()                         -> Aus-Befehl (`shutdown /s /t 120`), liefert returncode/stdout/stderr
  shutdown_abbrechen()               -> `shutdown /a`, liefert returncode/stdout/stderr
Die Standard-Fälschungen scheitern bei ungeplantem Aufruf (AssertionError).
"""

from datetime import datetime, timedelta, timezone
import inspect
import re
import subprocess
import threading
from types import SimpleNamespace

import pytest

from scripts import pc_aus_wenn_fertig as pc

JETZT = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
RUNDRUF_TEXT_MUSTER = re.compile(r'spätestens um (\d\d:\d\d)')


def lokal(stunde, minute=0, tage=0):
    """Eine lokale Wanduhr-Zeit mit Zeitzone, wie `main` sie über `naehte.jetzt().astimezone()` sieht."""
    basis = JETZT.astimezone().replace(hour=stunde, minute=minute, second=0, microsecond=0)
    return basis + timedelta(days=tage)


class Welt:
    """Fake-Rechner: Uhr, Prozessliste, Orca-Liste, Sendungen, Stopp-Datei, shutdown."""

    def __init__(self, start, agenten=None, prozesse=None):
        self.t0 = start
        self.now = start
        self.lines = []
        self.calls = []            # Reihenfolge der Aufrufe: 'shutdown', 'shutdown /a'
        self.ereignisse = []       # 'send', 'shutdown', 'shutdown /a' in Reihenfolge
        self.gesendet = []         # (id, betreff, text)
        self.sende_zeiten = []
        self.aus_zeit = None
        self.abbruch_zeit = None
        self.stopp = None
        self.sleeps = []
        self.agenten = agenten     # None = ungeplanter orca-Aufruf scheitert
        self.liste_fehler = None   # Ausnahme, die orca_liste werfen soll
        self.liste_zusatz = {}     # Überschreibt truncated/hostScope
        self.prozesse_fn = prozesse if prozesse is not None else (lambda: [])
        self.prozess_fehler_ab = None   # Callable -> True: prozesse wirft
        self.tick = None           # Callable nach jedem Schlaf
        self.limit = timedelta(hours=14)
        self.limit_exc = AssertionError
        self.seam = pc.Naehte(
            marken=lambda _: [], verlaeufe=lambda _: [],
            prozesse=self._prozesse, jetzt=lambda: self.now,
            schlafen=self._sleep, shutdown=self._shutdown, ausgabe=self.lines.append,
            orca_liste=self._liste, orca_senden=self._senden, stopp_da=lambda: self.stopp,
            shutdown_abbrechen=self._abbrechen,
        )
        self._lock = threading.Lock()

    # --- Nähte -----------------------------------------------------------------------------
    def _sleep(self, sekunden):
        self.sleeps.append(sekunden)
        self.now += timedelta(seconds=sekunden)
        if self.tick:
            self.tick(self)
        if self.now - self.t0 > self.limit:
            raise self.limit_exc('Zeitgrenze des Tests überschritten')

    def _shutdown(self):
        self.calls.append('shutdown')
        self.ereignisse.append('shutdown')
        self.aus_zeit = self.now
        if getattr(self, 'beim_shutdown', None):
            self.beim_shutdown(self)
        return SimpleNamespace(returncode=0, stdout='fake ok', stderr='')

    def _abbrechen(self):
        self.calls.append('shutdown /a')
        self.ereignisse.append('shutdown /a')
        self.abbruch_zeit = self.now
        return SimpleNamespace(returncode=0, stdout='fake abgebrochen', stderr='')

    def _prozesse(self):
        if self.prozess_fehler_ab and self.prozess_fehler_ab(self):
            raise subprocess.TimeoutExpired('powershell', pc.PROZESS_TIMEOUT)
        return self.prozesse_fn()

    def _liste(self):
        if self.liste_fehler is not None:
            raise self.liste_fehler
        assert self.agenten is not None, 'Test ruft echtes orca'
        agenten = []
        for sid, state, seit, host in (self.agenten() if callable(self.agenten) else self.agenten):
            stand = (self.now - timedelta(seconds=60)) if seit is None else (self.t0 - timedelta(seconds=seit))
            agenten.append(dict(orcaSessionId=sid, state=state, hostId=host,
                                worktreeId='x::X:/w/' + sid, title=sid,
                                updatedAt=int(stand.timestamp() * 1000)))
        result = dict(agents=agenten, truncated=False,
                      hostScope=dict(hostIds=['local'], omittedHostIds=[]))
        result.update(self.liste_zusatz)
        return dict(id='fake', ok=True, result=result)

    def _senden(self, sitzungs_id, betreff, text):
        with self._lock:
            self.gesendet.append((sitzungs_id, betreff, text))
            self.sende_zeiten.append(self.now)
            self.ereignisse.append('send')
        return None

    # --- Lauf ------------------------------------------------------------------------------
    def run(self, *args):
        return pc.main(['--marken-ordner', 'fake-marken', '--projekte-ordner', 'fake-projekte', *args],
                       naehte=self.seam, plattform='win32', umgebung={})


def arbeit(token='build.py', alter=60, welt_fn=None):
    """Prozessliste mit EINEM Arbeitsprozess (hält die Ruhe-Prüfung offen)."""
    def prozesse():
        return [dict(Name='python.exe', CommandLine=f'python scripts/{token}', ProcessId=42,
                     ParentProcessId=1,
                     CreationDate=(welt_fn().now - timedelta(seconds=alter)).isoformat())]
    return prozesse


def landen_prozess(welt, bis=None, seit_s=240):
    """`ticket_sitzung.py landen` sichtbar, bis `bis` (None = hängend, nie fertig)."""
    def prozesse():
        liste = [dict(Name='python.exe', CommandLine='python scripts/build.py', ProcessId=42,
                      ParentProcessId=1, CreationDate=(welt.t0 - timedelta(hours=1)).isoformat())]
        if bis is None or welt.now < bis:
            liste.append(dict(Name='python.exe',
                              CommandLine='python scripts/ticket_sitzung.py landen 2974',
                              ProcessId=77, ParentProcessId=1,
                              CreationDate=(welt.now - timedelta(seconds=seit_s)).isoformat()))
        return liste
    return prozesse


def sitzungen(n, state='working', host='local', seit=None, ab=1):
    return [(f's{i}', state, seit, host) for i in range(ab, ab + n)]


def obergrenze_s():
    """Zugesagte Höchstdauer Frist → Aus (Soll 945 s): 15 + 90 + 60 + 600 + 60 + 120."""
    return (pc.TAKT + pc.PROZESS_TIMEOUT + 30 + pc.RUNDRUF_GESAMT + pc.HOECHST_WARTEZEIT
            + pc.PROZESS_TIMEOUT + pc.VORWARNUNG)


def sekunden(a, b):
    return (a - b).total_seconds()


# --- Beispiel 1 --------------------------------------------------------------------------------

def test_beispiel_1_frist_rundruf_wartezeit_aus():
    start = lokal(23)
    frist = lokal(2, 30, tage=1)
    w = Welt(start, agenten=sitzungen(3))
    w.prozesse_fn = arbeit(welt_fn=lambda: w)
    assert w.run('--spaetestens', '02:30') == 0
    assert w.calls == ['shutdown']
    assert sorted(g[0] for g in w.gesendet) == ['s1', 's2', 's3']
    assert all(g[1] == pc.RUNDRUF_BETREFF == 'PC-AUS-RUNDRUF' for g in w.gesendet)
    assert all(RUNDRUF_TEXT_MUSTER.search(g[2]).group(1) == '02:46' for g in w.gesendet)
    assert w.ereignisse[-1] == 'shutdown' and set(w.ereignisse[:-1]) == {'send'}
    assert sekunden(w.aus_zeit, max(w.sende_zeiten)) >= pc.MIN_WARTEZEIT
    assert pc.MIN_WARTEZEIT <= sekunden(w.aus_zeit, frist) <= 945


# --- Beispiel 2 --------------------------------------------------------------------------------

def test_beispiel_2_schwelle_n_hangende_sitzung_haelt_nicht_wach():
    start = lokal(23)
    fertig_ab = start + timedelta(minutes=20)
    w = Welt(start)
    w.agenten = lambda: (sitzungen(5) if w.now < fertig_ab
                         else sitzungen(4, 'done') + sitzungen(1, ab=5))
    w.prozesse_fn = arbeit(welt_fn=lambda: w)
    assert w.run('--unter', '2') == 0
    assert w.calls == ['shutdown']
    assert [g[0] for g in w.gesendet] == ['s5']
    assert sekunden(w.aus_zeit, fertig_ab) >= pc.INTERVALL + pc.MIN_WARTEZEIT


# --- Beispiel 3 --------------------------------------------------------------------------------

def test_beispiel_3_ruhig_zuerst_aus_ohne_rundruf_ohne_wartezeit():
    start = lokal(23)
    w = Welt(start, agenten=sitzungen(5))
    assert w.run('--spaetestens', '06:00', '--unter', '2') == 0
    assert w.calls == ['shutdown']
    assert w.gesendet == []
    assert sekunden(w.aus_zeit, start) <= pc.INTERVALL + pc.TAKT


# --- Beispiel 4 --------------------------------------------------------------------------------

def _orca_ungueltig(w, art):
    if art == 'keine_antwort':
        w.liste_fehler = OSError('orca nicht startbar')
    elif art == 'truncated':
        w.liste_zusatz = dict(truncated=True)
    elif art == 'lokal_fehlt':
        w.liste_zusatz = dict(hostScope=dict(hostIds=['runtime:x'], omittedHostIds=[]))


@pytest.mark.parametrize('art', ['keine_antwort', 'truncated', 'lokal_fehlt'])
def test_beispiel_4_schwelle_nicht_lesbar_gilt_nicht_frist_laeuft(art):
    start = lokal(23)
    frist = start + timedelta(hours=1)
    w = Welt(start, agenten=sitzungen(1))          # 1 < 2 wäre erfüllt, wenn lesbar
    w.prozesse_fn = arbeit(welt_fn=lambda: w)
    _orca_ungueltig(w, art)
    assert w.run('--unter', '2', '--spaetestens', '00:00') == 0
    assert w.calls == ['shutdown']
    assert w.aus_zeit >= frist                      # nicht durch die Schwelle, erst durch die Frist
    assert any('nicht lesbar' in z for z in w.lines)


# --- Beispiel 5 --------------------------------------------------------------------------------

def test_beispiel_5_warten_bis_landen_endet():
    start = lokal(23)
    frist = lokal(2, 30, tage=1)
    landen_ende = frist + timedelta(minutes=7)
    w = Welt(start, agenten=sitzungen(2))
    w.prozesse_fn = landen_prozess(w, bis=landen_ende)
    assert w.run('--spaetestens', '02:30') == 0
    assert w.calls == ['shutdown']
    assert w.aus_zeit >= landen_ende
    assert sekunden(w.aus_zeit, landen_ende) <= 2 * pc.TAKT


def test_beispiel_5_landen_laeuft_ueber_die_wartezeit_hinaus():
    start = lokal(23)
    frist = lokal(2, 30, tage=1)
    w = Welt(start, agenten=sitzungen(2))
    w.prozesse_fn = landen_prozess(w, bis=None)
    assert w.run('--spaetestens', '02:30') == 0
    assert w.calls == ['shutdown']
    assert sekunden(w.aus_zeit, frist) <= obergrenze_s() - pc.VORWARNUNG
    assert any('Wartezeit abgelaufen' in z for z in w.lines)


# --- Beispiel 8 --------------------------------------------------------------------------------

def test_beispiel_8_dauer_wie_uhrzeit_trotz_vieler_sitzungen():
    start = lokal(22)
    frist = start + timedelta(hours=4)
    w = Welt(start, agenten=sitzungen(10))
    w.prozesse_fn = arbeit(welt_fn=lambda: w)
    assert w.run('--nach-minuten', '240') == 0
    assert w.calls == ['shutdown']
    assert len(w.gesendet) == 10
    assert frist <= w.aus_zeit
    assert sekunden(w.aus_zeit, frist) <= 945


# --- Beispiel 9 --------------------------------------------------------------------------------

def test_beispiel_9_fremde_umgebung_fehlt_blockiert_nichts():
    start = lokal(23)
    w = Welt(start, agenten=sitzungen(1))
    w.liste_zusatz = dict(hostScope=dict(hostIds=['local'], omittedHostIds=['runtime:razer']))
    w.prozesse_fn = arbeit(welt_fn=lambda: w)
    assert w.run('--unter', '2') == 0
    assert w.calls == ['shutdown']
    assert [g[0] for g in w.gesendet] == ['s1']
    assert sekunden(w.aus_zeit, start) <= 2 * pc.INTERVALL + obergrenze_s()


# --- Beispiel 10 -------------------------------------------------------------------------------

def test_beispiel_10_haengende_sitzung_zaehlt_nicht_mit():
    start = lokal(23)
    haengend = 3 * 3600
    w = Welt(start, agenten=sitzungen(1, seit=haengend))   # updatedAt vor 3 Stunden
    w.prozesse_fn = arbeit(welt_fn=lambda: w)
    assert w.run('--unter', '2') == 0
    assert w.calls == ['shutdown']
    assert sekunden(w.aus_zeit, start) <= 2 * pc.INTERVALL + obergrenze_s()


# --- Beispiel 11 -------------------------------------------------------------------------------

def test_beispiel_11_abbruch_vor_dem_rundruf():
    start = lokal(23, 10)
    stopp_zeit = lokal(23, 30)
    w = Welt(start, agenten=sitzungen(3))
    w.prozesse_fn = arbeit(welt_fn=lambda: w)

    def tick(welt):
        if welt.stopp is None and welt.now >= stopp_zeit:
            welt.stopp = welt.now
    w.tick = tick
    assert w.run('--spaetestens', '02:30') == 0
    assert w.calls == [] and w.gesendet == []
    assert sekunden(w.now, stopp_zeit) <= pc.TAKT + pc.PROZESS_TIMEOUT + 30     # Latenz höchstens 105 s
    assert any('abgebrochen auf Knopfdruck' in z for z in w.lines)


def test_beispiel_11_abbruch_waehrend_der_mindest_wartezeit():
    start = lokal(23)
    w = Welt(start, agenten=sitzungen(3))
    w.prozesse_fn = arbeit(welt_fn=lambda: w)
    marke = {}

    def tick(welt):
        if welt.gesendet and 'z' not in marke:
            marke['z'] = welt.now + timedelta(seconds=60)
        if 'z' in marke and welt.stopp is None and welt.now >= marke['z']:
            welt.stopp = welt.now
    w.tick = tick
    assert w.run('--spaetestens', '02:30') == 0
    assert w.calls == []                                   # kein shutdown /s, nichts zurückzunehmen
    assert len(w.gesendet) == 3
    assert sekunden(w.now, w.stopp) <= pc.TAKT + pc.PROZESS_TIMEOUT + 30
    assert any('abgebrochen auf Knopfdruck' in z for z in w.lines)


# --- Beispiel 12 -------------------------------------------------------------------------------

def test_beispiel_12_ruhiges_aus_wartet_begrenzt_auf_haengendes_landen():
    start = lokal(23)
    w = Welt(start)
    w.prozesse_fn = lambda: [dict(Name='python.exe',
                                  CommandLine='python scripts/ticket_sitzung.py landen 2974',
                                  ProcessId=77, ParentProcessId=1,
                                  CreationDate=(start - timedelta(minutes=20)).isoformat())]
    assert w.run() == 0
    assert w.calls == ['shutdown']
    assert w.gesendet == []
    ruhig_ab = start + timedelta(seconds=pc.INTERVALL)
    assert pc.HOECHST_WARTEZEIT <= sekunden(w.aus_zeit, ruhig_ab) <= pc.HOECHST_WARTEZEIT + pc.PROZESS_TIMEOUT
    assert any('Wartezeit abgelaufen' in z for z in w.lines)


# --- Beispiel 13 -------------------------------------------------------------------------------

def test_beispiel_13_prozessliste_faellt_im_warten_aus_dann_trotzdem_aus():
    start = lokal(23)
    frist = lokal(2, 30, tage=1)
    w = Welt(start, agenten=sitzungen(2))
    w.prozesse_fn = arbeit(welt_fn=lambda: w)
    w.prozess_fehler_ab = lambda welt: bool(welt.gesendet)
    assert w.run('--spaetestens', '02:30') == 0
    assert w.calls == ['shutdown']
    assert sekunden(w.aus_zeit, frist) <= obergrenze_s() - pc.VORWARNUNG
    assert any('unbekannt' in z for z in w.lines)


# --- Beispiel 14 -------------------------------------------------------------------------------

def test_beispiel_14_alte_stopp_datei_wird_ignoriert_und_nie_geloescht():
    start = lokal(23)
    w = Welt(start)
    w.stopp = start - timedelta(days=1)
    assert w.run() == 0
    assert w.calls == ['shutdown']
    assert any('alt, ignoriert' in z for z in w.lines)
    assert w.stopp == start - timedelta(days=1)           # die Naht kennt kein Löschen
    for modul in (pc,):
        quelle = inspect.getsource(modul)
        assert not re.search(r'\.unlink\(|os\.remove\(|os\.unlink\(|shutil\.rmtree\(|\.rmdir\(', quelle)


# --- Beispiel 15 -------------------------------------------------------------------------------

def test_beispiel_15_nur_ruhig_haengender_merge_haelt_wach_wie_heute():
    start = lokal(23)
    w = Welt(start)
    w.prozesse_fn = lambda: [dict(Name='python.exe', CommandLine='python scripts/welle_merge.py 1',
                                  ProcessId=55, ParentProcessId=1,
                                  CreationDate=(start - timedelta(hours=5)).isoformat())]
    w.limit = timedelta(hours=8)
    w.limit_exc = KeyboardInterrupt          # das Skript endet dann wie bei Strg+C ohne Aus
    assert w.run() == 0
    assert w.calls == [] and w.gesendet == []
    assert any('welle_merge.py' in z for z in w.lines)


# --- Beispiel 16 -------------------------------------------------------------------------------

def test_beispiel_16_stopp_direkt_nach_shutdown_nimmt_das_aus_zurueck():
    start = lokal(23)
    w = Welt(start)

    def klick_zwischendurch(welt):
        welt.stopp = welt.now                # Hans klickt, sein `shutdown /a` fand noch nichts
    w.beim_shutdown = klick_zwischendurch
    assert w.run() == 0
    assert w.calls == ['shutdown', 'shutdown /a']
    assert w.ereignisse == ['shutdown', 'shutdown /a']
    assert any('Aus zurückgenommen' in z for z in w.lines)
