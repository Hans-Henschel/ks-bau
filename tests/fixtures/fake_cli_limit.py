#!/usr/bin/env python3
"""fake_cli_limit — spielt die ARCHIVIERTE Limit-Sequenz gerafft nach.

Deterministischer Nachweisweg (Massstab §6.1: "ein Nachweis, der auf ein echtes
erschoepftes Kontingent wartet, ist nicht wiederholbar und zaehlt nicht").
Dieses Skript wartet auf kein Kontingent — es spielt den Mitschnitt
`plan/temp_reports/panel/messungen/MESSUNG_2026-07-24_gpt56sol_limit.log` nach.

Zwei Betriebsarten:

  (Standard)     Die BLEIBENDE Sequenz: Startstille, dann die erste
                 Klartext-Limit-Meldung, dann vier weitere in unregelmaessigen
                 Abstaenden — dazwischen dieselben harmlosen INFO-Zeilen wie im
                 Mitschnitt. KEIN Selbst-Abbruch: laeuft weiter, bis er gekillt
                 wird (genau das gemessene Verhalten).

  --transient    Der ENDLOS-LAEUFER aus Bau-Auflage A1: dieselbe Endlos-Schleife,
                 aber mit einer TRANSIENTEN Fehlermeldung und OHNE andere Ausgabe
                 dazwischen. Signal-Riegel greift nicht (transient), Stille-Riegel
                 greift nicht (es fliessen Bytes), Zeit-Notbremse ist ab Werk aus
                 (D1) — nur der Wiederholungs-Riegel mit Fortschritts-Merkmal
                 faengt ihn.

Alles geht auf STDERR — dort landen die Debug-Logs des echten CLI (gemessen:
`plan/temp_reports/panel/messungen/MESSUNG_logkanal.md`, 33 Log-Zeilen auf
stderr, 4 Bytes auf stdout). stdout bleibt hier ebenso rein.

Zeitachse: Faktor `--raffung` gerafft (Standard 20). Die Roh-Abstaende stammen
aus dem Mitschnitt: erste Meldung ~12,888 s nach Start, danach 4,048 / 2,462 /
4,636 / 8,577 s.
"""
import argparse
import sys
import time

# Roh-Zeitachse aus dem Mitschnitt (Sekunden ab Prozessstart 21:03:26.812).
ERSTE_MELDUNG_S = 12.888
ABSTAENDE_S = (4.048, 2.462, 4.636, 8.577)

ERSTE_ZEILE = ('timestamp=%s level=ERROR run=4f301276 message="stream error" '
               'providerID=openai modelID=gpt-5.6-sol small=true agent=title '
               'mode=primary error.error="AI_RetryError: Failed after 3 attempts. '
               'Last error: The usage limit has been reached"')
FOLGE_ZEILE = ('timestamp=%s level=ERROR run=4f301276 message="stream error" '
               'providerID=openai modelID=gpt-5.6-sol small=false agent=build '
               'mode=primary error.error="AI_APICallError: The usage limit has '
               'been reached"')
# Die harmlosen Zeilen, die im Mitschnitt ZWISCHEN den Fehlern stehen. Sie
# wiederholen sich dort ebenfalls wortgleich (nur Zeitstempel unterscheiden sich)
# — deshalb sind sie kein Fortschritt und der Wiederholungs-Riegel bleibt scharf.
ZWISCHEN_ZEILEN = (
    'timestamp=%s level=INFO run=4f301276 message=stream providerID=openai '
    'modelID=gpt-5.6-sol small=false agent=build mode=primary',
    'timestamp=%s level=INFO run=4f301276 message="llm runtime selected" '
    'llm.runtime=ai-sdk llm.provider=openai llm.model=gpt-5.6-sol',
)
START_ZEILEN = (
    'timestamp=%s level=INFO run=4f301276 message="creating instance"',
    'timestamp=%s level=INFO run=4f301276 message=init count=1',
    'timestamp=%s level=INFO run=4f301276 message="watcher backend" platform=win32',
)
# Transiente Meldung fuer --transient. ⚠ NICHT aus einem Mitschnitt belegt —
# es existiert im Repo KEIN belegtes transientes Fehlermuster (siehe
# scripts/adapter_puls.py, Beleg-Luecke). Diese Zeile ist bewusst als Attrappe
# gekennzeichnet und dient allein dem Nachweis des Mechanismus.
TRANSIENT_ZEILE = ('timestamp=%s level=ERROR run=4f301276 message="stream error" '
                   'error.error="AI_APICallError: 503 upstream overloaded, '
                   'retrying" [ATTRAPPE: kein belegtes Muster]')


def _ts():
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + ".000Z"


def _sag(zeile):
    sys.stderr.write(zeile + "\n")
    sys.stderr.flush()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raffung", type=float, default=20.0,
                   help="Zeitraffer-Faktor (Standard 20 = 20x schneller als der "
                        "Mitschnitt). Nur Test-Tempo, keine Logik.")
    p.add_argument("--transient", action="store_true",
                   help="Endlos-Laeufer aus Bau-Auflage A1: nur transiente "
                        "Fehler, KEINE andere Ausgabe dazwischen.")
    p.add_argument("--max-schleifen", type=int, default=100000,
                   help="Reissleine, damit ein vergessener Prozess nicht ewig "
                        "laeuft (Standard 100000 Runden). KEIN Teil der "
                        "nachgespielten Sequenz — reine Betriebs-Sicherung; "
                        "die Tests kommen nie in ihre Naehe.")
    args = p.parse_args()
    raffung = args.raffung if args.raffung > 0 else 1.0

    def schlaf(s):
        time.sleep(s / raffung)

    if args.transient:
        # Der Endlos-Laeufer: dieselbe transiente Zeile, sonst NICHTS.
        for _ in range(args.max_schleifen):
            _sag(TRANSIENT_ZEILE % _ts())
            schlaf(ABSTAENDE_S[-1])
        return 0

    # --- Startstille + Startgeplapper wie im Mitschnitt ---
    schlaf(ERSTE_MELDUNG_S * 0.7)
    for z in START_ZEILEN:
        _sag(z % _ts())
    schlaf(ERSTE_MELDUNG_S * 0.3)

    # --- die erste Klartext-Limit-Meldung ---
    _sag(ERSTE_ZEILE % _ts())

    # --- vier weitere in unregelmaessigen Abstaenden, dazwischen INFO-Zeilen ---
    for abstand in ABSTAENDE_S:
        schlaf(abstand * 0.6)
        for z in ZWISCHEN_ZEILEN:
            _sag(z % _ts())
        schlaf(abstand * 0.4)
        _sag(FOLGE_ZEILE % _ts())

    # --- KEIN Selbst-Abbruch: weiter im Kreis, bis jemand killt ---
    for _ in range(args.max_schleifen):
        schlaf(ABSTAENDE_S[-1] * 0.6)
        for z in ZWISCHEN_ZEILEN:
            _sag(z % _ts())
        schlaf(ABSTAENDE_S[-1] * 0.4)
        _sag(FOLGE_ZEILE % _ts())
    return 0


if __name__ == "__main__":
    sys.exit(main())
