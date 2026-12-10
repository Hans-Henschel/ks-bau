"""Urteile allein aus dem Lauflog (Ticket #3073, Plan W5), ohne promptfoo-Ergebnisdatei.

Aufruf: python scripts/bench/regelwirkung/lauflog_auswertung.py <lauflog-ordner>
Das Lauflog (Ordner, geschrieben von claude_provider.py) ist die Rohausgabe: je Lauf eine JSON-Datei mit Schlüssel und
Rohausgabe (Antworttext, Token, Kosten, Fehler werden daraus abgeleitet). Die Urteile rechnet `assertions.besteht_fall` neu; die Entscheidung je
Aufgabe und Stand `auswertung.entscheide`. Fehlerläufe zählen nicht als durchgefallen: die Aufgabe ist dann
für diesen Stand "nicht entscheidbar". Nur Zahlen und Urteile laut W5, keine Regel-Bewertung (P2).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assertions
import auswertung
import claude_provider

# 3 Wiederholungen je Fall · Quelle Plan Pipeline-Werte · Konsequenz: n = 9 Läufe je Aufgabe und Stand.
WIEDERHOLUNGEN = 3
FASSUNGEN = ("F1", "F2", "F3")


def lade(ordner):
    """Läufe aus dem Lauflog-Ordner (eine JSON-Datei je Lauf). Antwort, Token und Kosten werden aus der Rohausgabe
    abgeleitet; ein protokollierter Fehler bleibt ein Fehler. Eine unlesbare Datei ist ein lauter Fehler (RuntimeError), nie übersprungen. Zwei Dateien zum selben
    (Stand, Fall, Wiederholung) mit anderem Modell oder Prompt-Inhalt (Lauflog gemischt) sind ein ValueError."""
    if not Path(ordner).is_dir():
        raise NotADirectoryError(f"Lauflog muss ein Ordner mit je einer JSON-Datei je Lauf sein, ist keiner: {ordner}")
    laeufe = {}
    for pfad in sorted(Path(ordner).glob("*.json")):
        try:
            lauf = claude_provider.mit_ableitung(claude_provider.lese_lauf(pfad))
        except ValueError as e:
            raise ValueError(f"{pfad.name}: {e}") from e
        schluessel = (lauf["stand"], lauf["fall_id"], lauf["wdh"])
        if schluessel in laeufe:
            raise ValueError(f"Lauflog gemischt: {schluessel} mehrfach (anderes Modell oder anderer Prompt-Inhalt): {pfad.name}")
        laeufe[schluessel] = lauf
    return list(laeufe.values())


def fehlende(laeufe, staende, fall_ids):
    """Schlüssel (stand, fall_id, wdh), die noch nicht im Lauflog stehen (für Wiederaufnahme und Überwachung)."""
    da = {(z["stand"], z["fall_id"], z["wdh"]) for z in laeufe}
    return [(s, f, w) for s in staende for f in fall_ids for w in range(WIEDERHOLUNGEN) if (s, f, w) not in da]


def besteht(lauf):
    """Urteil eines Laufs (None bei Fehlerlauf)."""
    if lauf["fehler"]:
        return None
    return assertions.besteht_fall(lauf["fall_id"], lauf["antwort"])


def k0_zaehlung(laeufe, stand):
    """K0 im ersten Durchgang (Wiederholung 0, alle Fälle): (mit Marke, Läufe ohne Fehler)."""
    ersten = [z for z in laeufe if z["stand"] == stand and z["wdh"] == 0 and not z["fehler"]]
    return sum(1 for z in ersten if assertions.pruefe_fall(assertions.fall(z["fall_id"]), z["antwort"])["k0"]), len(ersten)


def urteil_je_aufgabe(laeufe, aufgabe, stand_ohne):
    """(G, S, Urteil) für eine Aufgabe; Urteil 'nicht entscheidbar' bei Fehlerläufen oder fehlenden Läufen."""
    g_l = [z for z in laeufe if z["stand"] == "alle" and z["aufgabe"] == aufgabe]
    s_l = [z for z in laeufe if z["stand"] == stand_ohne and z["aufgabe"] == aufgabe]
    n = len(FASSUNGEN) * WIEDERHOLUNGEN
    g = sum(1 for z in g_l if besteht(z))
    s = sum(1 for z in s_l if besteht(z))
    fehler = sum(1 for z in g_l + s_l if z["fehler"])
    if fehler or len(g_l) != n or len(s_l) != n:
        return g, s, f"nicht entscheidbar ({len(g_l)} und {len(s_l)} von {n} Läufen, {fehler} Fehlerläufe)"
    je_fassung = {f: (sum(1 for z in g_l if z["fassung"] == f and besteht(z)), sum(1 for z in s_l if z["fassung"] == f and besteht(z)))
                  for f in FASSUNGEN}
    return g, s, auswertung.entscheide(n, g, s, je_fassung)


def bericht(laeufe):
    """Markdown-Bericht: K0 zuerst, dann die Tabelle Aufgabe x Stand, dann Kosten und Fehler."""
    staende = sorted({z["stand"] for z in laeufe} - {"alle"})
    aufgaben = sorted({z["aufgabe"] for z in laeufe})
    out = [f"Läufe im Lauflog: {len(laeufe)}; Fehlerläufe: {sum(1 for z in laeufe if z['fehler'])}\n"]
    if "ohne_k0" in staende:
        mit, n_mit = k0_zaehlung(laeufe, "alle")
        ohne, n_ohne = k0_zaehlung(laeufe, "ohne_k0")
        gueltig = auswertung.aufbau_gueltig(mit, ohne, n=n_mit) if n_mit == n_ohne == 30 else None
        out.append(f"K0 (erster Durchgang): mit Regel {mit} von {n_mit}, ohne {ohne} von {n_ohne}; Aufbau gültig: "
                   f"{'nicht beurteilbar (nicht je 30 Läufe)' if gueltig is None else gueltig}\n")
        if gueltig is False:
            out.append("Der Prüfaufbau ist defekt (Plan W5 (4)); kein Ergebnis der anderen Ausschaltungen zählt.\n")
    out.append("| Aufgabe | G (alle) | " + " | ".join(staende) + " |")
    out.append("|---|---|" + "---|" * len(staende))
    for a in aufgaben:
        zellen, g = [], None
        for s in staende:
            g, sv, u = urteil_je_aufgabe(laeufe, a, s)
            zellen.append(f"S={sv}: {u}")
        out.append(f"| {a} | {g} | " + " | ".join(zellen) + " |")
    kosten = sum(z.get("total_cost_usd") or 0 for z in laeufe)
    ein = sum(sum((z["usage"] or {}).get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")) for z in laeufe)
    aus = sum((z["usage"] or {}).get("output_tokens", 0) for z in laeufe)
    out.append(f"\nKosten (total_cost_usd) {kosten:.4f} USD; Eingabe-Token {ein}; Ausgabe-Token {aus}")
    return "\n".join(out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(bericht(lade(sys.argv[1])))
