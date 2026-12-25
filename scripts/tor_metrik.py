#!/usr/bin/env python3
"""KS Textfile-Zaehler und Sperre fuer ``ks_last_<set>.prom`` (SYS-PCLAST-01):
Prozessstart-, CPU- und RAM-Reihen als Prometheus-Textfile fuer den textfile
collector des windows_exporter.

``schreibe_start_zaehler(set_id, delta, ...)`` schreibt ``ks_last_<set>.prom`` in
den Ordner aus der Umgebungsvariablen ``KS_TOR_TEXTFILE_DIR`` -- atomar ueber
``<name>.prom.<pid>.<uuid>.tmp`` + ``os.replace``, ASCII, Zeilenende ``\\n``
(Pflicht des textfile collectors). Der fruehere Tor-Schreiber
(Datei ``ks_tor_<set>.prom``) ist entfernt: er hatte keinen
Produktiv-Aufrufer mehr.

BEST-EFFORT an der Systemgrenze Dateisystem/Exporter (Wert + Quelle +
Konsequenz, regeln/bei-skript-und-pruefer-bau/feedback_fallback_philosophie.md): Quelle = jedes
Datei-Problem hier (Ordner fehlt/schreibgeschuetzt/kaputt); Konsequenz = der
Messwert fehlt in Prometheus, der Aufrufer bleibt unveraendert. Jeder
Fehler wird geschluckt und mit genau einer Log-Zeile gemeldet. Ohne
``KS_TOR_TEXTFILE_DIR`` ist die Messung aus.

Labels nur aus festen Mengen (Werte escaped). Keine Befehlszeilen, keine Secrets
in Metriken.

Prozessuebergreifende Serialisierung der Fortschreibung (W-TESTGATE-T6-MON-6,
NB1 Audit gpt-6-sol Befund 2 + NB2 Audit R2 + **NB3 Audit R3 2/2 NO-GO**):
Lesen-Addieren-Schreiben ist keine atomare Operation; zwei ueberlappende
Laeufe DESSELBEN Sets koennten denselben Altstand lesen oder denselben
Tempnamen benutzen. Deshalb:

* **Eindeutiger Tempname je Schreibung** (``pid`` + ``uuid4`` statt festem
  ``.prom.tmp``) -- zwei Schreiber kollidieren nie auf dem Temp-Pfad.
* **Betriebssystem-Sperre je Set** (Windows ``msvcrt.locking`` mit
  ``LK_NBLCK``, POSIX ``fcntl.flock(LOCK_EX|LOCK_NB)``, je auf 1 Byte der
  permanenten Datei ``<praefix>_<set>.lock``, Vorgabe ``ks_tor``, Verbraucher ``ks_last``) um den
  ganzen Lese-Addier-Schreib-Block. Die Datei wird beim ersten Anlegen
  atomar (``open("xb")``) mit einem Nullbyte erzeugt und **nie wieder
  geloescht** -- bei Prozess-Ende gibt das Betriebssystem die Sperre ueber
  den schliessenden Handle automatisch frei, daher ist **kein Raeumen
  veralteter Sperren noetig**. (Vorgaenger-Design NB1/NB2 hat eine
  selbstgebaute ``O_EXCL`` + ``os.rename``-Raeum-Logik benutzt; Audit R3
  urteilte 2/2 NO-GO: das Zeitfenster zwischen Alterslesen, Identitaets-
  Pruefung und Umbenennen liess frische Fremd-Sperren stehlen, ``continue``
  beim Rename-Fehler umging die Frist, die Freigabe loeschte ohne
  Besitzerpruefung, ``except (FileExistsError, PermissionError)`` machte
  Rechtefehler zur Warteschleife. Alles vier gehoert in den
  Wurzel-Fehler-Befund-Akten, nicht hier.) Was sich seit W-TESTBAU-SPERRE-1
  (Beispiel 3) vom alten Fehler unterscheidet: ein ``PermissionError`` beim
  Anlegen wartet nur noch bis zur vorhandenen Frist (keine eigene, keine
  laengere Schleife, sondern dieselbe ``SPERRE_WARTE_SEKUNDEN``, die schon vor
  dem ersten Anlege-Versuch beginnt), und das Fristende ist laut (Log-Zeile
  ,,nicht anlegbar'' mit Fehlertext) statt still. Der Lock-Teil bleibt gleich.
  Werte (Wert + Quelle + Konsequenz, keine stillen Limits):
    - ``SPERRE_WARTE_SEKUNDEN = 2.0`` -- Quelle: handelsuebliche kurze
      Wartezeit, die einen normalen Schreibvorgang (Millisekunden) sicher
      ueberdauert, den Aufrufer aber nicht spuerbar verzoegert.
      Konsequenz bei Fristablauf: die Schreibung wird uebersprungen, genau
      EINE laute Log-Zeile (Folge: ,,Zaehler-Fortschreibung uebersprungen (Sperre)''),
      Aufrufer unveraendert -- kein stiller Verlust, der Messwert fehlt nur.
    - ``SPERRE_POLL_SEKUNDEN = 0.05`` -- Quelle: 40 Polls je Frist (25/s),
      leichte Last auf einem ruhenden Schreibvorgang; 2 s Reaktionszeit im
      Worst Case (selten).
    - ``PermissionError`` beim Anlegen -> Wiederholung im Takt
      ``SPERRE_POLL_SEKUNDEN`` bis ``SPERRE_WARTE_SEKUNDEN`` -- Quelle: Windows
      verweigert das Anlegen kurz, wenn ein anderer Prozess die Datei gerade
      anlegt oder ein Scanner sie haelt (W-TESTBAU-SPERRE-1 Beispiel 3). Ein
      kurzer Wechsel geht so nicht verloren. Konsequenz: auch bei einem echten,
      dauerhaften Rechtefehler bis zu 2 s Verzoegerung, weil beides von aussen
      gleich aussieht; danach genau eine laute Zeile ,,nicht anlegbar''
      mit Fehlertext (unterscheidbar von ,,Sperre gehalten'') und Rueckgabe
      ``None``.
    - Andere OSError beim Anlegen/Oeffnen/Sperren -> zwei laute Log-Zeilen je
      Aufruf (Ursache plus Folge ,,Zaehler-Fortschreibung uebersprungen''),
      kein Warten, kein Wurf -- Aufrufer unveraendert.
    - Weder ``msvcrt`` noch ``fcntl`` verfuegbar -> zwei laute Log-Zeilen
      je Aufruf (Ursache ,,Zaehler-Sperre nicht verfuegbar'' einmalig je
      Prozess plus Folge je Aufruf), Zaehler-Fortschreibung aus,
      Aufrufer unveraendert.

Siehe ``_sperre_erwerben``.
"""

