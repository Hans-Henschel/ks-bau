#!/usr/bin/env python3
"""Qwen/Opus fallweise anzeigen; Bewertung und Protokoll-Lesen bleiben im Messlaeufer."""
import argparse
import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gobias"))
import gobias_messung as gm

# Wert 131072 · Quelle Hans 2026-11-05, Issue #1292 · Konsequenz: Fenster-Marke.
FENSTER = 131072
# Wert 16384 · Quelle pi/docs/compaction.md:35 · Konsequenz: an_schwelle ab 114688.
RESERVE = 16384
# Wert 0.01 relativ · Quelle ⚠ BAUCH: Praxisbeleg (d), 196990/195583 (0,7 %).
# Konsequenz: nur Befund-Text; keine Zahl wird ersetzt, keine Cache-Rechnung.
GEGENPROBE_TOLERANZ = 0.01


def _ohne_token(v):
    """Wahres pi-Verbrauchsobjekt traegt `anfragen`; sonst nur `token_grund`."""
    return v.get("anfragen") is None


def fenster_marke(v):
    sl = v.get("server_log") or {}
    if (v.get("ueberlauf_fehler", 0) > 0
            or (sl.get("ueberlauf") and not sl.get("abgeschnitten"))):
        return "ueberlauf"
    if sl.get("abgeschnitten", 0) > 0:
        return "server_abgeschnitten"
    # Kein pi-Verbrauch: keine Fenster-Aussage, kein stilles "frei". Ein
    # Server-Signal oben hat Vorrang, weil es auch ohne pi-Usage belegt ist.
    if _ohne_token(v):
        return "token_fehlt"
    if v.get("verdichtungen"):
        return "verdichtet"
    if v.get("laenge_stopps", 0) > 0:
        return "ausgabe_abgeschnitten"
    if v.get("spitze_kontext") is not None and v["spitze_kontext"] >= FENSTER - RESERVE:
        return "an_schwelle"
    return "frei"


def _zelle(wert):
    return "–" if wert is None else str(wert).replace("|", "\\|").replace("\n", " ")


def _summe(werte):
    werte = [w for w in werte if w is not None]
    return sum(werte) if werte else None


def _plus(v, *felder):
    return sum(v[k] for k in felder) if all(v.get(k) is not None for k in felder) else None


def _token(wert, v):
    text = _zelle(wert)
    if v.get("token_vollstaendig") is False:
        text += " (unvollst.: {})".format(", ".join(v.get("token_luecken") or []))
    return text


def _befund(v):
    sl = v.get("server_log") or {}
    befunde = []
    if _ohne_token(v):
        befunde.append("kein pi-Verbrauch: {}".format(
            v.get("token_grund") or "pi_verbrauch fehlt"))
    pi_n = _plus(v, "anfragen", "verdichtung_laeufe")
    if sl.get("anfragen") is not None and pi_n is not None and sl["anfragen"] != pi_n:
        befunde.append(f"Server {sl['anfragen']} / pi {pi_n}")
    frisch, server = v.get("eingabe"), sl.get("tokens_neu_verarbeitet")
    if frisch is not None and server is not None and abs(server - frisch) > (
            GEGENPROBE_TOLERANZ * abs(frisch)):
        befunde.append(f"Gegenprobe frisch: Server {server} / pi {frisch} (> 1 % relativ zu pi)")
    if fenster_marke(v) == "ueberlauf":
        befunde.append("Überlauf-Prompt pi {} / Server {}".format(
            _zelle(v.get("ueberlauf_prompt_max")), _zelle(sl.get("ueberlauf_prompt_max"))))
    return "; ".join(befunde) or "–"


def _verdichtung(v):
    token = _plus(v, "verdichtung_eingabe", "verdichtung_cache_lesen",
                  "verdichtung_cache_schreiben", "verdichtung_ausgabe")
    return _token(v.get("verdichtung_laeufe"), v) + "/" + _token(token, v)


