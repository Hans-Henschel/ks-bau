#!/usr/bin/env python3
"""fake_cli_error_struct — das STRUKTURIERTE opencode-Limit (SYS-HERKUNFT-01 E5).

Deterministischer Nachweisweg (Massstab §6.1: kein Warten auf ein echtes
erschoepftes Kontingent). Anders als `fake_cli_limit.py` (der die ALTE Welt
nachspielt: alles auf stderr, gefangen vom stderr-Wortlisten-Riegel) gibt diese
Attrappe das Limit so aus, wie es ein mit `--format json` angebundenes opencode
seit E2 wirklich liefert: als GETYPTES stdout-`error`-Ereignis mit
`error.data.statusCode` (429). cli_adapter typt das als Anbieter-Fehler
(KIND_PROVIDER_ERROR) -> Sofort-Stopp-Merker -> `run_status=run_error`,
`abbruch_grund=opencode_strukturierter_fehler`. Der stderr-Debug-Kanal zaehlt in
der strukturierten Welt NICHT mehr als Riegel-Aktivitaet (KIND_STRUKTURIERT_STDERR).

Belegt aus dem echten Mitschnitt eines 429-Limits (Zugang nicht im Abo):
`plan/_runtime/cli_struct_20260901_opencode_error_json_nolog_stdout.jsonl:1`.
Die Zeile hier ist eine gerafft-minimale, feld-treue Wiedergabe (top-level
`type:error`, `error.data.statusCode:429`, `error.data.message`) — genau die
Felder, an denen `_opencode_ereignis_aus_zeile` den Anbieter-Fehler erkennt.

KEIN Selbst-Warten, KEINE Zeitachse: einmal ausgeben, sauber mit 0 enden. Der
Sofort-Kill des Aufrufers feuert im Rennen evtl. nicht (der Prozess ist schon
weg) — der End-of-Stream-Merker allein erzwingt run_error (das genau deckt
`test_e2_gueltiger_text_dann_error_endet_run_error_nie_ok`).
"""
import argparse
import json
import sys

# Feld-treue Minimalfassung der belegten 429-Zeile (Quelle siehe Modul-Docstring).
FEHLER_EREIGNIS = {
    "type": "error",
    "sessionID": "ses_fake_e5_error_struct",
    "error": {
        "name": "APIError",
        "data": {
            "message": ("Your current subscription plan does not yet include "
                        "access to GLM-5.2-Highspeed"),
            "statusCode": 429,
            "isRetryable": True,
        },
    },
}

# Harmloser Debug-stderr wie beim echten CLI — in der strukturierten Welt zaehlt
# er NICHT als Riegel-/Stille-Aktivitaet (KIND_STRUKTURIERT_STDERR). Nur da, damit
# die Attrappe den echten Zwei-Kanal-Betrieb spiegelt.
STDERR_RAUSCHEN = ('level=INFO run=fake message="llm runtime selected" '
                   'llm.provider=zai llm.model=glm-5.2')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mit-text", action="store_true",
                   help="Zuerst ein gueltiges text-Ereignis, DANN den Fehler "
                        "(Teiltext-vor-Fehler-Fall). Standard: nur der Fehler.")
    args = p.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    sys.stderr.write(STDERR_RAUSCHEN + "\n")
    sys.stderr.flush()

    if args.mit_text:
        sys.stdout.write(json.dumps(
            {"type": "text", "part": {"type": "text", "text": "Teilantwort"}}) + "\n")

    sys.stdout.write(json.dumps(FEHLER_EREIGNIS) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