from __future__ import annotations

import math
import os
import re
import sys
import time
import uuid

try:
    import msvcrt
except ImportError:  # Nicht-Windows: POSIX-Griff statt msvcrt.
    msvcrt = None  # type: ignore[assignment]

try:
    import fcntl
except ImportError:  # Windows hat fcntl nicht.
    fcntl = None  # type: ignore[assignment]

ENV_DIR = "KS_TOR_TEXTFILE_DIR"

# Serialisierung der Fortschreibung (Wert + Quelle + Konsequenz: Modulkopf).
SPERRE_WARTE_SEKUNDEN = 2.0
SPERRE_POLL_SEKUNDEN = 0.05

_windows_fehlt_geloggt = False


def _log(zeile: str) -> None:
    print(f"[tor-metrik] {zeile}", file=sys.stderr)


def _label_wert(wert) -> str:
    """Label-Wert Prometheus-sicher: \\, " und Zeilenumbruch escapen, Rest nach
    ASCII ersetzen (der textfile collector verlangt ASCII)."""
    text = str(wert).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return text.encode("ascii", "replace").decode("ascii")


def _sperre_name(ordner: str, set_id: str, praefix: str = "ks_tor") -> str:
    basis = re.sub(r"[^A-Za-z0-9_.-]", "_", str(set_id)) or "unbekannt"
    return os.path.join(ordner, f"{praefix}_{basis}.lock")


def _os_lock_try(fh) -> None:
    """Nicht blockierend sperren; eine belegte Sperre wirft
    `PermissionError` (Windows/`msvcrt`) oder `BlockingIOError` (POSIX/`flock`)."""
    if msvcrt is not None:
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        return
    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _os_lock_blocking(fh) -> None:
    """Blockierend sperren (fuer Halter in Tests): Windows ``LK_LOCK``,
    POSIX ``flock(LOCK_EX)``."""
    if msvcrt is not None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
        return
    fcntl.flock(fh, fcntl.LOCK_EX)