def _summen(name, saetze, qwen):
    vs = [s.get("verbrauch") or {} for s in saetze]
    felder = ("eingabe", "cache_schreiben", "cache_lesen", "ausgabe")
    voll = [v for v in vs if all(v.get(k) is not None for k in felder)
            and (not qwen or v.get("token_vollstaendig") is True)]
    dauer = [s["dauer_s"] for s in saetze if s.get("dauer_s") is not None]
    frisch = _summe(v["eingabe"] if qwen else v["eingabe"] + v["cache_schreiben"]
                     for v in voll)
    cache = _summe(v["cache_lesen"] for v in voll)
    ausgabe = _summe(v["ausgabe"] for v in voll)
    gesamt = _summe(sum(v[k] for k in felder) for v in voll)
    text = ("- {}: Aufrufe {}; Dauer Summe {} s / Median {} s (erfasst bei {}); "
            "Token frisch {} / Cache {} / Ausgabe {} / gesamt {}; "
            "erfasst bei {}, unvollständig {}; Kosten {}."
            .format(name, len(saetze), _zelle(_summe(dauer)),
               _zelle(median(dauer) if dauer else None), len(dauer),
               _zelle(frisch), _zelle(cache), _zelle(ausgabe), _zelle(gesamt),
               len(voll), len(vs) - len(voll), "0 (lokal)" if qwen else
               _zelle(_summe(v.get("kosten_usd") for v in vs)) + " USD"))
    if qwen:
        text += " Davon Verdichtung: Läufe {} / Token {}.".format(
            _zelle(_summe(v.get("verdichtung_laeufe") for v in voll)),
            _zelle(_summe(_plus(v, "verdichtung_eingabe", "verdichtung_cache_lesen",
                                 "verdichtung_cache_schreiben", "verdichtung_ausgabe")
                           for v in voll)))
    return text


