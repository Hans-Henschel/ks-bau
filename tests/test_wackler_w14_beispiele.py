"""Beispiel-Tests Welle W14 (SYS-WACKLER-01, #2670): b6 messen, Beispiele 1 bis 6.

Bauplan: BAUPLAN_SYS-WACKLER-01.md, Ebene A "### W14" (Beispiele) und Ebene B "### W14"
(Bauteile 1/2, Werte, Abnahme W14-A1 bis A10). Geschrieben VOR dem Code-Bau von einem
Test-Schreiber, der nicht der Bauer ist.

Wirkweg: Die Tests rufen den echten b6-Test aus tests/test_graph_stopp.py auf. Fehler werden
ueber `graph._DUMMY` eingespielt (wie W10-Beispiel 7): Der b6-Test baut seinen Ersatztext aus
`_DUMMY` und setzt ihn am Anker `while True:\n    print` ein; die hier eingefuegten Kopfzeilen
(nach `import prozess_kennung as pk`) und Vor-Schleifen-Zeilen beruehren diesen Anker nicht.
Fehler in `unlink()` / `Popen()` entstehen so im echten Ebene-1-Prozess. Die Kappe ist nach dem
Start auf `_KAPPE_S` verkuerzt (kein erhoehter Wert, keine neue Wartezeit).

Naht fuer die Auswertung (Bauteil 2, `_spur_diagnose` im Test-Prozess): Der Plan nennt
`pk._win_handle()`, `pk._win_start_filetime()` und `pk._win_api()["k"]` mit
`WaitForSingleObject(handle, 0)`. Fuer Zustaende, die sich nicht echt erzeugen lassen
("beendet per Handle", "Nummer neu vergeben", Abfragefehler), ersetzt `_Auswertung` diese Aufrufe
NUR waehrend die Diagnose von `_warte` laeuft und NUR fuer das Kind aus `kindpid.txt`.

Rot auf dem Stand ohne W14-Bau: Spur-Datei, Spur-/Kind-/Eltern-Zeilen der Meldung fehlen.
Gruen als Absicherung bleiben: erster Meldungsteil, Datei-Zeile "fehlt; Erzeuger unbekannt/nicht
lesbar", Ausgang von Ebene 1 (beendet beziehungsweise lebt), keine zusaetzliche Wartezeit.
"""
import functools
import gc
import json
import re
import sys
import threading
import time
import warnings
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))
sys.path.insert(0, str(_REPO / "tests"))

import test_graph_stopp as graph
from _warten import warte_bis

# Fixtures der Bestandsdatei unter gleichem Namen bereitstellen (Fixture `dummy` braucht `module`).
dummy = graph.dummy
module = graph.module

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Jedes Beispiel startet den b6-Dummy mit echten Kindprozessen (Fixture dummy) und laeuft in die verkuerzte Kappe",
    zustaendig="Ticket-Sitzung #2670",
)

_ECHT = graph._ECHT
# Verkuerzte Test-Kappe fuer die Fehlerpfade (wie W10 `_GRENZE_S`; Quelle: nur Testlaufzeit).
_KAPPE_S = 6
# Ab dieser Dauer der Auswertung wird gemeldet und einmal zur Kontrolle gemessen (bisheriger Wert).
_LANGSAM_S = 2.0
_ENDE_ZEICHEN = "\u2026"  # Auslassungszeichen der Plan-Formulierung "… <n> weitere Zeilen nicht gezeigt"

# Zustandswoerter wortlich laut Plan (Bauteil 2, Zustandsvertrag).
_LEBT = "lebt (Startzeit passt)"
_BEENDET = "beendet (per Handle bestätigt)"
_WEG = "Prozess nicht mehr vorhanden; frühere Identität nicht erneut prüfbar"
_NEU = "Nummer neu vergeben (Startzeit weicht ab)"
_UNBEKANNT = "Kind-Identität unbekannt"
_ALLE_ZUSTAENDE = (_LEBT, _BEENDET, _WEG, _NEU, _UNBEKANNT)

# Kind, das nie seine Datei schreibt und auf `ende` wartet (hoechstens 90 s).
_SCHLAF = ("import sys, time, pathlib\n"
           "p = pathlib.Path(sys.argv[1]) / 'ende'\n"
           "t = time.time() + 90\n"
           "while not p.exists() and time.time() < t:\n    time.sleep(0.05)\n")


# --------------------------------------------------------------------------- Dummy-Varianten


def _unlink_fehler():
    """Entfernen des Signals `spawn` wirft (Beispiel 2): PermissionError mit winerror 32."""
    return ("_unlink = Path.unlink\n"
            "def _unlink_kaputt(self, *a, **k):\n"
            "    if self.name == 'spawn':\n"
            "        raise PermissionError(13, 'sperre-bsp2', None, 32)\n"
            "    return _unlink(self, *a, **k)\n"
            "Path.unlink = _unlink_kaputt\n")