def _os_unlock(fh) -> None:
    """Sperre freigeben (Gegenstueck zu `_os_lock_try`)."""
    if msvcrt is not None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        return
    fcntl.flock(fh, fcntl.LOCK_UN)


def _sperre_anlegen(pfad: str) -> bool:
    """Atomar eine permanente Sperrdatei (>=1 Byte fuer ``msvcrt.locking``)
    anlegen. Existiert sie schon (Parallel-Anlegen, Wiederanlauf), ist das
    erwartetes Ergebnis -- kein Fehler. Wirft OSError bei Rechte-/Pfad-
    Problemen; Aufrufer entscheidet: ``PermissionError`` wiederholt
    ``_sperre_erwerben`` bis zur Frist (W-TESTBAU-SPERRE-1 Beispiel 3), jeder
    andere OSError fuehrt sofort zur Rueckgabe ``None``. Einzelne Naht, damit
    Tests die Verweigerung nachstellen koennen.
    """
    try:
        with open(pfad, "xb") as fh:
            fh.write(b"\0")
    except FileExistsError:
        return True  # schon da -- erwartetes Parallel-Anlege-Ergebnis.
    return True


SPERRE_ERWORBEN = "erworben"
SPERRE_BELEGT = "belegt"
SPERRE_GESTOERT = "gestoert"
"""Grund zurueck von `_sperre_erwerben_mit_grund`: ``belegt`` heisst, ein
anderer Prozess haelt die Sperre (Frist beim Sperren abgelaufen) -- das ist
kein Defekt und darf nie fail-open werden; ``gestoert`` heisst, der Sperr-
Mechanismus selbst scheiterte (Ordner/Datei/OS-Fehler, fehlende Griffe) --
nur dieser Fall darf als laute Ausnahme auf einen Rueckfall ausweichen
(#3028 Audit: Timeout beim Erwerb <-> Mechanik-Fehler trennen)."""


