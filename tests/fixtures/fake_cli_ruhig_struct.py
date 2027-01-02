#!/usr/bin/env python3
"""fake_cli_ruhig_struct — der GESUNDE Langlaeufer in STRUKTURIERTER Fassung.

Schwester von `fake_cli_ruhig.py` (der nackte Punkte schreibt), aber fuer die
opencode-Auswerter-Achse seit SYS-HERKUNFT-01: statt der roh-Bytes, die der
strukturierte Parser als `KIND_UNKNOWN` fail-closed verwirft, gibt diese
Attrappe einen GUELTIGEN strukturierten opencode-Erfolgs-Strom aus — eine
getypte `type:"text"`-JSONL-Zeile mit nativem `step_finish(stop)` danach.
`_opencode_ereignis_aus_zeile` wertet die Textzeile als
`KIND_MODEL_TEXT` / `SOURCE_MODEL` und legt sie in `raw_output`. Damit ist stdout nicht leer, der
`lauf_unauswertbar`-Merker wird NICHT gesetzt, und der Lauf erreicht regulaer
`EX_OK` mit `run_status == "ok"`.

Wie das ruhige Vorbild: kein OTEL-Dienst-Zwang, kein Selbst-Warten auf eine
Zeitachse, keine Fehler-Signatur. Die Zeit-Argumente (`--dauer`/`--takt`/
`--zeichen`) werden akzeptiert und bewusst IGNORIERT — so bleibt die
KS_FAKE_CLI_ARGS-Naht des Test-Helfers unveraendert nutzbar. Feld-treu zur
belegten opencode-Textzeile (top-level `type:"text"`, `part.type:"text"`,
`part.text`).
"""
import argparse
import json
import sys

# Feld-treue Minimalfassung einer gueltigen opencode-Textzeile: top-level
# `type:"text"` mit `part.text` -> KIND_MODEL_TEXT (cli_adapter.py:1292-1294).
TEXT_EREIGNIS = {
    "type": "text",
    "sessionID": "ses_fake_ruhig_struct",
    "part": {"type": "text", "text": "OK"},
}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    # Bewusst akzeptiert-und-ignoriert, damit der Test-Helfer dieselbe
    # KS_FAKE_CLI_ARGS-Zeile (--dauer/--takt) unveraendert reichen kann.
    p.add_argument("--dauer", type=float, default=0.0)
    p.add_argument("--takt", type=float, default=0.0)
    p.add_argument("--zeichen", default=".")
    p.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(json.dumps(TEXT_EREIGNIS) + "\n")
    # W-MW-9: a successful reply needs its native completion, not just text.
    sys.stdout.write(json.dumps({"type": "step_finish",
                                "sessionID": TEXT_EREIGNIS["sessionID"],
                                "part": {"reason": "stop"}}) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
