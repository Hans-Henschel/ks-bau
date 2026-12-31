#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pruefer_rotation.py — Rangfolge + Reihum-Vermerk fuer die Pruefer-Auswahl.

Bauplan W-NEU-ADAPTER-ESKALATION-1, Welle W5 (S5.3 + S5.3b). Zwei Aufgaben,
bewusst in EINEM Modul, weil sie nur gemeinsam einen Sinn ergeben:

  * `sortiere`  — S5.3 / SYS-MODELLKARTE-01 W2: die von Hand gepflegte
                  Kategorien-Liste SORTIERT, sie schliesst nichts aus. Aktive vor
                  abgestellten, hoehere Kategorie vor niedrigerer, bei Pruefern
                  Pruef-/Audit-Modelle weich nach vorn. Die alten Mess-Felder
                  bleiben nur noch als Beleg am Eintrag, nicht mehr im Schluessel.
                  (Hans-Leitsatz 2026-08-06: "Alle Modelle werden einbezogen.")
  * `reihum`    — S5.3b: wer zuletzt gezogen wurde, rueckt ans ENDE der GESAMTEN
                  zugelassenen Menge. Ohne diesen Schritt waere die Zusage
                  "verteilt die Last ueber Laeufe hinweg" leer: eine bloss
                  sortierte Liste zieht bei unveraenderten Daten immer dasselbe
                  Spitzenpaar, und genau das ist der belegte Anlass der
                  Initiative (B11, `sol`-Kontingent regelmaessig vorzeitig leer).

WARUM NICHT INNERHALB DES RANGS ROTIEREN (Plan-Gegencheck Runde 5, A-Blocker):
Die erste Formulierung "reihum INNERHALB gleichrangiger Kandidaten" war
wirkungslos — die Sortierung unterscheidet Note und Stufe, ein alleiniger
Spitzenreiter waere damit DAUERHAFT vorn geblieben. Deshalb: ans Ende der ganzen
Menge. Die Hand-Kategorie bleibt die Ordnung fuer alle uebrigen; sie entscheidet, WER
ALS NAECHSTES drankommt, nicht OB jemand drankommt.

AUSDRUECKLICH NICHT ZUFALL: ein Wuerfel verteilt zwar auch, macht aber zwei
Laeufe nicht mehr vergleichbar und die Fehlersuche unmoeglich.

WO DER VERMERK LIEGT (S5.3b, Plan-Gegencheck Runde 5, Folgepunkt):
An einem NICHT VERSIONIERTEN Laufzeit-Ort ausserhalb jedes Arbeitsbaums —
`%LOCALAPPDATA%/ks-bau/` (Windows) bzw. `~/.cache/ks-bau/` (sonst), umstellbar
ueber die Umgebungsvariable `KS_PRUEFER_ROTATION`.
  * NICHT in einem versionierten Projektordner — Laufzeit-Schreibungen dort
    verschmutzen jeden Arbeitsbaum und kollidieren bei parallelen
    Pruefungen.
  * NICHT `_runtime/` — dieser Wegwerf-Ort (frueher `plan/_runtime/`) ist
    zwar von `.gitignore` gedeckt, gehoert aber je Arbeitsbaum und Lauf; ein
    gemeinsamer Vermerk dort waere ein Leck zwischen sechs Arbeitsbaeumen.
  * EINE Datei fuer die ganze Maschine, nicht eine je Worktree: das Kontingent
    haengt am ANBIETER-KONTO und wird von allen Sets gemeinsam verbraucht. Ein
    Vermerk je Arbeitsbaum wuerde sechsmal dasselbe Spitzenpaar ziehen.

WERT + KONSEQUENZ (P0 "keine stillen Limits"): je Native-Schluessel EIN Eintrag,
der die zuletzt gezogenen Pruefer nennt. Geht die Datei verloren oder ist sie
unlesbar, faellt das Verhalten auf "nach Kategorie sortiert" zurueck — schlechter
(dasselbe Spitzenpaar), aber nie falsch. Kein Abbruch, kein stiller Ausschluss.