def _sperre_erwerben_mit_grund(ordner: str, set_id: str, praefix: str = "ks_tor"):
    """OS-Handle-Sperre auf der permanenten Sperrdatei; gibt
    ``(Datei-Handle, SPERRE_ERWORBEN)`` bei Erfolg zurueck und sonst
    ``(None, SPERRE_BELEGT | SPERRE_GESTOERT)``. Wirft NIE.

    Reihenfolge: (1) Anlegen falls fehlend, (2) Datei r+b oeffnen,
    (3) nicht-blockierend locken in einer Schleife bis Frist. Die Frist
    beginnt VOR dem ersten Anlege-Versuch und gilt fuer alle drei Schritte
    gemeinsam (kein neuer Wert, keine laengere Gesamtfrist). Der erste Anlege-
    und der erste Sperr-Versuch laufen immer, auch wenn der Prozess davor
    laenger als die Frist stand; geprueft wird sie nach einem vergeblichen
    Versuch und der Takt-Pause. Ein ``PermissionError`` beim Anlegen
    zaehlt wie ,,gerade belegt'' und wird im Takt ``SPERRE_POLL_SEKUNDEN``
    wiederholt; endet die Frist darueber, steht eine laute Zeile ,,nicht
    anlegbar'' mit Fehlertext und die Rueckgabe ist ``(None, gestoert)`` (bis
    zu 2 s Verzoegerung auch bei echtem Rechtefehler, weil beides gleich
    aussieht). Anderer OSError beim Anlegen: sofort ``(None, gestoert)`` mit
    derselben Zeile. Nur der Frist-Ablauf im Sperr-Versuch (Handle offen, ein
    anderer Prozess haelt die Sperre) liefert ``(None, belegt)``. Fehlen beide
    Griffe (``msvcrt`` und ``fcntl``), ohne Warten ``(None, gestoert)`` mit
    einer lauten Log-Zeile je Prozess.
    """
    global _windows_fehlt_geloggt
    if msvcrt is None and fcntl is None:
        if not _windows_fehlt_geloggt:
            _windows_fehlt_geloggt = True
            _log("Zaehler-Sperre nicht verfuegbar (weder msvcrt noch fcntl) -- "
                 "Zaehler-Fortschreibung aus.")
        return None, SPERRE_GESTOERT
    pfad = _sperre_name(ordner, set_id, praefix)
    frist = time.monotonic() + SPERRE_WARTE_SEKUNDEN  # VOR dem ersten Anlegen
    while True:
        try:
            _sperre_anlegen(pfad)
            break
        except PermissionError as exc:
            # Windows verweigert das Anlegen kurz (W-TESTBAU-SPERRE-1 Beispiel 3):
            # wie "gerade belegt" im Takt wiederholen. Der erste Versuch laeuft
            # immer; nach Takt-Pause wird die Frist geprueft, nach Fristablauf
            # startet kein weiterer Versuch mehr.
            time.sleep(SPERRE_POLL_SEKUNDEN)
            if time.monotonic() >= frist:
                _log(f"Sperre {pfad} nicht anlegbar ({exc}) -- "
                     f"Schreibung uebersprungen.")
                return None, SPERRE_GESTOERT
        except OSError as exc:
            _log(f"Sperre {pfad} nicht anlegbar ({exc}) -- Schreibung uebersprungen.")
            return None, SPERRE_GESTOERT
    try:
        fh = open(pfad, "r+b")
    except OSError as exc:
        _log(f"Sperre {pfad} nicht oeffenbar ({exc}) -- Schreibung uebersprungen.")
        return None, SPERRE_GESTOERT
    while True:
        try:
            _os_lock_try(fh)
        except (PermissionError, BlockingIOError):
            # Sperre ist gerade vergeben ("would block" auf NBLCK: msvcrt.locking
            # meldet belegte Sperre unter Windows als PermissionError mit
            # errno 13, fcntl.flock als BlockingIOError; echte Rechtefehler treten
            # bereits beim Oeffnen auf).
            # Der erste Versuch laeuft immer; nach Takt-Pause wird die Frist
            # geprueft, nach Fristablauf startet kein weiterer Versuch mehr.
            time.sleep(SPERRE_POLL_SEKUNDEN)
            if time.monotonic() >= frist:
                try:
                    fh.close()
                except OSError:
                    pass
                # Handle offen, Sperre von einem anderen Prozess gehalten: kein
                # Defekt des Mechanismus, sondern ein belegter Doppellauf.
                return None, SPERRE_BELEGT
            continue
        except OSError as exc:
            try:
                fh.close()
            except OSError:
                pass
            _log(f"Sperre {pfad} nicht sperrbar ({exc}) -- Schreibung uebersprungen.")
            return None, SPERRE_GESTOERT
        return fh, SPERRE_ERWORBEN


def _sperre_erwerben(ordner: str, set_id: str, praefix: str = "ks_tor"):
    """Nur das Handle (oder ``None``) -- duenne Huelle fuer Aufrufer, die den
    Grund nicht brauchen. Einzelheiten: `_sperre_erwerben_mit_grund`."""
    return _sperre_erwerben_mit_grund(ordner, set_id, praefix)[0]


def _sperre_freigeben(fh) -> None:
    """Sperre freigeben + Handle schliessen; Datei NIE loeschen (bleibt fuer
    den naechsten Halter liegen, das OS gibt die Sperre bei Prozess-Ende frei).
    Fehler werden geschluckt und geloggt -- ein abgestuerzter Prozess kann die
    Sperre eh nicht zurueckhalten.
    """
    if fh is None:
        return
    try:
        _os_unlock(fh)
    except OSError as exc:
        _log(f"Sperre-Freigabe fehlgeschlagen ({exc}) -- Prozess beendet sie automatisch.")
    finally:
        try:
            fh.close()
        except OSError:
            pass


def _label_text(paar) -> str:
    return ",".join(f'{name}="{_label_wert(wert)}"'
                    for name, wert in paar if str(wert) != "")


def _metrik_block(name: str, typ: str, hilfe: str, messungen) -> list:
    zeilen = [f"# HELP {name} {hilfe}", f"# TYPE {name} {typ}"]
    for labeltext, wert in messungen:
        kopf = f"{name}{{{labeltext}}}" if labeltext else name
        zeilen.append(f"{kopf} {wert}")
    return zeilen