def _popen_einsatz(modus, text="ressourcen-bsp3a", neuvergabe=False):
    """Ersetzt `subprocess.Popen` fuer Kind-Starts (Nummer >= 3); Ebenen 0 bis 2 bleiben echt.

    modus: 'fehler' (wirft OSError), 'keins' (liefert None), 'schlaf' (echtes Kind, das nie
    schreibt), 'schlaf_ohne_handle' (wie 'schlaf', das Objekt hat aber kein `_handle`).
    neuvergabe: jede Neuoeffnung des Kindes ueber die PID (`pk._win_handle(pid)`) liefert None,
    als waere die PID zwischen Start und Lesen schon weg oder neu vergeben (W14-A9)."""
    z = ("_popen = subprocess.Popen\n"
         "_kind = {'pid': None}\n"
         "class _Ohne:\n"
         "    def __init__(self, p):\n"
         "        self.pid = p.pid\n"
         "        self._p = p\n"
         "def _kaputt(args, *a, **k):\n"
         "    if int(args[3]) < 3:\n"
         "        return _popen(args, *a, **k)\n")
    if modus == "fehler":
        z += f"    raise OSError(22, {text!r}, None, 1455)\n"
    elif modus == "keins":
        z += "    return None\n"
    else:
        z += (f"    p = _popen([sys.executable, '-c', {_SCHLAF!r}, str(Path(sys.argv[1]))], "
              "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, "
              "creationflags=subprocess.CREATE_NO_WINDOW)\n"
              "    (Path(sys.argv[1]) / 'kindpid.txt').write_text(str(p.pid) + '\\n', encoding='utf-8')\n"
              "    _kind['pid'] = p.pid\n")
        z += "    return _Ohne(p)\n" if modus == "schlaf_ohne_handle" else "    return p\n"
    z += "subprocess.Popen = _kaputt\n"
    if neuvergabe:
        z += ("_wh = pk._win_handle\n"
              "def _wh_neu(pid, *a, **k):\n"
              "    if pid == _kind['pid']:\n"
              "        return None\n"
              "    return _wh(pid, *a, **k)\n"
              "pk._win_handle = _wh_neu\n")
    return z


def _dummy_text(einsatz="", vor_schleife=""):
    """`graph._DUMMY` mit Kopfzeilen nach dem Import und optionalem Block vor der Schleife.
    Der Anker des b6-Ersatztexts (`while True:\\n    print`) bleibt unveraendert enthalten."""
    anker_import = "import prozess_kennung as pk"
    anker_schleife = "while True:\n    print"
    assert graph._DUMMY.count(anker_import) == 1 and graph._DUMMY.count(anker_schleife) == 1
    text = graph._DUMMY.replace(anker_import, anker_import + "\n" + einsatz, 1)
    return text.replace(anker_schleife, vor_schleife + anker_schleife, 1)


# --------------------------------------------------------------------------- Attrappe der Auswertung


