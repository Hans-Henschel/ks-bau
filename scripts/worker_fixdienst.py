"""W-FIX-8 #4829: nur lesender Adapter vom Zaehlweg zum Worker-Starter.

Der einmalige Grundstand reist im vorhandenen worker-stand mit; nur der Starter
entscheidet anhand des letzten Berichts, welche spaeteren Faelle neu sind.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixdienst_zaehlen


def zahlen_text(bericht: dict) -> str:
    """Nur Zahlen und Luecken, keine langen Kennungslisten."""
    stand = bericht["stand"]
    z = [f"Stand: origin/main={stand['origin_main']} kopf={stand['kopf']}"]
    if stand["origin_main"] != stand["kopf"]:
        z.append("Hauptordner liest einen aelteren Akten-Stand als origin/main.")
    for art, a in bericht["akten"].items():
        z.append(f"Akte {art}: gesamt={a['gesamt']} geloest={a['geloest']} "
                 f"abgezogen={a['abgezogen']} unsortiert={a['unsortiert']}")
        ohne = a["unsortiert"] - len(a["unsortiert_kennungen"])
        if ohne > 0:
            z.append(f"LUECKE: Akte {art}: {ohne} unsortierte Bloecke ohne Kennung, nicht einzeln gemeldet")
    af = bericht["ausfall"]
    z.append(f"Ausfall: zeilen={af['zeilen']} ohne_bild={af['ohne_bild']}")
    for tag in af["je_tag"]:
        z.append("Tag " + " ".join(f"{k}={v}" for k, v in tag.items()))
    z.append("Ausfall mittel_je_tag: " + " ".join(f"{k}={v}" for k, v in af["mittel_je_tag"].items()))
    ft = bericht["fix_tickets"]
    g = bericht["gesamt_unsortiert"]
    z.append(f"Fix-Tickets: anzahl={ft['anzahl']} unsortiert={g['fix_tickets']}")
    for p in bericht["park_treffer"]:
        z.append(f"Park {p['gruppe']}: altbestand={p['altbestand']} treffer={len(p['treffer'])}")
    z.append(f"Gesamt unsortiert: summe={g['summe']} "
             f"akten={g['akten']} fix_tickets={g['fix_tickets']} ausfall_ohne_bild={g['ausfall_ohne_bild']}")
    z.extend(f"LUECKE: {text}" for text in bericht["luecken"])
    return "\n".join(z)


def _grundstand(stand):
    """Merkzettel ist eine Systemgrenze: beschaedigte Daten nie als Erstlauf lesen."""
    try:
        if not isinstance(stand, dict) or not isinstance(stand.get("grundstand"), str):
            raise TypeError
        kennungen = json.loads(stand["grundstand"])
        if not isinstance(kennungen, list) or any(not isinstance(k, str) for k in kennungen):
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise fixdienst_zaehlen.ZaehlFehler("Grundstand unlesbar") from exc
    return set(kennungen)


def adaptieren(bericht: dict, stand: dict | None = None) -> dict:
    """Reine Verdrahtung: Kennungen zusammenfuehren, Grundstand ausnehmen."""
    grundstand = _grundstand(stand) if stand is not None else None
    kandidaten = {}

    def fall(kennung, art, text):
        if kennung in kandidaten:
            kandidaten[kennung]["text"] += "; " + text
        else:
            kandidaten[kennung] = {"kennung": kennung, "art": art, "text": text}

    for art, a in bericht["akten"].items():
        for kennung in a["unsortiert_kennungen"]:
            fall(kennung, "akte", f"Akte {art}: {kennung}")
    ft = bericht["fix_tickets"]
    for ticket in ft["liste"]:
        if ticket["nummer"] not in ft["abgezogen"]:
            fall(f"#{ticket['nummer']}", "fix_ticket", ticket["titel"])
    for gruppe in bericht["park_treffer"]:
        for treffer in gruppe["treffer"]:
            fall(f"{gruppe['gruppe']} · {treffer['datei']}", "park",
                 f"Suchwort {treffer['wort']}, Zeilen {treffer['zeilen']}")
    klartext = zahlen_text(bericht)
    if grundstand is None:
        staende = {"grundstand": json.dumps(sorted(kandidaten), ensure_ascii=True)}
        melden = []
        klartext = (f"Erstlauf: Grundstand {len(kandidaten)} unsortiert, nicht einzeln gemeldet\n" + klartext)
    else:
        staende = {"grundstand": stand["grundstand"]}
        melden = [kandidaten[k] for k in sorted(kandidaten) if k not in grundstand]
    return {
        "melden": melden,
        "uebersprungen": [],
        "warnungen": [{"text": f"Triage-Zeile ungueltig (Kommentar {u['kommentar']}): {u['zeile']}"}
                      for u in bericht["triage"]["ungueltig"]],
        "klartext": klartext,
        "staende": staende,
    }


def main(argv=None, zaehlen=None) -> int:
    parser = argparse.ArgumentParser(description="Nur lesender Fixdienst-Adapter")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--nur-pruefen", action="store_true", help="liest ohnehin nur")
    parser.add_argument("--stand", help="worker-stand des letzten Berichts als JSON")
    args = parser.parse_args(argv)
    try:
        stand = None
        if args.stand is not None:
            try:
                stand = json.loads(args.stand)
            except ValueError as exc:
                raise fixdienst_zaehlen.ZaehlFehler("Grundstand unlesbar") from exc
            _grundstand(stand)
        # Standardwerte des Zaehlwegs: tage=7, seit=None (W-FIX-7), kein eigener Abruf.
        bericht = (fixdienst_zaehlen.zaehlen if zaehlen is None else zaehlen)()
        daten = adaptieren(bericht, stand)
    except fixdienst_zaehlen.ZaehlFehler as exc:
        print(f"ABBRUCH: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(daten, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