# ---------------------------------------------------------------------------
# W-TESTGATE-LASTSICHT-1 (M2): ``ks_last_<set>.prom`` -- Zaehler der
# Prozessstart-Ereignisse aus scripts/lastsicht.py (Zuwachs je Prozess,
# Lese-Addier-Schreib-Block unter der OS-Sperre oben, eigene Sperrdatei
# ``ks_last_<set>.lock``). Labels nur set/art/ergebnis aus festen Mengen.
# Bewusst KEIN Histogramm: Bucket-Grenzen sind fachlich noch nicht begruendet
# (F2-Bauhinweis); Anzahl und Summe zuerst, der Mittelwert ist daraus rechenbar.
# Best-effort wie oben: jeder Fehler -> eine Log-Zeile, Aufrufer unberuehrt.
# ---------------------------------------------------------------------------

_START_ZAEHLER = {
    # lastsicht-Feld -> (Metrikname, ergebnis-Labelwert oder None, Hilfetext)
    "erfolg": ("ks_prozessstart_total", "erfolg",
               "Prozessstart-Versuche nach Ergebnis (instrumentierte KS-Startstellen)"),
    "fehler": ("ks_prozessstart_total", "fehler", None),
    "unbekannt": ("ks_prozessstart_total", "unbekannt", None),
    "startspanne_summe": ("ks_prozessstart_startspanne_sekunden_summe_total", None,
                          "Summe der Startspannen (Aufruf bis Rueckkehr mit Handle) in Sekunden"),
    "startspanne_anzahl": ("ks_prozessstart_startspanne_anzahl_total", None,
                           "Anzahl Starts mit gemessener Startspanne"),
    "laufzeit_summe": ("ks_prozessstart_laufzeit_sekunden_summe_total", None,
                       "Summe der Laufzeiten (Handle bis Prozessende, nur run-Stellen) in Sekunden"),
    "laufzeit_anzahl": ("ks_prozessstart_laufzeit_anzahl_total", None,
                        "Anzahl run-Starts mit gemessener Laufzeit"),
}
# GL-18 (SYS-PCLAST-01): CPU und Fehlerzaehler je (set, art) als Zaehler, RAM als
# Gauge je (set, art). ``art`` ist hier die Einstiegsart des aeusseren Messers,
# NICHT die Startart ``START_ARTEN`` (ein Job misst den ganzen Baum).
_CPU_NAMEN = frozenset(("ks_cpu_sekunden_total", "ks_cpu_messung_fehler_total"))
_START_NAMEN = frozenset(eintrag[0] for eintrag in _START_ZAEHLER.values()) | _CPU_NAMEN
_START_ZEILE_RE = re.compile(
    r"^(ks_(?:prozessstart|cpu)_\w+)(\{[^}]*\})?\s+(-?[0-9.eE+-]+)\s*$")
# Spiegel von lastsicht.ARTEN (kein Import: tor_metrik bleibt ohne Projektimporte).
START_ARTEN = frozenset(("git", "python", "pytest", "modell_cli", "ks_werkzeug", "andere"))
# Spiegel der Einstiegsarten in scripts/lastsicht.py (CPU_ARTEN).
CPU_ARTEN = frozenset(("graph", "gegencheck", "cli_adapter", "build", "landen", "andere"))
# WERT 45 s = 3 Abtastintervalle (lastsicht.FLUSH_MIN_ABSTAND_SEKUNDEN = 15 s).
# KONSEQUENZ: die Leiche eines abgestuerzten Werkzeugs steht hoechstens 45 s im
# Gauge-Ergebnis der Abfrage (Platz-Verfall beim Schreiben, Frische-Filter in der Abfrage).
RAM_PLATZ_VERFALL_SEKUNDEN = 45.0
_RAM_PLATZ_RE = re.compile(r"^# ks_ram_slot (\d+) (\w+) (\d+) ([0-9.]+)\s*$")
_RAM_ZULETZT_RE = re.compile(
    r'^ks_ram_zuletzt_sekunden\{[^}]*art="(\w+)"[^}]*\}\s+([0-9.eE+-]+)\s*$')


def _basis(set_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(set_id)) or "unbekannt"


def _atomar_schreiben(pfad: str, text: str) -> None:
    tmp = f"{pfad}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    try:
        with open(tmp, "w", encoding="ascii", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, pfad)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _ordner() -> str:
    return os.environ.get(ENV_DIR, "").strip()


