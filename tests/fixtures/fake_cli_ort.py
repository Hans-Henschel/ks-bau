#!/usr/bin/env python3
"""fake_cli_ort — sagt, WO er steht, und schreibt genau dorthin.

Der deterministische Nachweisweg fuer die Abnahme von S1-1
(`SYS-BAUSYSTEM-01`): *„ein Lauf in einem Wegwerf-Verzeichnis schreibt dorthin
UND steht dort"*. Beides wird hier belegbar gemacht, ohne ein echtes fremdes
CLI zu starten:

  * er gibt sein Arbeitsverzeichnis im Modelltext aus (`ORT=<cwd>`),
  * er legt dort eine Datei `ort_beleg.txt` mit demselben Pfad an,
  * er gibt seine eigenen Argumente aus (`ARGV=…`), damit ein Test sieht,
    welche Schalter der Adapter angehaengt hat.

Er liest stdin leer (wie die echten CLIs es tun) und endet mit Exit 0.

W-NEUTRAL-M6-2 (sichtbare Migration, Befund „vorbestehend rot"): seit
SYS-HERKUNFT-01 E2 wertet der Adapter cli=opencode-Ausgabe ALS STRUKTURIERTEN
Strom (JSONL, `--format json`) — der bisherige nackte Klartext auf stdout war
fuer den Zeilen-Typer untypbar und endete fail-closed als
`opencode_unbekanntes_ereignis`/`run_error` (belegt: die drei ort-Tests waren
am HEAD vor M6-2 rot). Die Attrappe spricht jetzt dasselbe Protokoll wie
`fake_cli_ruhig_struct.py`: GENAU EINE getypte `type:"text"`-JSONL-Zeile, deren
`part.text` die ORT=/ARGV=-Zeilen traegt — der Vertragsinhalt (wo steht er,
wo schreibt er, was trug er) bleibt unveraendert.
"""
import json
import os
import sys


def main():
    try:
        sys.stdin.read()
    except OSError:
        pass
    ort = os.getcwd().replace("\\", "/")
    try:
        with open(os.path.join(ort, "ort_beleg.txt"), "w", encoding="utf-8") as fh:
            fh.write(ort)
    except OSError as exc:                       # laut, nicht still
        sys.stderr.write("fake_cli_ort: schreiben fehlgeschlagen: %s\n" % exc)
        return 1
    text = "ORT=%s\nARGV=%s\n" % (ort, " ".join(sys.argv[1:]))
    ereignis = {"type": "text", "sessionID": "ses_fake_cli_ort",
                "part": {"type": "text", "text": text}}
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass
    sys.stdout.write(json.dumps(ereignis) + "\n")
    # W-MW-9: the location replay must end like a complete native run.
    sys.stdout.write(json.dumps({"type": "step_finish", "sessionID": "ses_fake_cli_ort",
                                "part": {"reason": "stop"}}) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