class _Auswertung:
    """Greift nur ein, solange die Diagnose von `_warte` laeuft (`an`), nur fuer das Kind aus
    `kindpid.txt` und nur im eingestellten `modus`:
    None (echt) · 'weg' (Oeffnen liefert kein Handle) · 'beendet' (Warten meldet signalisiert) ·
    'neu' (Startzeit weicht ab) · 'abfragefehler' (Startzeit-Abfrage wirft OSError)."""

    def __init__(self, pk, tmp, monkeypatch, modus=None):
        self.an = False
        self.handles = []
        self.geschlossen = []
        original_handle, original_start, original_api = pk._win_handle, pk._win_start_filetime, pk._win_api

        def kind_pid():
            try:
                return int((tmp / "kindpid.txt").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None

        def handle(pid, *args, **kwargs):
            if self.an and pid == kind_pid():
                if modus == "weg":
                    return None
                h = original_handle(pid, *args, **kwargs)
                if h:
                    self.handles.append(h)
                return h
            return original_handle(pid, *args, **kwargs)

        def start(h):
            wert = original_start(h)
            if self.an and h in self.handles:
                if modus == "neu" and wert is not None:
                    return wert + 10_000_000
                if modus == "abfragefehler":
                    raise OSError("abfrage-bsp6")
            return wert

        auswertung = self

        class _K:
            def __init__(self, echt):
                self._echt = echt

            def __getattr__(self, name):
                return getattr(self._echt, name)

            def WaitForSingleObject(self, h, ms):
                if auswertung.an and h in auswertung.handles and modus == "beendet":
                    return pk._WAIT_OBJECT_0
                return self._echt.WaitForSingleObject(h, ms)

            def CloseHandle(self, h):
                if auswertung.an and h in auswertung.handles:
                    auswertung.geschlossen.append(h)
                return self._echt.CloseHandle(h)

        def api():
            a = dict(original_api())
            a["k"] = _K(a["k"])
            return a

        monkeypatch.setattr(pk, "_win_handle", handle)
        monkeypatch.setattr(pk, "_win_start_filetime", start)
        monkeypatch.setattr(pk, "_win_api", api)


# --------------------------------------------------------------------------- Lauf-Hilfen


class _AuswertungsMitschrift:
    """Nur der auswertende Faden: Aufrufe statt fremdlastabhaengiger Frist pruefen."""

    def __init__(self):
        self.aufrufe = []
        self.warten = []
        self.stapel = []
        self.faden = threading.get_ident()
        self.an = False

    @staticmethod
    def stelle(frame):
        # Keine lokalen/privaten absoluten Pfade in der Diagnose veroeffentlichen.
        return f"{Path(frame.f_code.co_filename).name}:{frame.f_lineno} ({frame.f_code.co_name})"

    def profil(self, frame, ereignis, arg):
        if ereignis in ("call", "c_call"):
            if ereignis == "c_call":
                name = getattr(arg, "__qualname__", arg.__name__)
                modul = getattr(arg, "__module__", None)
                if modul:
                    name = f"{modul}.{name}"
                kurz = arg.__name__.lower()
                sperre = type(getattr(arg, "__self__", None))
                sperren_eintritt = (kurz == "__enter__" and sperre.__module__ in
                                   {"_thread", "_multiprocessing"})
                if (kurz in {"sleep", "acquire", "acquire_lock", "select", "poll",
                             "pause", "sigtimedwait", "sigwait", "sigwaitinfo"}
                        or kurz.startswith(("wait", "sleep")) or sperren_eintritt):
                    self.warten.append((name, self.stelle(frame)))
                stelle = self.stelle(frame)
            else:
                name = f"{frame.f_globals['__name__']}.{frame.f_code.co_qualname}"
                kurz = frame.f_code.co_name.lower()
                if kurz in {"wait", "wait_for"} or (kurz == "join" and frame.f_globals['__name__'] == "threading"):
                    self.warten.append((name, self.stelle(frame.f_back)))
                stelle = self.stelle(frame.f_back)
            self.stapel.append((name, stelle, time.perf_counter()))
        elif ereignis in ("return", "c_return", "c_exception") and self.stapel:
            name, stelle, beginn = self.stapel.pop()
            self.aufrufe.append((name, stelle, time.perf_counter() - beginn))

    def kernel(self, echt):
        mitschrift = self
        # Windows-API-Signaturen: Millisekunden-Position (0-basiert). Auch Ex-/Mehrfach-
        # Varianten erfassen; unbekannte Wait*-APIs sind keine stillen Ausnahmen.
        ms_position = {"WaitForSingleObject": 1, "WaitForSingleObjectEx": 1,
                       "WaitForMultipleObjects": 3, "WaitForMultipleObjectsEx": 3,
                       "SignalObjectAndWait": 2, "MsgWaitForMultipleObjects": 3,
                       "MsgWaitForMultipleObjectsEx": 2}

        class Kernel:
            def __getattr__(self, name):
                funktion = getattr(echt, name)
                if not callable(funktion):
                    return funktion

                def aufruf(*args, **kwargs):
                    if not mitschrift.an or threading.get_ident() != mitschrift.faden:
                        return funktion(*args, **kwargs)
                    stelle = mitschrift.stelle(sys._getframe(1))
                    bezeichnung = f"kernel32.{name}"
                    if name in ms_position:
                        ms = args[ms_position[name]]
                        bezeichnung += f"(ms={ms})"
                        if ms != 0:
                            mitschrift.warten.append((bezeichnung, stelle))
                    elif name.lower().startswith(("wait", "sleep", "msgwait")):
                        # Nur die Zahl: Argumente koennen private Inhalte tragen (oeffentliche Ausgabe).
                        bezeichnung += f"({len(args) + len(kwargs)} Argumente)"
                        mitschrift.warten.append((bezeichnung, stelle))
                    vor = time.perf_counter()
                    try:
                        return funktion(*args, **kwargs)
                    finally:
                        mitschrift.aufrufe.append((bezeichnung, stelle, time.perf_counter() - vor))

                return aufruf

        return Kernel()


def _b6_scheitern(dummy, monkeypatch, record_property, text, auswertung=None, vor_ende=None,
                  nach_start=None, kind_gestartet=False):
    """Spielt `text` als `_DUMMY` ein und ruft den echten b6-Test auf; die Kappe wird erst nach
    dem Start auf `_KAPPE_S` verkuerzt. `nach_start` laeuft, sobald die Fixture alle Handles haelt.

    Keine zusaetzliche Wartezeit (Beispiel 6, W14-A6) wird an der Auswertung selbst geprueft, nicht
    an der Gesamtdauer von `_warte`, die jede Fremdlast mitmisst: genau die zwei bisherigen
    `_warte`-Aufrufe (Start, 3.json), genau eine Auswertung ohne Schlaf-/Warte-Aufruf im eigenen
    Faden; Windows-Zustandsabfragen nur mit 0 ms. Automatische GC bleibt dabei aus, damit fremde
    Aufraeumer nicht in die Auswertung fallen. Ab Beginn kein Schlafen mehr und davor nur im
    Takt `_TAKT_S`.

    Ab `_LANGSAM_S` (2 s) laeuft die Auswertung genau einmal zur Kontrolle (sie entfaellt, wenn
    schon der erste Lauf wirft), unter denselben
    Bedingungen, mit derselben Attrappe (gleicher Zustandszweig, deren Zaehlungen danach
    zurueckgesetzt) und ohne Wirkung auf das Ergebnis; Dauer, Rechenzeit und laengste Aufrufe werden
    gemeldet. Rot ist der Test, wenn auch die Kontrolle so lange dauert (eigenes Warten tritt wieder
    auf, eine fremde Pause nicht) oder die erste Auswertung selbst `_LANGSAM_S` Rechenzeit ihres
    Fadens verbraucht (aktives Warten; eine fremde Pause verbraucht keine). Bewusste Grenzen: Warten
    unter 2 s ueber einen Weg, den die Mitschrift nicht sieht (Schleife ohne Schlafen, `with` auf
    eine gehaltene Sperre, andere WinDLL-Instanz), bleibt wie frueher unbemerkt. Ein einmaliges,
    nicht aktives Warten ueber einen solchen Weg, das im zweiten Lauf nicht wieder auftritt, wird
    nur gemeldet."""
    monkeypatch.setattr(graph, "_DUMMY", text)
    original_starten = dummy.starten
    # Vorhandener Test-Deckel (60 s), nicht die kurze Diagnose-Frist: unter Last
    # muss der vorausgesetzte Kindstart VOR Beginn dieser Frist fertig sein.
    start_deckel_s = graph._TEST_KAPPE_S

    def starten(*args, **kwargs):
        ergebnis = original_starten(*args, **kwargs)
        if nach_start is not None:
            nach_start()
        monkeypatch.setattr(graph, "_TEST_KAPPE_S", _KAPPE_S)
        return ergebnis

    dummy.starten = starten
    original_warte = graph._warte
    warte_aufrufe = []
    auswertungen_begonnen = []
    dauern = []
    rechenzeiten = []  # Rechenzeit des Fadens, nur erste Auswertung
    kontroll_dauern = []
    kontroll_fehler = []
    mitschrift = _AuswertungsMitschrift()
    takte = set()
    schlaf_ab_auswertung = []

    def schlafen(sekunden):
        if auswertungen_begonnen:
            schlaf_ab_auswertung.append(sekunden)
        else:
            takte.add(sekunden)
        time.sleep(sekunden)

    # Nur das `time` der Bestandsdatei (`_warte`, `_spur_diagnose`), nicht das globale Modul.
    monkeypatch.setattr(graph, "time", SimpleNamespace(**{**vars(time), "sleep": schlafen}))

    def gemessen(echt, ziel):
        """Ein Lauf von `echt` mit Mitschrift und ohne automatische GC; Dauer nach `ziel`."""
        gc_war_an = gc.isenabled()
        gc.disable()
        vorheriges_profil = sys.getprofile()
        original_api = dummy.pk._win_api
        mitschrift.stapel.clear()
        vor = time.perf_counter()
        try:
            with monkeypatch.context() as lokal:
                def api():
                    a = dict(original_api())
                    a["k"] = mitschrift.kernel(a["k"])
                    return a

                lokal.setattr(dummy.pk, "_win_api", api)
                mitschrift.an = True
                sys.setprofile(mitschrift.profil)
                try:
                    return echt()
                finally:
                    sys.setprofile(vorheriges_profil)
                    mitschrift.an = False
        finally:
            ziel.append(time.perf_counter() - vor)
            if gc_war_an:
                gc.enable()
            else:
                gc.disable()

    def messen(funktion, diagnose=None):
        warte_aufrufe.append(funktion)
        if kind_gestartet and len(warte_aufrufe) == 2:
            def kind_bereit():
                try:
                    text = (dummy.tmp / "kindpid.txt").read_text(encoding="utf-8")
                except FileNotFoundError:
                    return False
                # Abschlusszeichen verhindert, dass eine teilweise geschriebene
                # Nummer als vollstaendige PID gilt (Lauf 52338595047).
                return text.endswith("\n") and text[:-1].isdigit()

            warte_bis(kind_bereit, deckel_s=start_deckel_s,
                      meldung="Kindstart: vollstaendige kindpid.txt fehlt")
        if diagnose is not None:
            echt = diagnose

            def diagnose():
                auswertungen_begonnen.append(True)
                if auswertung is not None:
                    auswertung.an = True
                rechnen_vor = time.thread_time()
                try:
                    ergebnis = gemessen(echt, dauern)
                finally:
                    rechenzeiten.append(time.thread_time() - rechnen_vor)
                    if auswertung is not None:
                        auswertung.an = False
                if dauern[-1] >= _LANGSAM_S:
                    # Nur Messung (Ergebnis verworfen) mit derselben Attrappe, damit derselbe
                    # Zustandszweig laeuft; ihre Zaehlungen gelten weiter nur fuer den ersten Lauf.
                    # Ein Fehler der Kontrolle ersetzt das erste Ergebnis nicht und wird unten
                    # als Fehler gewertet.
                    if auswertung is not None:
                        stand = list(auswertung.handles), list(auswertung.geschlossen)
                        auswertung.an = True
                    try:
                        gemessen(echt, kontroll_dauern)
                    except Exception as exc:
                        # Ohne Ausnahme-Text: er kann volle Pfade tragen (oeffentliche Ausgabe).
                        nummern = [f"{feld}={getattr(exc, feld)}" for feld in ("winerror", "errno")
                                   if isinstance(getattr(exc, feld, None), int)]
                        kontroll_fehler.append(" ".join([type(exc).__name__, *nummern]))
                    finally:
                        if auswertung is not None:
                            auswertung.an = False
                            auswertung.handles[:], auswertung.geschlossen[:] = stand
                return ergebnis

        return original_warte(funktion, diagnose)

    monkeypatch.setattr(graph, "_warte", messen)
    extra = None
    try:
        # Nur der Kappen-Fehler von `_warte` ist erwartet; ein AssertionError aus Fixture oder
        # b6-Test schlaegt sichtbar durch.
        with pytest.raises(pytest.fail.Exception,
                           match=rf"\ADummy-Ereignis nach {_KAPPE_S} s nicht bereit") as exc:
            graph.test_b6_kinder_waehrend_stopp(dummy, monkeypatch, record_property)
        if vor_ende is not None:
            extra = vor_ende()
    finally:
        (dummy.tmp / "ende").touch()
    assert len(warte_aufrufe) == 2, f"zusaetzlicher _warte-Aufruf: {len(warte_aufrufe)}"
    assert len(dauern) == 1, f"genau eine Auswertung erwartet: {dauern}"
    # V7: staerkere Aufruf-Pruefung ersetzt die Uhr (Job 162320067492: 5.003 s
    # ohne belegtes Warten; Fremdpause wurde faelschlich der Auswertung zugerechnet).
    # Ab `_LANGSAM_S` entscheidet eine Kontrollmessung (keine Test-Wiederholung): Sie faengt
    # Warten ueber Wege, die die Mitschrift nicht sieht. Fuenf laengste Einzelaufrufe halten
    # die Meldung lesbar, die Warte-Pruefung erfasst ungekürzt alle Aufrufe beider Laeufe.
    meldung = ""
    if dauern[0] >= _LANGSAM_S:
        laengste = sorted(mitschrift.aufrufe, key=lambda a: a[2], reverse=True)[:5]
        # Ohne Kontrolle nur, wenn schon die erste Auswertung geworfen hat.
        kontrolle = f"{kontroll_dauern[0]:.6f} s" if kontroll_dauern else "entfaellt"
        meldung = (f"Auswertung {dauern[0]:.6f} s (Rechenzeit {rechenzeiten[0]:.6f} s), "
                   f"Kontrolle {kontrolle}; "
                   f"laengste Aufrufe (Name, Stelle, Sekunden): {laengste}")
        record_property("auswertung_langsam", meldung)
        warnings.warn(meldung, RuntimeWarning, stacklevel=2)
    assert not mitschrift.warten, f"Warte-Aufrufe in der Auswertung: {mitschrift.warten}"
    assert not kontroll_fehler, f"Kontrolle der Auswertung gescheitert: {kontroll_fehler}; {meldung}"
    assert all(d < _LANGSAM_S for d in kontroll_dauern), f"Auswertung wartet wiederholt: {meldung}"
    assert all(r < _LANGSAM_S for r in rechenzeiten), f"Auswertung wartet aktiv: {meldung}"
    assert not schlaf_ab_auswertung, f"Schlafen ab Beginn der Auswertung: {schlaf_ab_auswertung}"
    assert takte <= {graph._TAKT_S}, f"Schlafen ausserhalb des Takts: {takte}"
    assert graph._TAKT_S == 0.01
    return SimpleNamespace(text=str(exc.value), extra=extra)


def _erster_teil(lauf, tmp):
    """Der bisherige erste Meldungsteil samt Datei-Zeile (Bestand, bytegleich erwartet)."""
    return (f"Dummy-Ereignis nach {_KAPPE_S} s nicht bereit\n"
            f"{tmp / '3.json'}: fehlt; Erzeuger unbekannt/nicht lesbar")


def _zusatz(lauf, tmp):
    """Meldungstext nach der Datei-Zeile von 3.json (= Zusatz der Spur-Auswertung)."""
    marke = _erster_teil(lauf, tmp)
    assert lauf.text.startswith(marke), f"erster Meldungsteil weicht ab: {lauf.text!r}"
    return lauf.text[len(marke):]


def _spur(tmp):
    pfad = tmp / "1.spur"
    assert pfad.is_file(), "Spur-Datei 1.spur fehlt (Ebene 1 hat nichts aufgezeichnet)"
    return [z for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]


def _ebene1(dummy):
    """(Nummer, Zustand 'lebt'/'beendet') von Ebene 1 ueber das gehaltene Handle."""
    pid = json.loads((dummy.tmp / "1.json").read_text(encoding="utf-8"))["pid"]
    handle = dummy.handles[pid][0]
    wert = dummy.pk._win_api()["k"].WaitForSingleObject(handle, 0)
    return pid, {dummy.pk._WAIT_OBJECT_0: "beendet", dummy.pk._WAIT_TIMEOUT: "lebt"}[wert]


def _ebene1_beenden(dummy):
    """Gibt Ebene 1 das Ende-Signal und kehrt erst zurueck, wenn ihr Ende am Handle signalisiert ist.
    Erst nach dem Start aufrufen: vorher koennte die Fixture ihr Handle nicht mehr oeffnen."""
    pid = json.loads((dummy.tmp / "1.json").read_text(encoding="utf-8"))["pid"]
    (dummy.tmp / "ebene1_ende").touch()
    # Bestehende Kappe `_TEST_KAPPE_S` als Haengerschutz; zurueck, sobald der Prozess endet.
    wert = dummy.pk._win_api()["k"].WaitForSingleObject(dummy.handles[pid][0], graph._TEST_KAPPE_S * 1000)
    assert wert == dummy.pk._WAIT_OBJECT_0, f"Ebene 1 endet nicht auf das Signal (Warteergebnis {wert})"


def _kind_pid(tmp):
    return int((tmp / "kindpid.txt").read_text(encoding="utf-8"))


# Wortlaut der gestarteten Nummer laut Plan W14 (Bauteil 1/2, Beispiele 1 und 4).
_GESTARTET = "gestartete Nummer {n} (Starter oder Kind, Zuordnung offen)"
_GESTARTET_MUSTER = r"gestartete Nummer (\d+) \(Starter oder Kind, Zuordnung offen\)"


# --------------------------------------------------------------------------- Beispiel 1


@_ECHT
def test_beispiel_1_normalablauf_vier_spurzeilen_je_signal(dummy, monkeypatch, record_property):
    """Faengt fehlende oder unvollstaendige Spur im Normalablauf und eine falsche Zuordnung der
    gestarteten Nummer zur Kind-Nummer (W14-A1): gleich ODER Elternprozess der Kind-Nummer, mit
    Basis- und venv-Python gleich. Faengt nicht den bekannten b6-Rundenfehler unter lokalem venv
    (`assert 2 >= 3`, Park W16): b6 wird aufgerufen, sein Ergebnis getrennt festgehalten, Spur und
    Kind-Dateien werden danach gelesen und ausgewertet, der b6-Ausgang wird am Ende unveraendert
    weitergegeben (mit Basis-Python und im CI-Lauf gruen)."""
    # Elternprozess der Kind-Nummer, solange das Kind lebt (`festhalten` ruft b6 je Kind sofort nach
    # dessen Datei auf; das Eltern-Feld der Prozessliste bleibt auch nach dem Ende des Elternprozesses).
    eltern_von = {}
    original_festhalten = dummy.festhalten

    def festhalten(pid, *args, **kwargs):
        eltern_von[pid] = dummy.pk._win_eltern_pid(pid)
        return original_festhalten(pid, *args, **kwargs)

    monkeypatch.setattr(dummy, "festhalten", festhalten)
    b6_ergebnis = None
    try:
        graph.test_b6_kinder_waehrend_stopp(dummy, monkeypatch, record_property)
    except (Exception, pytest.fail.Exception) as exc:  # getrennt festhalten, am Ende unveraendert weitergeben
        b6_ergebnis = exc
    try:
        _beispiel_1_auswerten(dummy, eltern_von)
    except AssertionError as exc:
        if b6_ergebnis is not None:
            raise AssertionError(f"{exc} (b6-Ausgang davor: {type(b6_ergebnis).__name__}: {b6_ergebnis})") from b6_ergebnis
        raise
    if b6_ergebnis is not None:
        raise b6_ergebnis


def _beispiel_1_auswerten(dummy, eltern_von):
    # Absicherung: Zahl und Reihenfolge der Kind-Starts wie bisher, keine neue Wartezeit/Kappe.
    kinder = [json.loads((dummy.tmp / f"{n}.json").read_text(encoding="utf-8"))["pid"] for n in (3, 4)]
    assert len(set(kinder)) == 2 and not (dummy.tmp / "5.json").exists()
    assert graph._TEST_KAPPE_S == 60 and graph._TAKT_S == 0.01

    zeilen = _spur(dummy.tmp)
    assert len(zeilen) == 8, f"je Signal vier Zeilen, zwei Signale: {zeilen}"
    zeiten = []
    for signal, pid in enumerate(kinder):
        gruppe = zeilen[4 * signal:4 * signal + 4]
        for zeile, wort in zip(gruppe, ("gesehen", "entfernt", "angefordert", "gestartet")):
            assert wort in zeile, f"Signal {signal + 1}: '{wort}' fehlt in {zeile!r}"
        treffer = re.search(_GESTARTET_MUSTER, gruppe[3])
        assert treffer, f"'{_GESTARTET.format(n='<n>')}' fehlt in {gruppe[3]!r}"
        gestartet = int(treffer.group(1))
        # Zuordnung nur im Test: nicht Gleichheit verlangt, sondern gleich ODER Elternprozess (venv-Starter).
        assert gestartet == pid or gestartet == eltern_von.get(pid), (
            f"gestartete Nummer {gestartet} ist weder Kind-Nummer {pid} noch deren Elternprozess "
            f"{eltern_von.get(pid)}: {gruppe[3]!r}")
        assert re.search(r"\b\d{17,19}\b", gruppe[3]), f"rohe Start-FILETIME fehlt in {gruppe[3]!r}"
        for zeile in gruppe:
            treffer = re.match(r"(\d+\.\d{3})\b", zeile)
            assert treffer, f"Zeitstempel (time.time(), 3 Nachkommastellen) fehlt: {zeile!r}"
            zeiten.append(float(treffer.group(1)))
    assert zeiten == sorted(zeiten)


# --------------------------------------------------------------------------- Beispiel 2


@_ECHT
def test_beispiel_2_unlink_fehler_in_spur(dummy, monkeypatch, record_property):
    """Faengt fehlende Fehleraufzeichnung beim Entfernen und geaendertes Fehlverhalten von Ebene 1 (W14-A2)."""
    lauf = _b6_scheitern(dummy, monkeypatch, record_property, _dummy_text(einsatz=_unlink_fehler()),
                         vor_ende=lambda: _ebene1(dummy))
    # Absicherung: Ebene 1 endet wie bisher an dem Fehler; Datei-Zeile und erster Teil unveraendert.
    assert lauf.extra[1] == "beendet", "Ebene 1 muss an der Ausnahme enden (kein Weiterlaufen)"
    assert not (dummy.tmp / "3.json").exists()
    zusatz = _zusatz(lauf, dummy.tmp)
    # Spur: Schritt "entfernen" mit Fehlerart, Text und winerror, genau einmal (keine Wiederholung).
    fehlerzeilen = [z for z in _spur(dummy.tmp) if "entfernen" in z]
    assert len(fehlerzeilen) == 1, f"Schritt 'entfernen' genau einmal erwartet: {fehlerzeilen}"
    assert "PermissionError" in fehlerzeilen[0] and "sperre-bsp2" in fehlerzeilen[0]
    assert "32" in fehlerzeilen[0], "winerror 32 fehlt in der Spur"
    assert not any("angefordert" in z or "gestartet" in z for z in _spur(dummy.tmp)), "Ebene 1 lief weiter"
    # Meldung: Schritt und Fehlertext.
    assert "entfernen" in zusatz and "sperre-bsp2" in zusatz and "PermissionError" in zusatz


# --------------------------------------------------------------------------- Beispiel 3


@_ECHT
def test_beispiel_3_popen_fehler_oder_kein_objekt_in_spur(dummy, monkeypatch, record_property):
    """Faengt fehlende Aufzeichnung beim Kindstart (Fehler wie 'kein Objekt') und geaendertes Fehlverhalten (W14-A3)."""
    lauf = _b6_scheitern(dummy, monkeypatch, record_property, _dummy_text(einsatz=_popen_einsatz("fehler")),
                         vor_ende=lambda: _ebene1(dummy))
    assert lauf.extra[1] == "beendet", "bei einem Fehler endet Ebene 1 wie bisher"
    zusatz = _zusatz(lauf, dummy.tmp)
    zeilen = [z for z in _spur(dummy.tmp) if "Kind starten" in z]
    assert len(zeilen) == 1, f"Schritt 'Kind starten' genau einmal erwartet: {zeilen}"
    assert "OSError" in zeilen[0] and "ressourcen-bsp3a" in zeilen[0] and "1455" in zeilen[0]
    # die Test-Meldung gibt den Spur-Eintrag wieder
    assert "Kind starten" in zusatz and "OSError" in zusatz and "ressourcen-bsp3a" in zusatz


@_ECHT
def test_beispiel_3_popen_liefert_kein_objekt_in_spur(dummy, monkeypatch, record_property):
    """Zweite Variante von Beispiel 3: kein Prozess-Objekt; Ebene 1 laeuft wie bisher weiter."""
    lauf = _b6_scheitern(dummy, monkeypatch, record_property, _dummy_text(einsatz=_popen_einsatz("keins")),
                         vor_ende=lambda: _ebene1(dummy))
    assert lauf.extra[1] == "lebt", "bei 'kein Objekt' laeuft Ebene 1 wie bisher weiter"
    zusatz = _zusatz(lauf, dummy.tmp)
    zeilen = [z for z in _spur(dummy.tmp) if "Kind starten" in z]
    assert len(zeilen) == 1 and "kein Prozess-Objekt, keine Kind-Nummer" in zeilen[0], zeilen
    assert "Kind starten" in zusatz and "kein Prozess-Objekt, keine Kind-Nummer" in zusatz


# --------------------------------------------------------------------------- Beispiel 4


@_ECHT
@pytest.mark.parametrize("fall,erwartet,modus,popen", [
    ("lebt", _LEBT, None, "schlaf"),
    ("beendet_per_handle", _BEENDET, "beendet", "schlaf"),
    ("prozess_nicht_mehr_vorhanden", _WEG, "weg", "schlaf"),
    ("nummer_neu_vergeben", _NEU, "neu", "schlaf"),
    ("identitaet_unbekannt", _UNBEKANNT, None, "schlaf_ohne_handle"),
])
def test_beispiel_4_kindzustand_fuenf_faelle(dummy, monkeypatch, record_property, fall, erwartet, modus, popen):
    """Faengt falsche Zustandszuordnung des Kindes (genau einer von fuenf Zustaenden, nie 'beendet' ohne
    gehaltenen Griff, nie 'lebt' ohne Identitaet) und ein als Erzeuger ausgegebenes Kind (W14-A4)."""
    attrappe = _Auswertung(dummy.pk, dummy.tmp, monkeypatch, modus)
    lauf = _b6_scheitern(dummy, monkeypatch, record_property, _dummy_text(einsatz=_popen_einsatz(popen)),
                         auswertung=attrappe, kind_gestartet=True)
    kind = _kind_pid(dummy.tmp)
    zusatz = _zusatz(lauf, dummy.tmp)  # Absicherung: Datei-Zeile behaelt den bisherigen Wortlaut
    assert not (dummy.tmp / "3.json").exists()
    # Gestartete Nummer getrennt von der fehlenden Datei, ausdruecklich "Starter oder Kind, Zuordnung
    # offen"; genau ein Zustand, und er gilt nur fuer diese Nummer, nicht als Kind-Zustand.
    zustandszeile = re.search(rf"gestartete Nummer {kind} \(Starter oder Kind, Zuordnung offen\): ([^\n]*)", zusatz)
    assert zustandszeile, f"'{_GESTARTET.format(n=kind)}: <Zustand>' fehlt im Zusatz: {zusatz!r}"
    assert erwartet in zustandszeile.group(1), f"Zustand '{erwartet}' fehlt in {zustandszeile.group(0)!r}"
    assert "Kind PID" not in zusatz, f"Zustand als Kind-Zustand ausgegeben: {zusatz!r}"
    genannt = [z for z in _ALLE_ZUSTAENDE if z in zusatz]
    assert genannt == [erwartet], f"genau ein Zustand '{erwartet}' erwartet, genannt: {genannt}"
    # Das Kind ist nie belegter Erzeuger der Datei; keine Pfade <n>.json im Zusatz.
    assert "Erzeuger lebt" not in lauf.text and "Erzeuger beendet" not in lauf.text
    assert not re.search(r"\d\.json", zusatz), f"Pfad <n>.json im Zusatztext: {zusatz!r}"
    if fall == "identitaet_unbekannt":
        assert _LEBT not in lauf.text, "ohne Startzeit nie 'lebt'"


@_ECHT
def test_beispiel_4_neuvergabe_startzeit_aus_eigenem_handle(dummy, monkeypatch, record_property):
    """W14-A9: die Spur-Startzeit gehoert zum gestarteten Prozess (Handle des eigenen Popen-Objekts),
    nicht zu einer Neuoeffnung ueber die PID, die bei Neuvergabe den Nachfolger lesen wuerde."""
    attrappe = _Auswertung(dummy.pk, dummy.tmp, monkeypatch, None)

    def echte_startzeit():
        h = dummy.pk._win_handle(_kind_pid(dummy.tmp))
        assert h, "lebendes Kind nicht oeffenbar"
        try:
            return dummy.pk._win_start_filetime(h)
        finally:
            dummy.pk._win_api()["k"].CloseHandle(h)

    lauf = _b6_scheitern(dummy, monkeypatch, record_property,
                         _dummy_text(einsatz=_popen_einsatz("schlaf", neuvergabe=True)),
                         auswertung=attrappe, vor_ende=echte_startzeit, kind_gestartet=True)
    spur = "\n".join(_spur(dummy.tmp))
    assert str(lauf.extra) in spur, "Spur-Startzeit stammt nicht aus dem Handle des eigenen Objekts"
    zusatz = _zusatz(lauf, dummy.tmp)
    assert [z for z in _ALLE_ZUSTAENDE if z in zusatz] == [_LEBT]


# --------------------------------------------------------------------------- Beispiel 5


@_ECHT
@pytest.mark.parametrize("fall,vor_schleife,zustand", [
    ("ebene1_beendet", "if ebene == 1:\n    sys.exit(0)\n", "beendet"),
    ("ebene1_reagiert_nie", "if ebene == 1:\n    while True:\n        time.sleep(0.1)\n", "lebt"),
])
def test_beispiel_5_signal_unverbraucht_spur_leer(dummy, monkeypatch, record_property, fall, vor_schleife, zustand):
    """Faengt fehlende Eltern-/Signal-Meldung bei unverbrauchtem Signal und leerer Spur (W14-A5)."""
    (dummy.tmp / "1.spur").write_text("", encoding="utf-8")  # leere Spur (Ebene 1 zeichnet nichts auf)
    nach_start = None
    if zustand == "beendet":
        # Ende erst auf Signal des Tests, nachdem die Fixture das Handle haelt: ein sofortiges
        # `sys.exit(0)` kann dem Festhalten zuvorkommen (KeyError in `_ebene1`).
        assert vor_schleife.count("    sys.exit(0)") == 1
        vor_schleife = vor_schleife.replace(
            "    sys.exit(0)",
            "    while not (ordner / 'ebene1_ende').exists():\n        time.sleep(0.01)\n    sys.exit(0)")
        nach_start = functools.partial(_ebene1_beenden, dummy)
    lauf = _b6_scheitern(dummy, monkeypatch, record_property, _dummy_text(vor_schleife=vor_schleife),
                         vor_ende=lambda: _ebene1(dummy), nach_start=nach_start)
    pid, tatsaechlich = lauf.extra
    assert tatsaechlich == zustand, f"Dummy-Variante {fall} verhaelt sich nicht wie angenommen"
    zusatz = _zusatz(lauf, dummy.tmp)
    assert "Signal-Datei noch vorhanden" in zusatz
    assert (dummy.tmp / "spawn").exists()
    assert re.search(rf"Eltern-Programm Ebene 1 PID {pid}: {zustand}", zusatz), zusatz
    assert "Spur leer: Ebene 1 hat nichts aufgezeichnet" in zusatz
    # Zustand des Eltern-Programms, nicht Erzeuger der Datei.
    assert "Erzeuger" not in zusatz and "Erzeuger lebt" not in lauf.text and "Erzeuger beendet" not in lauf.text


# --------------------------------------------------------------------------- Beispiel 6


@_ECHT
def test_beispiel_6_auswertung_scheitert_ohne_absturz(dummy, monkeypatch, record_property):
    """Spur nicht lesbar (1.spur ist ein Ordner): Fehlerart und Text stehen in der Meldung, erster Teil
    unveraendert, kein Absturz der Auswertung (W14-A6)."""
    (dummy.tmp / "1.spur").mkdir()
    lauf = _b6_scheitern(dummy, monkeypatch, record_property, _dummy_text(einsatz=_popen_einsatz("keins")))
    zusatz = _zusatz(lauf, dummy.tmp)  # erster Meldungsteil bytegleich zum Bestand
    assert "Diagnose nicht lesbar" not in lauf.text, "die Auswertung selbst ist abgestuerzt"
    assert re.search(r"nicht lesbar \((PermissionError|IsADirectoryError|OSError)\b", zusatz), zusatz
    assert "1.spur" in zusatz


@_ECHT
def test_beispiel_6_kind_nummer_nicht_abfragbar(dummy, monkeypatch, record_property):
    """Abfrage der Kind-Startzeit scheitert: Fehlerart und Text stehen in der Meldung, das Handle wird genau
    einmal geschlossen, kein Absturz (W14-A6)."""
    attrappe = _Auswertung(dummy.pk, dummy.tmp, monkeypatch, "abfragefehler")
    lauf = _b6_scheitern(dummy, monkeypatch, record_property, _dummy_text(einsatz=_popen_einsatz("schlaf")),
                         auswertung=attrappe, kind_gestartet=True)
    zusatz = _zusatz(lauf, dummy.tmp)
    assert "Diagnose nicht lesbar" not in lauf.text, "die Auswertung selbst ist abgestuerzt"
    assert "OSError" in zusatz and "abfrage-bsp6" in zusatz, zusatz
    assert "nicht lesbar" in zusatz or "nicht abfragbar" in zusatz
    assert _LEBT not in zusatz and _BEENDET not in zusatz, "bei Abfragefehler kein Zustandsurteil"
    assert len(attrappe.handles) == 1 and len(attrappe.geschlossen) == 1, (
        f"Handle genau einmal schliessen: geoeffnet {attrappe.handles}, geschlossen {attrappe.geschlossen}")


@_ECHT
def test_beispiel_6_lange_spur_nennt_zahl_nicht_gezeigter_zeilen(dummy, monkeypatch, record_property):
    """Spur laenger als die Anzeigegrenze 20: die Zahl nicht gezeigter Zeilen steht in der Meldung (W14-A6)."""
    vorlauf = "".join(f"0.{i:03d} 1 Vorlauf {i}\n" for i in range(27))
    (dummy.tmp / "1.spur").write_text(vorlauf, encoding="utf-8")
    lauf = _b6_scheitern(dummy, monkeypatch, record_property, _dummy_text(einsatz=_popen_einsatz("keins")),
                         vor_ende=lambda: len(_spur(dummy.tmp)))
    gesamt = lauf.extra
    assert gesamt > 20
    zusatz = _zusatz(lauf, dummy.tmp)
    assert "Diagnose nicht lesbar" not in lauf.text
    assert f"{_ENDE_ZEICHEN} {gesamt - 20} weitere Zeilen nicht gezeigt" in zusatz, zusatz