def export_ziel_abnehmen() -> tuple:
    """W-TESTGATE-LASTSICHT-1 R8: das ausdruecklich konfigurierte Messziel
    (``KS_TOR_TEXTFILE_DIR``) EINMAL im steuernden Prozess abnehmen, bevor ein
    pytest-Kind (und dessen conftest-Umlenkung) startet. Liefert
    ``(ordner, zustand)``: ``(<absoluter Pfad>, "an")`` oder
    ``(None, "aus (...)")`` bzw. ``(None, "ungueltig (...)")`` -- fehlend oder
    ungueltig heisst Export aus, nie eine stille Umleitung. Nur der Pfad, keine
    weiteren Umgebungswerte. Wirft nie."""
    roh = _ordner()
    if not roh:
        return None, f"aus ({ENV_DIR} nicht gesetzt)"
    if not os.path.isabs(roh):
        return None, f"ungueltig ({ENV_DIR} ist kein absoluter Pfad)"
    return os.path.normpath(roh), "an"


def _start_zaehler_lesen(pfad: str) -> dict:
    stand: dict = {}
    try:
        with open(pfad, encoding="ascii") as fh:
            for zeile in fh:
                treffer = _START_ZEILE_RE.match(zeile.strip())
                if not treffer:
                    continue
                name, labeltext, wert = treffer.groups()
                if name not in _START_NAMEN:
                    continue
                try:
                    stand[(name, labeltext[1:-1] if labeltext else "")] = float(wert)
                except ValueError:
                    continue
    except (OSError, UnicodeDecodeError):
        pass
    return stand


def _ram_lesen(pfad: str) -> tuple:
    """Plaetze ``{pid: (art, bytes, unix_s)}`` und ``{art: zuletzt_unix_s}`` aus der
    bestehenden Datei (Kommentarzeilen ``# ks_ram_slot`` und die Zuletzt-Reihe)."""
    plaetze: dict = {}
    zuletzt: dict = {}
    try:
        with open(pfad, encoding="ascii") as fh:
            for zeile in fh:
                zeile = zeile.strip()
                treffer = _RAM_PLATZ_RE.match(zeile)
                if treffer:
                    plaetze[int(treffer.group(1))] = (
                        treffer.group(2), int(treffer.group(3)), float(treffer.group(4)))
                    continue
                treffer = _RAM_ZULETZT_RE.match(zeile)
                if treffer:
                    try:
                        zuletzt[treffer.group(1)] = float(treffer.group(2))
                    except ValueError:
                        continue
    except (OSError, UnicodeDecodeError):
        pass
    return plaetze, zuletzt