def gegenueberstellung(qwen, opus):
    # Keine eigene Endgueltig-/Zweitbewertungs-Logik, genau der bestehende Leseweg.
    q, o = [gm.pr2_endgueltig(gm.pr2_entscheide_anwenden(
        gm.lese_jsonl(p), gm.pr2_entscheide_laden(p))) for p in (qwen, opus)]
    kopf = ["Fall", "wdh", "Soll", "Urteil Q", "Ergebnis Q (kat)", "Urteil O",
            "Ergebnis O", "s Q", "s O", "frisch Q", "Cache Q", "Ausgabe Q",
            "frisch O", "Cache O", "Ausgabe O", "Verdichtung Q (Läufe/Token)",
            "Spitze Q pi", "Spitze Q Server", "Anfragen Q pi", "Anfragen Q Server",
            "Fenster-Marke", "Befund"]
    zeilen = ["# Qwen / Opus – Gegenüberstellung", "",
        "FENSTER = 131072 · Quelle: Hans 2026-11-05, Issue #1292 · Konsequenz: Fenster-Marke.",
        "RESERVE = 16384 · Quelle: pi/docs/compaction.md:35 · Konsequenz: an_schwelle ab 114688.",
        ("GEGENPROBE_TOLERANZ = 0.01 relativ zu pi · Quelle: ⚠ BAUCH aus dem Zählpaar "
         "196990/195583 im Praxisbeleg (d), 0,7 % · Konsequenz: nur Befund, keine Korrektur."),
        ("Marke token_fehlt = kein gültiges pi-Verbrauchs-Objekt (nur token_grund) · "
         "Quelle: B2/Bau-Auftrag · Konsequenz: keine Fenster-Aussage, Satz steht unter "
         "Unvollständige Token-Maße."),
        ("Summen über endgültige Sätze; fehlende Zahlen bleiben –. Statistik und "
         "bereinigte Wertung: pruefreihe-auswerten / pruefreihe-vergleich."), "",
        "| " + " | ".join(kopf) + " |", "| " + " | ".join("---" for _ in kopf) + " |"]
    fenster, luecken = [], []
    for key in sorted(q.keys() | o.keys()):
        qs, os = q.get(key, {}), o.get(key, {})
        v, ov = qs.get("verbrauch") or {}, os.get("verbrauch") or {}
        sl = v.get("server_log") or {}
        marke = fenster_marke(v) if qs else "–"
        roh = [key[0], key[1], qs.get("soll", os.get("soll")), qs.get("predicted"),
               qs.get("kat"), os.get("predicted"), os.get("kat"), qs.get("dauer_s"),
               os.get("dauer_s")]
        zellen = [_zelle(x) for x in roh]
        zellen += [_token(v.get(k), v) for k in ("eingabe", "cache_lesen", "ausgabe")]
        zellen += [_zelle(_plus(ov, "eingabe", "cache_schreiben")),
                   _zelle(ov.get("cache_lesen")), _zelle(ov.get("ausgabe")),
                   _verdichtung(v), _token(v.get("spitze_kontext"), v),
                   _zelle(sl.get("max_prompt_tokens")),
                   _token(_plus(v, "anfragen", "verdichtung_laeufe"), v),
                   _zelle(sl.get("anfragen")), marke, _befund(v)]
        zeilen.append("| " + " | ".join(zellen) + " |")
        if qs and marke not in ("frei", "token_fehlt"):
            fenster.append("- {} wdh {}: {}; pi Kontext {} / Prompt {} / Überlauf-Prompt {}; "
                            "Server Prompt {} / Überlauf-Prompt {} / Überlauf {} / abgeschnitten {}; "
                           "Verdichtung {}; Länge-Stopps {}."
                           .format(key[0], key[1], marke, _zelle(v.get("spitze_kontext")),
                              _zelle(v.get("spitze_prompt")), _zelle(v.get("ueberlauf_prompt_max")),
                               _zelle(sl.get("max_prompt_tokens")),
                               _zelle(sl.get("ueberlauf_prompt_max")), _zelle(sl.get("ueberlauf")),
                              _zelle(sl.get("abgeschnitten")), _verdichtung(v),
                              _zelle(v.get("laenge_stopps"))))
        if qs:
            if _ohne_token(v):
                luecken.append("- {} wdh {}: kein gültiger pi-Verbrauch ({}); "
                               "Fenster nicht bewertet".format(
                                   key[0], key[1], v.get("token_grund") or "pi_verbrauch fehlt"))
            elif v.get("token_vollstaendig") is False:
                luecken.append("- {} wdh {}: {}".format(key[0], key[1],
                                                    ", ".join(v.get("token_luecken") or [])))
    zeilen += ["", "## Summen je Modell", "", _summen("Qwen", list(q.values()), True),
               _summen("Opus", list(o.values()), False), "",
               "## Abgeschnittene/Fenster-Fälle", "", *(fenster or ["Keine."]), "",
               "## Unvollständige Token-Maße", "", *(luecken or ["Keine."]), ""]
    return "\n".join(zeilen)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qwen", required=True, type=Path)
    parser.add_argument("--opus", required=True, type=Path)
    parser.add_argument("--ziel", required=True, type=Path)
    args = parser.parse_args(argv)
    # Fehlende Quelle nicht als leeres Protokoll (0 Aufrufe) ausgeben.
    for p in (args.qwen, args.opus):
        if not p.is_file():
            parser.error(f"Quelle fehlt: {p}")
    # Ausschliesslich die Ziel-Datei schreiben, niemals Quellen ueberschreiben.
    quellen = [args.qwen, args.opus]
    quellen += [p.with_name(p.stem + "_stellen.json") for p in quellen]
    if args.ziel.resolve() in {p.resolve() for p in quellen}:
        parser.error("Ziel darf keine Quelldatei sein")
    args.ziel.write_text(gegenueberstellung(args.qwen, args.opus), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