Das Modul haelt KEINEN Prozess-Zustand und liest keine Wertung; die
Kategorien-Liste ist ueber Argumente ersetzbar, damit Tests ohne Karten-Datei
und ohne Fremd-CLI laufen.
"""

import copy
import errno
import json
import math
import os
import sys
import tempfile
import time

#: Umgebungsvariable, die den Speicherort ueberschreibt (Test-Naht + Betrieb).
SPEICHER_ENV = "KS_PRUEFER_ROTATION"

#: Unterordner im Benutzer-Zustandsordner. Bewusst werkzeugneutral benannt —
#: der Vermerk gehoert dem Bau-System, nicht einer einzelnen CLI.
_ORDNER = "ks-bau"
_DATEI = "pruefer_rotation.json"

#: Schema-Marke: wer die Datei spaeter erweitert, erkennt an dieser Zahl, ob er
#: einen alten Stand vor sich hat. Ein unbekannter Wert => Datei wird ignoriert
#: (Rueckfall auf "nur sortiert"), nie geraten.
#:
#: 2 (SYS-KONTINGENT-SPERRE-01, 2026-08-13): zweiter Schluessel `gesperrt` neben
#: `zuletzt`. GELESEN werden BEIDE Staende â€” ein Schema-1-Vermerk aus einem
#: aelteren Lauf traegt seine `zuletzt`-Liste weiter (nur eben keine Sperren).
#: Ohne diese Ruecksicht haette die Schema-Erhoehung jeden vorhandenen
#: Reihum-Vermerk auf einen Schlag entwertet.
SCHEMA = 2
#: Staende, deren `zuletzt` weiterverwendet wird.
SCHEMA_LESBAR = (1, 2)

#: SYS-KONTINGENT-ROUTE-01 — ACHSEN-MARKER der `gesperrt`-Sektion. Getrennt von
#: `SCHEMA`, weil die Datei-STRUKTUR unveraendert bleibt (`{key:{bis,grund,beleg}}`)
#: und nur die Key-BEDEUTUNG wechselt (Hersteller-Familie -> Konto/Route). Ein
#: Schema-Bump waere zu grob: er entwertete auch die `zuletzt`-Liste (SCHEMA_LESBAR),
#: die achsen-neutral ist. FEHLT dieses Feld, stammt die `gesperrt`-Sektion aus der
#: alten FAMILIEN-Achse; ihre Keys sind Familien und werden von `lies_sperren`
#: EINMALIG verworfen (die Sektion ist ein <=24h-Beiblatt ohne bleibenden Wert),
#: statt still als Konten fehlgedeutet zu werden. Kein anderer Konsument liest
#: dieses Feld — nur `lies_sperren`/`_ablegen`.
ACHSE_KONTO = "konto"

#: Vorgabe-Dauer einer Kontingent-Sperre, wenn der Anbieter keinen Zeitpunkt
#: nennt. WERT: 3 h Â· QUELLE: **Hans-Entscheid 2026-08-13, ausdruecklich ohne
#: Messung** (⚠ BAUCH, so auch im Konzept markiert) Â· KONSEQUENZ: zu kurz =
#: ein weiterer Fehlgriff, zu lang = ein erholter Anbieter steht unnoetig hinten.
#: Weil die Sperre nur SORTIERT und nicht ausschliesst, kostet ein zu langer
#: Wert Reihenfolge, nie eine Pruefung.
SPERRE_STD_S = 3 * 3600.0
#: Wert 30 min · Quelle: groesster Abstand zwischen zwei Absagen 29 min,
#: Akten vom 17.12. und 29.12., #6187 · Konsequenz: kurz hinten anstellen,
#: als letzter Ausweg weiter waehlbar; kein Kontingent-Fenster.
BREMSE_S = 30 * 60.0
GRUND_BREMSE = "gleichzeitig_gebremst"
GRUND_GUTHABEN = "guthaben_leer"
#: Harte Obergrenze JEDER Sperre. WERT: 24 h Â· QUELLE: Hans-Entscheid 2026-08-13
#: (*"da zb Codex oft schon frueher wieder freigibt, gegen die eigene Ansage"*) Â·
#: KONSEQUENZ: eine vom Anbieter genannte laengere Frist wird gekappt â€” lieber
#: einmal zu frueh anfragen als einen Anbieter einen Tag laenger meiden.
SPERRE_MAX_S = 24 * 3600.0

# E6: Wert 1 h bzw. 24 h; Quelle: Aufloesung der belegten Anbieter-Angabe.
# ⚠ BAUCH: kleiner meldet dasselbe Fenster doppelt, groesser verdeckt eine
# Verkuerzung. Deckelt NICHT das Fenster, nur dessen Vergleichs-Genauigkeit.
FENSTER_TOLERANZ_MIN_S = 3600.0
FENSTER_TOLERANZ_TAG_S = 24 * 3600.0
# Wert 24 h; Quelle SPERRE_MAX_S/Hans-Wort 01.12.; unbekannte Fenster werden
# unabhaengig von 3-h-Wiederversuchen hoechstens einmal pro Tag gemeldet.
MELDE_ZEITRAUM_S = SPERRE_MAX_S

#: Wartezeit auf das Schreib-Schloss. 5 s ist grosszuegig fuer einen Schreibvorgang
#: von wenigen hundert Byte; laeuft sie ab, wird NICHT geschrieben und NICHT
#: abgebrochen — der Lauf verliert nur seinen Reihum-Vermerk (Konsequenz: das
#: naechste Mal wird dasselbe Paar gezogen).
SCHLOSS_TIMEOUT_S = 5.0

def schluessel(cli, model):
    """(cli, model) -> stabiler Text-Schluessel fuer den Vermerk."""
    return "%s/%s" % (str(cli or "").strip(), str(model or "").strip())


# --------------------------------------------------------------------------- #
# Speicherort + Schloss
# --------------------------------------------------------------------------- #
def speicher_pfad():
    """Pfad des Reihum-Vermerks. Legt NICHTS an — das tut erst `merke`."""
    import ablage_zustand
    gesetzt = os.environ.get(SPEICHER_ENV)
    if gesetzt:
        return ablage_zustand.pruefe_testpfad(gesetzt)
    wurzel = os.environ.get("LOCALAPPDATA")
    if not wurzel:
        # Heim = echtes Heim (POSIX: Konto-Heim, nicht ein Wegwerf-HOME,
        # #1301 PA-2); Windows unveraendert (Path.home() == expanduser("~")).
        hier = os.path.dirname(os.path.abspath(__file__))
        if hier not in sys.path:
            sys.path.insert(0, hier)
        from clean_child_env import echtes_home                # noqa: PLC0415
        wurzel = os.path.join(str(echtes_home()), ".cache")
    return ablage_zustand.pruefe_testpfad(os.path.join(wurzel, _ORDNER, _DATEI))


try:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class _OVERLAPPED(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
            ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD),
            ("hEvent", wintypes.HANDLE),
        ]

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ov_ptr = ctypes.POINTER(_OVERLAPPED)
    for _name, _args, _result in [
        ("CreateFileW", [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                         ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                         wintypes.HANDLE], wintypes.HANDLE),
        ("CreateEventW", [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL,
                          wintypes.LPCWSTR], wintypes.HANDLE),
        ("LockFileEx", [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                        wintypes.DWORD, wintypes.DWORD, _ov_ptr], wintypes.BOOL),
        ("UnlockFileEx", [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                          wintypes.DWORD, _ov_ptr], wintypes.BOOL),
        ("WaitForSingleObject", [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
        ("CancelIoEx", [wintypes.HANDLE, _ov_ptr], wintypes.BOOL),
        ("GetOverlappedResult", [wintypes.HANDLE, _ov_ptr,
                                ctypes.POINTER(wintypes.DWORD), wintypes.BOOL], wintypes.BOOL),
        ("CloseHandle", [wintypes.HANDLE], wintypes.BOOL),
    ]:
        _api = getattr(_k32, _name)
        _api.argtypes, _api.restype = _args, _result

    def _os_lock_warte(pfad, rest_sekunden):
        """Byte 0 exklusiv: OS-Warteschlange statt konkurrierender Abfragen.

        Rueckgabe besitzt Handle, Ereignis und OVERLAPPED bis zur Freigabe.
        Nach jedem Warten das IO-Ergebnis pruefen, auch bei gesetztem Ereignis.
        """
        ende = time.monotonic() + rest_sekunden
        # GENERIC_READ|WRITE, SHARE_READ|WRITE|DELETE, OPEN_ALWAYS, OVERLAPPED.
        handle = _k32.CreateFileW(pfad, 0xC0000000, 7, None, 4, 0x40000000, None)
        if handle == wintypes.HANDLE(-1).value:
            return None
        ereignis = None
        behalten = False
        try:
            ereignis = _k32.CreateEventW(None, True, False, None)
            if not ereignis:
                return None
            ov = _OVERLAPPED()
            ov.hEvent = ereignis
            ok = _k32.LockFileEx(handle, 2, 0, 1, 0, ctypes.byref(ov))
            if not ok and ctypes.get_last_error() != 997:  # ERROR_IO_PENDING
                return None
            if not ok:
                # Aufrunden auf OS-Millisekunden, keine vorzeitige Zeitgrenze.
                rest_ms = math.ceil(max(0.0, ende - time.monotonic()) * 1000)
                status = _k32.WaitForSingleObject(ereignis, rest_ms)
                if status != 0:  # nicht WAIT_OBJECT_0: abbrechen und IO abwarten
                    _k32.CancelIoEx(handle, ctypes.byref(ov))
            anzahl = wintypes.DWORD()
            # Auch ein asynchroner Fehler setzt das Ereignis. Im Abbruch-Rennen
            # bedeutet Erfolg dagegen: Sperre gehoert uns, nicht verwerfen.
            if not _k32.GetOverlappedResult(handle, ctypes.byref(ov),
                                           ctypes.byref(anzahl), True):
                return None
            behalten = True
            return handle, ereignis, ov
        finally:
            if not behalten:
                if ereignis:
                    _k32.CloseHandle(ereignis)
                _k32.CloseHandle(handle)

    def _os_lock_frei(handle):
        datei, ereignis, ov = handle
        try:
            _k32.UnlockFileEx(datei, 0, 1, 0, ctypes.byref(ov))
        finally:
            _k32.CloseHandle(ereignis)
            _k32.CloseHandle(datei)

    def _os_lock_try(fh):
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _os_unlock(fh):
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
except ImportError:                                       # Nicht-Windows
    import fcntl

    def _os_lock_try(fh):
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def _os_unlock(fh):
        try:
            fcntl.flock(fh, fcntl.LOCK_UN)
        except OSError:
            pass


class _Schloss:
    """Exklusives Schreib-Schloss auf einer Sidecar-Datei.

    Dieselbe OS-Naht wie das Schreib-Schloss des früheren Sperrtafel-Moduls — aber
    NICHT dieselbe Klasse: jene war fest an die Sperrtafel im Hauptordner
    gebunden, und die Lock-Mechanik des Bau-Systems in das Pruef-Tor zu ziehen
    waere eine Abhaengigkeit, die hier nichts zu suchen hat. Bewusste, benannte
    Wiederverwendung des IDIOMS, keine zweite Definition eines Vertrags.

    Bekommt das Schloss nicht -> `False` beim Betreten; der Aufrufer schreibt
    dann NICHT (und sagt das laut).
    """

    def __init__(self, pfad, timeout=SCHLOSS_TIMEOUT_S):
        self.path = pfad + ".lock"
        self.timeout = timeout
        self.fh = None
        self.hat = False
        self._wartend = None

    def __enter__(self):
        try:
            self.fh = open(self.path, "a+")
            if os.name == "nt":
                # tell() kann noch EOF=0 zeigen, obwohl ein Konkurrent schon
                # "L" geschrieben und Byte 0 gesperrt hat (Audit W11.3.4b).
                # Ungepuffert schreiben: bei EACCES darf kein ausstehendes "L"
                # spaeter beim seek/close erneut unter fremder Sperre landen.
                if os.fstat(self.fh.fileno()).st_size == 0:
                    try:
                        os.write(self.fh.fileno(), b"L")
                    except OSError as exc:
                        # Nur das belegte Initialisierungsrennen: Byte ist
                        # inzwischen vorhanden. Alle anderen Fehler bleiben
                        # "nicht bekommen"; danach regulaer Erstversuch/Queue.
                        if exc.errno != errno.EACCES or os.fstat(self.fh.fileno()).st_size == 0:
                            raise
            elif self.fh.tell() == 0:
                self.fh.write("L")       # msvcrt braucht mind. 1 Byte zum Sperren
                self.fh.flush()
        except OSError:
            if os.name == "nt" and self.fh is not None:
                try:
                    self.fh.close()
                except OSError:
                    pass
            self.fh = None
            return self
        ende = time.monotonic() + self.timeout
        if os.name == "nt":
            if _os_lock_try(self.fh):
                self.hat = True
                return self
            self.fh.close()
            self.fh = None
            if self.timeout > 0:
                self._wartend = _os_lock_warte(self.path, max(0.0, ende - time.monotonic()))
                self.hat = self._wartend is not None
            return self
        while not _os_lock_try(self.fh):
            if time.monotonic() >= ende:
                self.fh.close()
                self.fh = None
                return self
            time.sleep(0.05)
        self.hat = True
        return self

    def __exit__(self, *exc):
        if self._wartend is not None:
            _os_lock_frei(self._wartend)
            self._wartend = None
        if self.fh is not None:
            _os_unlock(self.fh)
            self.fh.close()
            self.fh = None
        self.hat = False
        return False


# --------------------------------------------------------------------------- #
# Lesen / Schreiben
# --------------------------------------------------------------------------- #
def lies(pfad=None):
    """{native_key: [schluessel, ...]} — leer bei jedem Ausfall.

    Fail-soft mit Absicht: ein unlesbarer oder fremder Vermerk darf keine
    Pflichtpruefung stilllegen. Die Folge ist benannt (kein Reihum, nur Wertung),
    nicht still — `waehle_pairing` meldet sie.
    """
    roh = _lies_roh(pfad)
    zuletzt = roh.get("zuletzt")
    if not isinstance(zuletzt, dict):
        return {}
    out = {}
    for key, werte in zuletzt.items():
        if isinstance(werte, list):
            out[str(key)] = [str(w) for w in werte if isinstance(w, str)]
    return out


def _lies_roh(pfad=None):
    """Der rohe Datei-Inhalt, oder `{}` bei jedem Ausfall.

    Eine Stelle fuer beide Leser (`lies` + `lies_sperren`), damit die
    Schema-Pruefung nicht zweimal im Modul steht und auseinanderdriftet.
    """
    pfad = pfad or speicher_pfad()
    try:
        with open(pfad, "r", encoding="utf-8") as fh:
            roh = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(roh, dict) or roh.get("schema") not in SCHEMA_LESBAR:
        return {}
    return roh


def lies_sperren(pfad=None, jetzt=None, auch_abgelaufene=False):
    """{konto: {"bis": float, "grund": str, "beleg": str}} â€” nur GUELTIGE.

    SYS-KONTINGENT-ROUTE-01: Der Key ist das **Konto** (die Route/Wallet =
    `model_registry.konto`), NICHT mehr die Hersteller-Familie. Die Datei-STRUKTUR
    ist unveraendert `{key:{bis,grund,beleg}}` — nur die Key-BEDEUTUNG wechselte
    von Familie auf Konto.

    Abgelaufene Zurueckstellungen werden fuer die Auswahl uebersprungen.
    `auch_abgelaufene=True` ist nur fuer Schreiber: Fenster/Meldeschluessel
    muessen ueberleben, auch wenn die 24-h-Zurueckstellung abgelaufen ist.

    Fail-soft wie `lies`: unlesbar, fremdes Schema oder kaputte Werte ->
    `{}` = "keine Sperre bekannt". Die Folge ist das heutige Verhalten
    (Reihenfolge ohne Sperr-Wissen), nie ein Abbruch und nie ein Ausschluss.

    ACHSEN-MIGRATION (SYS-KONTINGENT-ROUTE-01, code-fest gegen alte Familien-
    Sperren): Fehlt der `achse`-Marker (`ACHSE_KONTO`), stammt die `gesperrt`-
    Sektion aus der alten Familien-Achse. Ihre Keys sind Familien und duerfen
    NICHT als Konten fehlgedeutet werden (Familie `openai` != Konto `openai`).
    Sie wird deshalb EINMALIG als leer GELESEN und best-effort geleert+markiert
    (`_migriere_achse`). Die Korrektheit haengt am LESEN (Rueckgabe `{}`), nicht
    am Schreiben: scheitert die Persistenz (Aufruf unter gehaltenem Schloss,
    read-only), bleibt die Rueckgabe leer und der naechste regulaere Schreib-
    vorgang stempelt den Marker.
    """
    jetzt = time.time() if jetzt is None else float(jetzt)
    roh = _lies_roh(pfad)
    gesperrt = roh.get("gesperrt")
    if isinstance(gesperrt, dict) and gesperrt and roh.get("achse") != ACHSE_KONTO:
        # Die bisherige Migration bleibt allein beim bestehenden Datei-Leser.
        _migriere_achse(pfad)
    return sperren_auswerten(roh, jetzt=jetzt, auch_abgelaufene=auch_abgelaufene)


def sperren_auswerten(roh, jetzt=None, auch_abgelaufene=False):
    """Sperren aus einem gelesenen Stand, ohne Datei-Zugriff oder Migration.

    Alte Familien-Achsen gelten wie bei lies_sperren als leer. Deckel,
    Ablauf und optionale Schreiber-Felder haben dieselbe Auswertung.
    """
    jetzt = time.time() if jetzt is None else float(jetzt)
    gesperrt = roh.get("gesperrt")
    if not isinstance(gesperrt, dict) or roh.get("achse") != ACHSE_KONTO:
        return {}
    out = {}
    for key, wert in gesperrt.items():
        if not isinstance(wert, dict):
            continue
        try:
            bis = float(wert.get("bis"))
        except (TypeError, ValueError):
            continue
        # Nicht-endliche Werte (inf/nan) wuerden eine EWIGE Sperre bedeuten und
        # damit den Deckel aushebeln â€” dieselbe Sorgfalt wie beim Rohdaten-
        # Waechter der frueheren Wertung (`isinstance(True, int)`-Falle).
        if bis != bis or bis in (float("inf"), float("-inf")):
            continue
        if bis <= jetzt and not (auch_abgelaufene and (
                "gemeldet" in wert or "akte_gemeldet" in wert)):
            continue
        # Auch ein GESCHRIEBENER Wert wird beim Lesen gedeckelt: eine von Hand
        # oder von einer aelteren Fassung gesetzte Ueberlaenge laeuft trotzdem
        # nach spaetestens SPERRE_MAX_S aus.
        bis = min(bis, jetzt + SPERRE_MAX_S)
        out[str(key)] = {
            "bis": bis,
            "grund": str(wert.get("grund") or ""),
            "beleg": str(wert.get("beleg") or ""),
        }
        for feld in ("fenster_ende", "gemeldet", "akte_gemeldet", "akte_unterdrueckt",
                     "akte_zaehler", "akte_zeit"):
            if feld in wert:
                out[str(key)][feld] = wert[feld]
    return out


def nur_gebremste_konten(sperren):
    """Konten aus `lies_sperren`, die nur kurz gebremst, nicht leer sind."""
    return {konto for konto, eintrag in sperren.items()
            if eintrag.get("grund") == GRUND_BREMSE}


def _ordner_bereit(pfad, melder):
    ordner = os.path.dirname(pfad)
    try:
        if ordner:
            os.makedirs(ordner, exist_ok=True)
    except OSError as exc:
        melder("[pruefer-rotation] WARNUNG: Vermerk-Ordner nicht anlegbar (%s) — "
               "Reihum wirkt beim naechsten Lauf nicht." % exc)
        return None, False
    return ordner, True


#: Wieviele Eintraege ein Native-Schluessel hoechstens traegt.
#: WERT 8 · QUELLE: die groesste Menge, die zwei gleichzeitige Laeufe ziehen
#: koennen (je 2 Pruefer + je max. 2 Ersatz-Wechsel = 8) · KONSEQUENZ: der
#: Vermerk ist eine LRU-Warteschlange (vorne der am laengsten nicht benutzte,
#: hinten der juengste); wird er laenger als der Deckel, faellt beim Schreiben
#: der AELTESTE Eintrag heraus (`eigene[-VERMERK_MAX:]`) und darf frueher wieder
#: gezogen werden — korrekte LRU-Verdraengung. Ohne Deckel koennte die Liste bis
#: zur ganzen Kandidatenmenge wachsen — dann schoebe `reihum` ALLE ans Ende und
#: die Drehung waere wieder nur die reine Bestenliste.
VERMERK_MAX = 8


def _schreibe(pfad, ordner, native_key, gezogen, melder, anhaengen=False,
              lru=False):
    """Den eigenen Native-Schluessel setzen und atomar ablegen. MUSS unter dem
    Schloss laufen — es wird innerhalb frisch gelesen, damit die uebrigen
    Native-Schluessel eines parallelen Laufs erhalten bleiben.

    `anhaengen=True` UEBERSCHREIBT den bestehenden Eintrag NICHT, sondern reiht
    die eigenen Ziehungen in die bestehende Liste ein. WIE eingereiht wird,
    entscheidet `lru` — die beiden Schreibwege haben verschiedene Semantik:

    `lru=True` — der RESERVIERUNGS-Weg (`zieh`, Auswahl+Reservierung):
      Die in DIESEM Lauf gezogenen Eintraege wandern ans ENDE (= juengste), AUCH
      wenn sie schon in `vorhanden` standen: `[e for e in vorhanden if e not in
      neu_set] + neu`. Damit steht vorne der am laengsten nicht benutzte, hinten
      der juengste — das TREIBT die Rotation. Ohne dieses Nachhintenschieben
      eines wieder-gezogenen Modells fror der Vermerk ein und `reihum` konnte
      einen kleinen Pool nicht mehr drehen (Freeze auf `claude`, belegt).

    `lru=False` — der NACHTRAGS-Weg (`merke`, reiner Nachtrag, DEFAULT weil sicher):
      Bereits VORHANDENE Eintraege bleiben an ihrer Position, nur wirklich NEUE
      werden angehaengt: `vorhanden + [e for e in neu if e not in vorhanden]`. Ein
      fertiger Lauf, der seine Modelle nachtraegt, schiebt damit NICHTS vor die
      noch aktive Reservierung eines Parallel-Laufs.

    WARUM DIE TRENNUNG (Audit-Tor W-BAUMODELLWAHL-A, realer Nebenlaeufigkeits-Fund):
    Vorher lief AUCH der Nachtrag ueber die LRU-Formel. Sequenz: Lauf A reserviert
    A/B, Lauf B reserviert C/D (`[A,B,C,D]`), Lauf A traegt via `merke` A/B nach —
    LRU machte daraus `[C,D,A,B]` und schob die noch aktive Reservierung C/D nach
    VORN; ein dritter Lauf haette C/D erneut gezogen, waehrend B sie noch nutzt.
    Mit `lru=False` bleibt es `[A,B,C,D]`: C/D wird weder verloren NOCH nach vorn
    umsortiert — die Reservierung ist geschuetzt. (In einem VOLL gesaettigten
    Kleinstpool ohne ein einziges freies Modell ist eine Kollision grundsaetzlich
    unvermeidbar; das ist Pool-Erschoepfung, kein Code-Defekt.)

    `[-VERMERK_MAX:]` deckelt in BEIDEN Faellen die Laenge (aeltester faellt raus).
    """
    stand = lies(pfad)
    neu = [schluessel(c, m) for c, m in gezogen]
    if anhaengen:
        vorhanden = list(stand.get(str(native_key)) or [])
        if lru:
            neu_set = set(neu)
            # Reservierung (zieh): eigene Ziehungen aus der bisherigen Reihe
            # ziehen und als juengste hinten anfuegen — treibt die Rotation.
            eigene = [e for e in vorhanden if e not in neu_set] + neu
        else:
            # Nachtrag (merke): vorhandene Eintraege an ihrer Position lassen, nur
            # wirklich neue anhaengen — schuetzt fremde, noch aktive Reservierungen.
            eigene = vorhanden + [e for e in neu if e not in vorhanden]
    else:
        eigene = neu
    stand[str(native_key)] = eigene[-VERMERK_MAX:]
    # Die Sperren muessen mitgeschrieben werden, sonst loescht jeder
    # Reihum-Nachtrag sie: die Datei wird ganz ersetzt, nicht gepatcht.
    # Alte Eintraege ohne Fenster fallen nach Ablauf heraus; Fenster und
    # Meldeschluessel ueberleben den Ablauf der blossen Zurueckstellung.
    return _ablegen(pfad, ordner, stand,
                    lies_sperren(pfad, auch_abgelaufene=True), melder)


def _ablegen(pfad, ordner, zuletzt, gesperrt, melder):
    """Beide Schluessel atomar ablegen. MUSS unter dem Schloss laufen."""
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix=".rot_", suffix=".json", dir=ordner or None)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            # `achse`: SYS-KONTINGENT-ROUTE-01 — JEDER Schreibvorgang stempelt den
            # Konto-Marker, damit eine gerade geschriebene Datei nie als alt-achsig
            # (gesperrt=Familien) fehlgedeutet wird.
            json.dump({"schema": SCHEMA, "achse": ACHSE_KONTO, "zuletzt": zuletzt,
                       "gesperrt": gesperrt or {}}, fh,
                      ensure_ascii=False, indent=2)
        os.replace(tmp, pfad)
        tmp = None
        return True
    except OSError as exc:
        melder("[pruefer-rotation] WARNUNG: Vermerk nicht schreibbar (%s) — "
               "Reihum wirkt beim naechsten Lauf nicht." % exc)
        return False
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _migriere_achse(pfad=None):
    """Best-effort: eine alt-achsige Datei (Familien-`gesperrt`) auf die Konto-
    Achse heben — `gesperrt`-Sektion leeren, `ACHSE_KONTO`-Marker stempeln;
    `zuletzt` bleibt unberuehrt (achsen-neutral).

    KURZ-SCHLOSS OHNE WARTEZEIT (`timeout=0`): laeuft dieser Aufruf UNTER einem
    bereits gehaltenen Schloss (aus `merke_sperre`/`_schreibe`) oder ist die Datei
    nicht schreibbar, passiert NICHTS und es wird NICHT gewartet — der Leser hat
    die Sektion ohnehin schon als leer behandelt, und der naechste regulaere
    Schreibvorgang (`_ablegen`) stempelt den Marker. So bleibt `lies_sperren`
    re-entrant und ohne Stall unter dem Schloss.
    """
    pfad = pfad or speicher_pfad()
    ordner = os.path.dirname(pfad)
    with _Schloss(pfad, timeout=0.0) as schloss:
        if not schloss.hat:
            return
        _ablegen(pfad, ordner, lies(pfad), {}, lambda _t: None)


#: Aufbewahrung der je Meldeschluessel gefuehrten Ausfall-Akten-Zaehler.
#: WERT 90 Tage · QUELLE: W-FIX-7 zaehlt taeglich, der Pruef-Termin ist woechentlich
#: (Ziel-Karte SYS-FIXDIENST-01) · KONSEQUENZ: Schluessel werden NUR nach Alter
#: entfernt (letzte Beruehrung > 90 Tage), nie nach Stueckzahl; aeltere
#: unterdrueckte Doppel zaehlt W-FIX-7 nicht mehr. Die Beruehrung liegt vor dem
#: Fenster-Ende bzw. im 24-h-Zeitraum, die Frist beginnt also spaetestens dort.
AKTE_AUFBEWAHRUNG_S = 90 * 24 * 3600


def melde_schluessel(konto, ende, vorher, jetzt):
    """Meldeschluessel eines Limit-Falls: `Konto|Fenster-Ende`; bei unbekanntem
    Fenster `Konto|unbekannt|<Start>`, der Start bleibt je `MELDE_ZEITRAUM_S`
    (24 h) stehen, danach beginnt ein neuer Zeitraum (neuer Schluessel).

    EINE Bildung fuer die Kontingent-Meldung (`merke_sperre`, Marke `gemeldet`)
    und die Ausfall-Akte (`akte_marke`, Marke `akte_gemeldet`), W-FIX-5 (c).
    `vorher` ist der bisher unter derselben Marke abgelegte Schluessel.
    """
    key = str(konto or "").strip()
    if ende == "unbekannt":
        prefix = key + "|unbekannt|"
        try:
            start = float(vorher[len(prefix):]) if vorher.startswith(prefix) else None
        except ValueError:
            start = None
        if start is None or jetzt >= start + MELDE_ZEITRAUM_S:
            start = jetzt
        return prefix + str(start)
    return key + "|" + str(ende)


def akte_schreibe(konto, ende, schreibe, pfad=None, melder=None, jetzt=None):
    """W-FIX-5 (c): Prueft, markiert UND schreibt die Ausfall-Akten-Zeile in
    EINEM Schloss-Abschnitt des Kontingent-Buchs (maschinenweit, ausserhalb jedes
    Arbeitsbaums). -> `(geschrieben, schluessel, unterdrueckt, ergebnis)`.

    `schreibe(schluessel)` legt die Zeile an und gibt deren Ergebnis zurueck; es
    wird nur gerufen, wenn der Meldeschluessel neu ist. Scheitert es (jede
    Ausnahme), nimmt dieser Abschnitt die Marke im selben Schloss zurueck und
    reicht die Ausnahme weiter — so sieht kein zweiter Prozess je eine Marke ohne
    Zeile (Runde 3, R3-1). Restrisiko: harter Prozess-Kill mitten im Abschnitt.

    SCHLOSS-HALTEZEIT: ein Schreibvorgang einer Einzeldatei, Millisekunden (Quelle:
    `SCHLOSS_TIMEOUT_S`-Begruendung, wenige hundert Byte); Wartende geben nach 5 s
    auf und tragen wie bisher laut ein. Keine zusaetzliche Betriebslast.

    Buch: `akte_gemeldet` = zuletzt eingetragener Schluessel, `akte_zaehler` =
    Zahl unterdrueckter Doppel JE Schluessel (alle Schluessel des Kontos, Folge
    A, B, A ergibt keine zweite A-Zeile), `akte_zeit` = letzte Beruehrung je
    Schluessel; entfernt wird nur nach `AKTE_AUFBEWAHRUNG_S`.

    Buch nicht erreichbar (Ordner, Schloss, Schreiben) -> `schreibe` laeuft ohne
    Marke, `unterdrueckt=None`, laute Meldung: wie bisher eingetragen, nichts
    still verschluckt.
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    key = str(konto or "").strip()
    jetzt = time.time() if jetzt is None else float(jetzt)
    pfad = pfad or speicher_pfad()
    ordner, ok = _ordner_bereit(pfad, melder)
    if not ok:
        schluessel = melde_schluessel(key, ende, "", jetzt)
        return True, schluessel, None, schreibe(schluessel)
    with _Schloss(pfad) as schloss:
        if not schloss.hat:
            melder("[pruefer-rotation] WARNUNG: Schloss fuer die Ausfall-Akten-Marke "
                   "nicht bekommen — %s wird wie bisher eingetragen." % key)
            schluessel = melde_schluessel(key, ende, "", jetzt)
            return True, schluessel, None, schreibe(schluessel)
        sperren = lies_sperren(pfad, jetzt=jetzt, auch_abgelaufene=True)
        alt = sperren.get(key)
        sicherung = copy.deepcopy(alt)
        eintrag = dict(alt or {"bis": jetzt, "grund": "", "beleg": ""})
        karte = {str(k): int(v) for k, v in
                 (eintrag.get("akte_zaehler") or {}).items()
                 if isinstance(v, (int, float))}
        zeit = {str(k): float(v) for k, v in
                (eintrag.get("akte_zeit") or {}).items()
                if isinstance(v, (int, float))}
        alt_g = str(eintrag.get("akte_gemeldet") or "")
        if alt_g and alt_g not in karte:      # Stand vor Runde 3: nur ein Schluessel
            karte[alt_g] = int(eintrag.get("akte_unterdrueckt") or 0)
        for k in [k for k in karte if jetzt - zeit.get(k, jetzt) > AKTE_AUFBEWAHRUNG_S]:
            karte.pop(k, None)
            zeit.pop(k, None)
        # Letzter unbekannt-Start dieses Kontos (ueber ALLE Schluessel, nicht nur den
        # zuletzt gemeldeten) -> `melde_schluessel` haelt den 24-h-Zeitraum.
        praefix = key + "|unbekannt|"
        vorher = max((k for k in karte if k.startswith(praefix)),
                     key=lambda k: zeit.get(k, 0.0), default="")
        schluessel = melde_schluessel(key, ende, vorher, jetzt)
        if schluessel in karte:
            erlaubt = False
            karte[schluessel] += 1
        else:
            erlaubt = True
            karte[schluessel] = 0
        zeit[schluessel] = jetzt
        eintrag.update(akte_gemeldet=schluessel, akte_unterdrueckt=karte[schluessel],
                       akte_zaehler=karte, akte_zeit=zeit)
        sperren[key] = eintrag
        if not _ablegen(pfad, ordner, lies(pfad), sperren, melder):
            return True, schluessel, None, schreibe(schluessel)
        if not erlaubt:
            return False, schluessel, karte[schluessel], None
        try:
            ergebnis = schreibe(schluessel)
        except BaseException:
            if sicherung is None:
                sperren.pop(key, None)
            else:
                sperren[key] = sicherung
            if not _ablegen(pfad, ordner, lies(pfad), sperren, melder):
                melder("[pruefer-rotation] WARNUNG: Ausfall-Akten-Marke fuer %s nach "
                       "Schreibfehler nicht zurueckgenommen." % key)
            raise
    return True, schluessel, karte[schluessel], ergebnis