def schreibe_start_zaehler(set_id: str, delta: dict, cpu_delta: dict | None = None, *,
                           ram: tuple | None = None, fehler: dict | None = None,
                           jetzt: float | None = None,
                           verfall: float = RAM_PLATZ_VERFALL_SEKUNDEN) -> bool:
    """Zuwachs ``{art: {feld: wert}}`` in ``ks_last_<set>.prom`` addieren.

    Optional in DERSELBEN Schreibung (eine Datei, eine Sperre): ``cpu_delta``
    ``{art: cpu_sekunden}`` (``0.0`` legt die Reihe an = Grundlinie), ``fehler``
    ``{art: anzahl}`` und ``ram=(pid, art, bytes)`` (``bytes=None`` entfernt den
    Platz). Der RAM-Gauge ist die Summe der lebenden Plaetze je ``art``; Plaetze
    aelter als ``verfall`` Sekunden (Uhr ``jetzt`` per Parameter) fallen heraus.
    Liefert True nur bei erfolgreicher Schreibung. Wirft nie."""
    try:
        ordner = _ordner()
        if not ordner:
            return False
        os.makedirs(ordner, exist_ok=True)
        sperre = _sperre_erwerben(ordner, set_id, "ks_last")
        if sperre is None:
            _log("Start-Zaehler-Fortschreibung uebersprungen (Sperre) -- Aufrufer unberuehrt.")
            return False
        try:
            pfad = os.path.join(ordner, f"ks_last_{_basis(set_id)}.prom")
            stand = _start_zaehler_lesen(pfad)
            for art, werte in delta.items():
                art_label = art if art in START_ARTEN else "andere"
                for feld, zuwachs in werte.items():
                    if feld not in _START_ZAEHLER:
                        continue
                    name, ergebnis, _hilfe = _START_ZAEHLER[feld]
                    paar = [("set", set_id), ("art", art_label)]
                    if ergebnis is not None:
                        paar.append(("ergebnis", ergebnis))
                    schritt = float(zuwachs)
                    if not math.isfinite(schritt) or schritt < 0:
                        continue
                    key = (name, _label_text(paar))
                    stand[key] = stand.get(key, 0.0) + schritt
            for name, quelle in (("ks_cpu_sekunden_total", cpu_delta),
                                 ("ks_cpu_messung_fehler_total", fehler)):
                for art, zuwachs in (quelle or {}).items():
                    art_label = art if art in CPU_ARTEN else "andere"
                    schritt = float(zuwachs)
                    if not math.isfinite(schritt) or schritt < 0:
                        continue
                    key = (name, _label_text([("set", set_id), ("art", art_label)]))
                    stand[key] = stand.get(key, 0.0) + schritt
            gruppen: dict = {}
            for (name, labeltext), wert in stand.items():
                gruppen.setdefault(name, []).append((labeltext, repr(wert)))
            zeilen: list = []
            erledigt: set = set()
            for name, _ergebnis, hilfe in _START_ZAEHLER.values():
                if name in erledigt or name not in gruppen:
                    continue
                erledigt.add(name)
                zeilen += _metrik_block(name, "counter", hilfe or "Prozessstart-Zaehler",
                                        sorted(gruppen[name]))
            for name, hilfe in (
                    ("ks_cpu_sekunden_total",
                     "CPU-Sekunden des ganzen Prozessbaums je Einstiegsart (Job Object)"),
                    ("ks_cpu_messung_fehler_total",
                     "Fehler der Prozessbaum-Messung je Einstiegsart")):
                if name in gruppen:
                    zeilen += _metrik_block(name, "counter", hilfe, sorted(gruppen[name]))
            # RAM: Plaetze lesen, Verfall anwenden, Summe je art schreiben.
            plaetze, zuletzt = _ram_lesen(pfad)
            jetzt_s = time.time() if jetzt is None else float(jetzt)
            if ram is not None:
                pid, art, byte_zahl = ram
                art_label = art if art in CPU_ARTEN else "andere"
                if byte_zahl is None:
                    plaetze.pop(int(pid), None)
                else:
                    plaetze[int(pid)] = (art_label, max(0, int(byte_zahl)), jetzt_s)
                zuletzt[art_label] = jetzt_s
            plaetze = {pid: p for pid, p in plaetze.items()
                       if jetzt_s - p[2] <= verfall}
            arten = set(zuletzt) | {p[0] for p in plaetze.values()}
            if arten:
                summe = {art: 0 for art in arten}
                for art, byte_zahl, _unix in plaetze.values():
                    summe[art] += byte_zahl
                zeilen += _metrik_block(
                    "ks_ram_bytes", "gauge",
                    "Aktuell belegter Speicher der Job-Objekte (Summe lebender Plaetze) je Einstiegsart",
                    [(_label_text([("set", set_id), ("art", art)]), repr(float(summe[art])))
                     for art in sorted(arten)])
                zeilen += _metrik_block(
                    "ks_ram_zuletzt_sekunden", "gauge",
                    "Unix-Zeit der letzten Speicher-Abtastung je Einstiegsart",
                    [(_label_text([("set", set_id), ("art", art)]),
                      repr(float(zuletzt.get(art, jetzt_s))))
                     for art in sorted(arten)])
                for pid in sorted(plaetze):
                    art, byte_zahl, unix = plaetze[pid]
                    zeilen.append(f"# ks_ram_slot {pid} {art} {byte_zahl} {unix!r}")
            _atomar_schreiben(pfad, "\n".join(zeilen) + "\n")
            return True
        finally:
            _sperre_freigeben(sperre)
    except Exception as exc:  # noqa: BLE001 -- Messcode darf nie durchschlagen
        _log(f"Start-Zaehler nicht geschrieben ({exc}) -- Aufrufer unberuehrt.")
        return False
