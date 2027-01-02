"""#5423: Gemeinsamer Protokoll-Helfer fuer Prozess-Attrappen in Tests.

Haengt einzelne Zeilen unter einer Betriebssystem-Dateisperre (Neben-Sperrdatei
`<pfad>.lock`) an, damit gleichzeitige Kindprozesse unter Windows und POSIX
keine Zeilen verlieren oder zerreissen. Nur Standardbibliothek.
"""
import errno
import os
import time

try:
    import msvcrt
except ImportError:  # POSIX hat kein msvcrt.
    msvcrt = None

try:
    import fcntl
except ImportError:  # Windows hat kein fcntl.
    fcntl = None

# Wert: 15.0 s | Quelle: eigene Wahl fuer kurze Einzelzeilen-Schreibvorgaenge in Tests
# (analog scripts/bench_live_record.py, kuerzer als 45 s fuer schnelle Fehlererkennung) |
# Konsequenz: eine blockierende Sperre fuehrt nach 15 s laut zu TimeoutError statt zu
# endlosem Haengen oder stillem Schreiben ohne Sperre.
SPERRE_FRIST_S = 15.0

# Wert: 0.005 s (5 ms) | Quelle: eigene Wahl fuer kurze, hochfrequente Zeilen-Sperren |
# Konsequenz: parallele Attrappen-Prozesse loesen rasch hintereinander auf bei geringer CPU-Last.
SPERRE_TAKT_S = 0.005

_BELEGT_ERRNO = frozenset(
    nr for name in ("EACCES", "EAGAIN", "EWOULDBLOCK", "EDEADLK")
    if (nr := getattr(errno, name, None)) is not None
)


def _sperre_einmal(sperre_fh):
    """Versucht eine nicht-blockierende Exklusivsperre auf Byte 0 der Sperrdatei."""
    if msvcrt is not None:
        sperre_fh.seek(0)
        msvcrt.locking(sperre_fh.fileno(), msvcrt.LK_NBLCK, 1)
        return
    if fcntl is not None:
        fcntl.flock(sperre_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return
    raise RuntimeError(
        "Keine Betriebssystem-Dateisperre verfuegbar (weder msvcrt noch fcntl); "
        "ungesperrtes Schreiben ist verboten"
    )


def _sperre_freigeben(sperre_fh):
    """Gibt die gehaltene Exklusivsperre auf Byte 0 der Sperrdatei frei."""
    if msvcrt is not None:
        sperre_fh.seek(0)
        msvcrt.locking(sperre_fh.fileno(), msvcrt.LK_UNLCK, 1)
        return
    if fcntl is not None:
        fcntl.flock(sperre_fh.fileno(), fcntl.LOCK_UN)
        return
    raise RuntimeError("Keine Betriebssystem-Dateisperre verfuegbar (weder msvcrt noch fcntl)")


def zeile_anhaengen(pfad, zeile, *, frist_s=SPERRE_FRIST_S, encoding="utf-8"):
    """Haengt genau eine Zeile unter OS-Dateisperre an `pfad` an.

    Bleibt die Sperre aus (kein OS-Sperrmodul, Frist abgelaufen oder OS-Fehler),
    scheitert der Aufruf laut und schreibt nichts in `pfad`.
    """
    if msvcrt is None and fcntl is None:
        raise RuntimeError(
            "Keine Betriebssystem-Dateisperre verfuegbar (weder msvcrt noch fcntl); "
            "ungesperrtes Schreiben ist verboten"
        )
    ziel_pfad = os.fspath(pfad)
    sperr_pfad = ziel_pfad + ".lock"
    text = zeile if zeile.endswith("\n") else zeile + "\n"
    ende = time.monotonic() + frist_s
    with open(sperr_pfad, "a+b") as sperre_fh:
        while True:
            try:
                _sperre_einmal(sperre_fh)
                break
            except OSError as exc:
                if exc.errno not in _BELEGT_ERRNO:
                    raise
                rest = ende - time.monotonic()
                if rest <= 0:
                    raise TimeoutError(
                        f"Dateisperre fuer {ziel_pfad} nach {frist_s} s nicht erhalten"
                    ) from exc
                time.sleep(min(SPERRE_TAKT_S, rest))
        try:
            with open(ziel_pfad, "a", encoding=encoding) as ziel_fh:
                ziel_fh.write(text)
                ziel_fh.flush()
        finally:
            _sperre_freigeben(sperre_fh)