def merke_sperre(konto, grund="", beleg="", dauer_s=None, pfad=None,
                 melder=None, jetzt=None, limit_info=None,
                 fenster_toleranz_s=FENSTER_TOLERANZ_MIN_S):
    """Ein Anbieter-Konto (Route/Wallet) fuer begrenzte Zeit zurueckstellen.
    -> (ok, bis).

    SYS-KONTINGENT-ROUTE-01: Der Key ist das **Konto** (`model_registry.konto`),
    NICHT die Hersteller-Familie — ein leeres Konto darf kein volles Geschwister-
    Konto derselben Marke mitreissen. Die Datei-Struktur bleibt unveraendert.

    Ausser GRUND_GUTHABEN nur ein Rang-Merkmal (`sortiere(..., gesperrt=...)`): der
    Eintrag schiebt das Konto ans Ende der Kandidatenliste. Damit kann die
    fail-closed-Paarbildung (`gegencheck._fuelle_paar`) im Notfall weiterhin auf
    sie zurueckgreifen, statt die Pflichtpruefung mangels zweiter Familie
    abzubrechen (S5.4).

    `dauer_s` fehlt -> `SPERRE_STD_S`. Jede Dauer wird auf `SPERRE_MAX_S`
    gedeckelt (Hans-Entscheid 2026-08-13). Eine bestehende laengere Sperre wird
    nicht verkuerzt; eine aktive Bremse wird durch einen anderen Grund jedoch
    vollstaendig mit dessen eigener Zeit ersetzt. `limit_info={}` aktiviert das davon getrennte, UNGEDECKELTE
    Anbieter-Fenster und erhaelt nach erfolgreichem Schreiben `fenster_ende`,
    `gemeldet`, `neu`. Pruefung und Markierung passieren unter demselben Schloss.

    #6084: GRUND_GUTHABEN schliesst in der automatischen Wahl ganz aus.
    Eine neue Guthaben-Absage setzt genau SPERRE_MAX_S; andere Gruende
    erhalten ihre aktive Zeit, ihren Grund und ihren Beleg unveraendert.

    `(False, None)`, wenn das Schloss nicht zu bekommen war oder die Datei nicht
    schreibbar ist — dann verhaelt sich das System wie bisher. Fail-soft mit
    Ansage, nie ein Abbruch: die Sperre ist eine Verbesserung der Reihenfolge,
    keine Sicherheitsschranke.
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    key = str(konto or "").strip()
    if not key:
        return False, None
    jetzt = time.time() if jetzt is None else float(jetzt)
    fenster_dauer = None
    try:
        dauer = SPERRE_STD_S if dauer_s is None else float(dauer_s)
        if dauer_s is not None and math.isfinite(dauer) and dauer > 0:
            fenster_dauer = dauer
    except (TypeError, ValueError):
        dauer = SPERRE_STD_S
    if dauer != dauer or dauer <= 0:          # nan oder unsinnig
        dauer = SPERRE_STD_S
    dauer = min(dauer, SPERRE_MAX_S)
    bis = jetzt + dauer

    pfad = pfad or speicher_pfad()
    ordner, ok = _ordner_bereit(pfad, melder)
    if not ok:
        return False, None
    with _Schloss(pfad) as schloss:
        if not schloss.hat:
            melder("[pruefer-rotation] WARNUNG: Schloss fuer die Kontingent-Sperre "
                   "nicht bekommen — %s bleibt ungesperrt (Verhalten wie bisher)."
                   % key)
            return False, None
        sperren = lies_sperren(pfad, jetzt=jetzt, auch_abgelaufene=True)
        alt = sperren.get(key)
        # Eine echte neue Meldung ersetzt Grund, Beleg und Restzeit der Bremse.
        # Geerbte Melde- und Aktenfelder des Kontos bleiben dabei erhalten.
        if (alt and alt.get("grund") == GRUND_BREMSE and grund != GRUND_BREMSE
                and float(alt.get("bis") or 0) > jetzt):
            alt = {k: v for k, v in alt.items() if k not in ("bis", "grund", "beleg")}
        # Eine Bremse darf eine noch gueltige Sperre anderer Art nicht aufweichen,
        # auch wenn deren Rest kuerzer als BREMSE_S ist. Abgelaufen gilt sie nicht.
        if (alt and grund == GRUND_BREMSE and alt.get("grund") != GRUND_BREMSE
                and float(alt.get("bis") or 0) > jetzt):
            return True, float(alt["bis"])
        guthaben_aktiv = (alt and alt.get("grund") == GRUND_GUTHABEN
                          and float(alt["bis"]) > jetzt)
        if (alt and float(alt.get("bis") or 0) >= bis and limit_info is None
                and grund != GRUND_GUTHABEN and not guthaben_aktiv):
            return True, float(alt["bis"])     # laengere Sperre bleibt stehen
        from ausfall_beleg import schwaerze
        if grund == GRUND_GUTHABEN:
            bis = jetzt + SPERRE_MAX_S
        elif guthaben_aktiv:
            bis = float(alt["bis"])
        else:
            bis = max(bis, float((alt or {}).get("bis") or 0))
        eintrag = dict(alt or {})
        if not guthaben_aktiv or grund == GRUND_GUTHABEN:
            eintrag.update({"bis": bis, "grund": str(grund or ""),
                            "beleg": schwaerze(beleg)[:400]})
        info = {}
        if limit_info is not None:
            ende = (alt or {}).get("fenster_ende", "unbekannt")
            if grund == GRUND_GUTHABEN:
                # Eigene Wiederwahlzeit, kein belegtes Anbieterfenster (#6084).
                ende = "unbekannt"
            neu = jetzt + fenster_dauer if fenster_dauer is not None else None
            if (isinstance(ende, (int, float)) and ende > jetzt):
                if neu is not None and neu < ende - fenster_toleranz_s:
                    ende = neu
            else:
                ende = neu if neu is not None else "unbekannt"
            vorher = str((alt or {}).get("gemeldet") or "")
            meldeschluessel = melde_schluessel(key, ende, vorher, jetzt)
            eintrag.update(fenster_ende=ende, gemeldet=meldeschluessel)
            info = {"fenster_ende": ende, "neu": meldeschluessel != vorher,
                    "gemeldet": meldeschluessel}
        sperren[key] = eintrag
        geschrieben = _ablegen(pfad, ordner, lies(pfad), sperren, melder)
        if geschrieben and limit_info is not None:
            limit_info.update(info)
    return (True, bis) if geschrieben else (False, None)


def merke(native_key, gezogen, pfad=None, melder=None, anhaengen=False):
    """Die in diesem Lauf gezogenen Pruefer als 'zuletzt' NACHTRAGEN.

    Atomar (Temp-Datei + `os.replace`) und unter dem Schloss oben, damit zwei
    gleichzeitige Pruefungen sich nicht gegenseitig ueberschreiben. Rueckgabe:
    True = geschrieben, False = nicht geschrieben (Grund geht an `melder`).

    Fuer die AUSWAHL ist `zieh` zu benutzen, nicht diese Funktion — hier wird nur
    nachgetragen (z.B. die Ersatz-Pruefer nach einem Wechsel).

    REINER NACHTRAG, KEINE LRU-ROTATION (Audit-Tor W-BAUMODELLWAHL-A): mit
    `anhaengen=True` bleiben bereits vorhandene Eintraege an ihrer Position; nur
    wirklich neue kommen hinten dazu (`_schreibe(..., lru=False)`). So schiebt ein
    fertiger Lauf, der nachtraegt, NICHTS vor die noch aktive Reservierung eines
    Parallel-Laufs — die Runde-2-Invariante (fremde Reservierung wird weder
    verloren noch nach vorn umsortiert) ist damit voll erhalten. Die Rotation
    TREIBT `zieh` (dort `lru=True`), nicht der Nachtrag.
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    pfad = pfad or speicher_pfad()
    ordner, ok = _ordner_bereit(pfad, melder)
    if not ok:
        return False
    with _Schloss(pfad) as schloss:
        if not schloss.hat:
            melder("[pruefer-rotation] WARNUNG: Schreib-Schloss %s nach %.0fs nicht "
                   "frei — Reihum-Vermerk NICHT geschrieben (paralleler Pruef-Lauf?)."
                   % (pfad + ".lock", SCHLOSS_TIMEOUT_S))
            return False
        return _schreibe(pfad, ordner, native_key, gezogen, melder,
                         anhaengen=anhaengen, lru=False)


def zieh(native_key, waehle_fn, pfad=None, melder=None, anhaengen=True):
    """Auswaehlen UND vermerken unter EINEM Schloss. (ergebnis, reserviert)

    AUDIT-BLOCKER 3 (gpt-5.6-terra, 2026-08-09, angenommen): Ein Schloss, das nur
    das SCHREIBEN schuetzt, verhindert nichts — zwei parallele Pruefungen lesen
    dann denselben Stand, ziehen dasselbe Paar und ueberschreiben den Vermerk
    gegenseitig. Genau die Doppel-Ziehung, gegen die S5.3b gebaut ist. Deshalb
    liegt die Auswahl MIT im Schloss: wer zuerst zieht, hat den neuen Stand
    geschrieben, bevor der zweite ueberhaupt liest.

    `waehle_fn(zuletzt)` liefert `(ergebnis, gezogen)`; `gezogen` ist die Liste
    der (cli, model)-Paare, die als neuer 'zuletzt'-Stand gelten.

    BEKOMMEN WIR DAS SCHLOSS NICHT, wird trotzdem gewaehlt (`reserviert=False`):
    ein Pruef-Lauf darf nicht an einem Vermerk scheitern. Die Konsequenz —
    moeglicherweise dasselbe Paar wie der parallele Lauf — steht in der Meldung.

    `anhaengen=True` (Default) ist der Unterschied zwischen einer echten Drehung
    und einem blossen Hin und Her (Audit-Runde 3, `glm-5.2`, Folgepunkt
    angenommen): Wuerde die Reservierung den Vermerk ERSETZEN, stuende dort immer
    nur das letzte Paar — der naechste Lauf schoebe genau diese zwei ans Ende,
    zoege die naechsten zwei, und der uebernaechste haette die ersten zwei wieder
    vorn. Ergebnis waere ein Zwei-Paar-Pendel statt der zugesagten Drehung ueber
    die ganze Menge. Mit `anhaengen` wandert der Vermerk ueber `VERMERK_MAX`
    Eintraege, also rund vier Paare, bevor der aelteste wieder drankommt.

    LRU-ROTATION (`lru=True`, Audit-Tor W-BAUMODELLWAHL-A): dies ist der
    Reservierungs-Weg — die gezogenen Modelle sinken als JUENGSTE ans Ende, auch
    wenn sie schon vermerkt waren. Genau das treibt die Drehung eines kleinen
    Pools (kein Freeze). Der Nachtrag (`merke`) laeuft bewusst OHNE diese
    Umsortierung, damit er fremde, noch aktive Reservierungen nicht nach vorn holt.
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    pfad = pfad or speicher_pfad()
    ordner, ok = _ordner_bereit(pfad, melder)
    if not ok:
        return waehle_fn(lies(pfad).get(str(native_key)) or [])[0], False
    with _Schloss(pfad) as schloss:
        zuletzt = lies(pfad).get(str(native_key)) or []
        ergebnis, gezogen = waehle_fn(zuletzt)
        if not schloss.hat:
            melder("[pruefer-rotation] WARNUNG: Schreib-Schloss %s nach %.0fs nicht "
                   "frei — die Wahl ist NICHT reserviert; ein paralleler Lauf kann "
                   "dieselben Pruefer ziehen." % (pfad + ".lock", SCHLOSS_TIMEOUT_S))
            return ergebnis, False
        if not gezogen:
            return ergebnis, False
        return ergebnis, _schreibe(pfad, ordner, native_key, gezogen, melder,
                                   anhaengen=anhaengen, lru=True)


# --------------------------------------------------------------------------- #
# S5.3 — Rangfolge (sortiert, schliesst nicht aus)
# --------------------------------------------------------------------------- #
def _kategorie_quelle():
    """{(cli, model): {"rang": int, "einsatz": str|None, "abgestellt": bool}}.

    Lazy und fail-soft: die von Hand gepflegte
    Kategorien-Liste (Tabelle in der Modellkarten-Referenz) liefert seit
    SYS-MODELLKARTE-01 W1 der Leser `modellkarte.kategorie_quelle()`. Faellt er
    aus, hat schlicht niemand einen Kategorie-Rang -> jeder `_kat_rang=-1`,
    `rang_abgestellt=0`, und die Sortierung faellt auf die Namens-Ordnung zurueck.
    Kein Absturz, kein stiller Ausschluss — nur der Verlust der Kuratierung.
    """
    hier = os.path.dirname(os.path.abspath(__file__))
    if hier not in sys.path:
        sys.path.insert(0, hier)
    try:
        import modellkarte                                  # noqa: PLC0415
        return modellkarte.kategorie_quelle()
    except Exception as exc:                                # noqa: BLE001
        sys.stderr.write("[pruefer-rotation] WARNUNG: Kategorien-Liste nicht "
                         "verfuegbar (%s) — niemand bekommt einen "
                         "Kategorie-Rang.\n" % exc)
        return {}


# Gleichstand: Nur Pi rueckt unmittelbar vor OpenCode; alle anderen CLIs
# behalten ihre alphabetische Position. Der Name bleibt letztes Glied.
LAEUFER_RANG = {"pi": ("opencode", 0), "opencode": ("opencode", 1)}


def _einsatz_vorzug(einsatz, rolle):
    """Weiches Glied: bei rolle=='pruefer' Pruef-/Audit-Modelle nach VORN (0),
    alle anderen dahinter (1). Bei jeder anderen Rolle konstant 0 (kein Effekt)."""
    if rolle != "pruefer":
        return 0
    return 0 if einsatz in ("pruefung", "audit") else 1


def sperr_rang(konto, gesperrt):
    """Gemeinsame Reihenfolge: frei (0), gleichzeitig gebremst (1), leer (2).

    Eine blosse Menge kennt keinen Grund und gilt wie bisher als Leer-Sperre.
    """
    if not gesperrt or konto not in gesperrt:
        return 0
    if isinstance(gesperrt, dict) and gesperrt[konto].get("grund") == GRUND_BREMSE:
        return 1
    return 2


def sortiere(kandidaten, rolle="pruefer", gesperrt=None, kategorie=None):
    """Kandidaten ordnen. Gibt eine NEUE Liste, ohne Ausschluss.

    STAERKE-DISKRIMINATOR ist seit SYS-MODELLKARTE-01 W2 allein die von Hand
    gepflegte Kategorien-Liste (`_kategorie_quelle`), NICHT die gemessene
    Note: der Schluessel ordnet nach `rang_sperre` (frei, gebremst, leer)
    -> `kontingent_hinten` ->
    `rang_abgestellt` -> Kategorie-Rang -> (weich, nur Pruefer) Einsatz-Vorzug ->
    Laeufer-Rang -> Name. Seit
    W-LANGFUSE-WERTUNG-ABBAU-1 E1 liest die Funktion keine Wertung mehr; die
    Mess-Felder (`rang_stufe`, `rang_wert`, `meta_key`) gibt es nicht mehr.

    `rolle` waehlt nur noch den weichen Einsatz-Vorzug (nur "pruefer"). Weil
    der Sortier-Schluessel rollen-
    neutral ist (Kategorie-Rang + Laeufer-Rang + Name), ordnet JEDE Rolle — inklusive des
    SYS-BAUMODELLWAHL-01-Welle-B-Slots "prozess" — ueber dieselbe Modell-Pool-
    Ordnung; "prozess" hat bewusst keine eigene Guete-Achse (Konzept §2b,
    Ein-Werkzeug: keine zweite Rotations-Mechanik).

    Jeder Eintrag ist ein dict mit mindestens `cli` und `model`; er wird um
    `rang_gesperrt` (weiter 0/1), `rang_sperre` (0/1/2) und `rang_abgestellt`
    ergaenzt, damit ein Leser im Nachhinein BELEGEN kann, warum jemand vorn stand.

    `gesperrt` (SYS-KONTINGENT-SPERRE-01 / -ROUTE-01): Abbildung `{konto: {...}}`
    aus `lies_sperren` oder eine blosse Menge von Konto-Schluesseln. Der Abgleich
    laeuft auf `eintrag["konto"]` (die Route/Wallet), NICHT mehr auf `familie` —
    ein leeres Konto zieht nur SEINE Route nach hinten, nicht die ganze Marke. Wer
    im Merker steht, rutscht ans ENDE — **der Merker schliesst niemanden aus**
    (ausser `smoke` in `gegencheck.kandidaten_pruefer`; die Stand-Bewertung
    `kontingent_stand` filtert leere Konten bereits VOR `sortiere`). (Traegt ein
    Kandidat kein `konto`-Feld, matcht er nie eine Sperre; der Aufrufer reichert
    es an — `gegencheck.py:529`, im Graph `eskalation.py` (Welle B-a).)

    `kontingent_hinten` (SYS-MODELLWAHL-NEU-01 W-MW-2 E3): ein volles Konto mit
    veraltetem Stand oder unbekanntem Reset bleibt waehlbar, steht aber als
    zweites Sortiermerkmal hinter den freien (nach `rang_gesperrt`).

    `kategorie` (SYS-MODELLKARTE-01 W2): `{(cli, model): {"rang", "einsatz",
    "abgestellt"}}` aus `_kategorie_quelle`. Fehlt das Argument, wird die Liste
    lazy geladen; faellt sie aus, hat niemand einen Kategorie-Rang und die
    Sortierung faellt fail-soft auf die Namens-Ordnung zurueck. `abgestellt` und
    `gesperrt`/`kontingent_hinten` sind reine 'nach-hinten'-Flags; der
    Sortierer selbst schliesst nicht aus. Ausnahme im Wahl-Weg: ein aktiver
    Guthaben-Grund wird vor der Sortierung ausgeschlossen (wie Stand-Filter
    und smoke in gegencheck).
    """
    if kategorie is None:
        kategorie = _kategorie_quelle()
    # dict (aus `lies_sperren`) und blosse Menge sind beide zulaessig — der
    # Aufrufer soll nicht erst umbauen muessen.
    sperr_kontos = set(gesperrt or ())
    kategorie = kategorie or {}

    angereichert = []
    for k in kandidaten:
        cli, model = k.get("cli"), k.get("model")
        eintrag = dict(k)
        # SYS-MODELLKARTE-01 W2: Kategorie-Werte aus der Hand-Liste. Fehlt das Paar,
        # bleibt `_kat_rang=-1` (hinter jedem gelisteten) und `rang_abgestellt=0`.
        kat = kategorie.get((cli, model)) or {}
        eintrag["rang_abgestellt"] = 1 if kat.get("abgestellt") else 0
        eintrag["_kat_rang"] = kat.get("rang", -1)
        eintrag["_kat_einsatz"] = kat.get("einsatz")
        # SYS-KONTINGENT-SPERRE-01 / -ROUTE-01: Kontingent-Sperre als Rang-Merkmal,
        # NICHT als Filter. Sie steht an erster Stelle des Schluessels, weil ein
        # leerer Topf jeden Rang wertlos macht — ein gesperrter Spitzenreiter
        # liefert kein Urteil, sondern eine Absage. Der Abgleich laeuft auf dem
        # **Konto** (Route/Wallet), nicht der Familie: ein leeres Konto zieht nur
        # seine Route hinten an, nicht die ganze Marke. Ohne `gesperrt` (oder ohne
        # `konto`-Feld am Kandidaten) ist das Feld ueberall 0.
        eintrag["rang_gesperrt"] = 1 if eintrag.get("konto") in sperr_kontos else 0
        eintrag["rang_sperre"] = sperr_rang(eintrag.get("konto"), gesperrt)
        angereichert.append(eintrag)

    # SYS-MODELLKARTE-01 W2: die Kategorien-Liste ist der alleinige Staerke-
    # Diskriminator.
    angereichert.sort(key=lambda e: (
        e["rang_sperre"],                      # 0. frei -> gebremst -> leer
        bool(e.get("kontingent_hinten")),       # 1. voll+alt -> hinter die freien
        e["rang_abgestellt"],                  # 2. abgestellt -> hinter die Aktiven
        -e["_kat_rang"],                       # 3. Kategorie-Rang (frontier>...>leicht)
        _einsatz_vorzug(e.get("_kat_einsatz"), rolle),  # 4. weich, nur Pruefer
        LAEUFER_RANG.get(e.get("cli"),
                        (str(e.get("cli") or "").strip(), 0)),  # 5. Pi direkt vor OpenCode
        schluessel(e.get("cli"), e.get("model")),       # 6. Name, Determinismus-Anker
    ))
    for e in angereichert:
        e.pop("_kat_rang", None)
        e.pop("_kat_einsatz", None)
    return angereichert


# --------------------------------------------------------------------------- #
# S5.3b — Reihum ueber die GANZE Menge
# --------------------------------------------------------------------------- #
def reihum(geordnet, zuletzt):
    """Nach Aktualitaet sinken lassen: nie benutzte zuerst, benutzte nach hinten
    geordnet vom am LAENGSTEN nicht benutzten zum juengsten.

    `zuletzt` ist die LRU-geordnete Schluessel-Liste aus `lies()` (vorne alt,
    hinten jung — so schreibt `_schreibe` sie). Zwei Gruppen:
      * `vorn`   — noch NIE benutzt: behalten ihre Sortier-Ordnung (Bestenliste).
      * `hinten` — schon benutzt: nach Aktualitaet, der am laengsten nicht
                   Benutzte zuerst (kleiner Index in `zuletzt` = laenger her).

    WARUM NICHT ALLE BENUTZTEN ALS EINEN KLUMPEN ANS ENDE (der alte
    `war_dran = set(zuletzt)`-Weg): bei einem KLEINEN Pool, dessen Modelle ALLE
    schon einmal gezogen wurden, war `vorn` leer und `hinten` behielt die
    Grundordnung — `frei[0]` griff dauerhaft denselben Listenkopf (Freeze,
    belegt: build.py-Bau-Auswahl fror ab Zug 7 auf `claude` ein). Jetzt sinkt der
    zuletzt Gezogene ans Ende und der am laengsten nicht Benutzte steht vorn: der
    kleine Pool DREHT durch. Der GROSSE Pool (Pruefer, Dutzende Kandidaten,
    VERMERK_MAX=8) hat weiterhin viele nie-benutzte in `vorn` — sein Verhalten
    bleibt praktisch unveraendert.

    Es wird nichts entfernt und nichts erfunden.
    """
    if not zuletzt:
        return list(geordnet)
    rang = {s: i for i, s in enumerate(zuletzt)}   # kleiner Index = laenger her
    vorn = [e for e in geordnet
            if schluessel(e.get("cli"), e.get("model")) not in rang]
    hinten = sorted(
        (e for e in geordnet
         if schluessel(e.get("cli"), e.get("model")) in rang),
        key=lambda e: rang[schluessel(e.get("cli"), e.get("model"))])
    return vorn + hinten
