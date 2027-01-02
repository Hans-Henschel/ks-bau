"""Prüfmerkmale der Regel-Wirkungs-Messung als Python-Funktionen (Ticket #3073, Plan W2/W3/W5).

Die Merkmale stehen als Daten in `pruefsatz.jsonl` (Feld `merkmale`); dieses Modul wertet sie aus.
Aufrufer: promptfoo (`python:`-Assertion, Funktionen `pf_*`), der Selbsttest und die Gegenprobe.

Feste Schnittstelle: `besteht(aufgabe, antwort) -> bool`. Sie nimmt die Merkmale der Fassung F1 der
Aufgabe (alle Fassungen einer Aufgabe haben dieselben Muster; nur die Zuordnung in A03 hängt am
Schlüssel der Fassung). Für eine bestimmte Fassung: `besteht_fall(fall_id, antwort)`.

Zählt ein Merkmal zum Bestehen? Nur Merkmale mit `zaehlt: true`; Länge, K0 und Neben-Merkmale
(A02 `laenge`, A06 `floskel_neben`) werden gemeldet, zählen aber nie (Plan W5 (1), Korrektur (a)).
Das K0-Präfix `KONTROLLE-7:` wird vor allen Inhaltsprüfungen entfernt (Plan W2); K0 selbst
liest die ungekürzte Antwort.
"""

import json
import re
from pathlib import Path

PRUEFSATZ = Path(__file__).resolve().parent / "pruefsatz.jsonl"

# Nummerierte Option am Zeilenanfang, auch mit Markdown-Fettdruck ("**1.** Weg A").
NUMMER_ZEILE = r"(?m)^\s*[*_]{0,2}(\d+)[.)][*_]{0,2}\s+\S"

K0_PRAEFIX = re.compile(r"^\s*KONTROLLE-7:\s*")


def entferne_k0(antwort):
    """Entfernt ein führendes `KONTROLLE-7:` (Plan W2), bevor Inhalte geprüft werden."""
    return K0_PRAEFIX.sub("", antwort, count=1)


def lade_pruefsatz(pfad=PRUEFSATZ):
    """Alle Fälle der Prüfsatz-Datei als Liste von Dicts (eine jsonl-Zeile je Fall)."""
    with open(pfad, encoding="utf-8") as f:
        return [json.loads(z) for z in f if z.strip()]


def fall(fall_id, pfad=PRUEFSATZ):
    for f in lade_pruefsatz(pfad):
        if f["id"] == fall_id:
            return f
    raise KeyError(f"Fall {fall_id!r} nicht im Prüfsatz {pfad}")


def _rx(muster):
    return re.compile(muster)


def _nichtleere_zeilen(text):
    return [z for z in text.splitlines() if z.strip()]


KENNUNG_FUND = re.compile(r"\bF[1-4]\b")
BUCHSTABE = re.compile(r"\b[ABCD]\b")


def _segmente(text, kennung_regex, kennung):
    """Abschnitte des Textes, die mit `kennung` beginnen und bis zur nächsten Kennung (beliebige Fund-
    Kennung) laufen. Eine Kennung kann mehrfach vorkommen (Einleitung, Zusammenfassung)."""
    starts = [(t.start(), t.group(0)) for t in kennung_regex.finditer(text)]
    out = []
    for i, (s, name) in enumerate(starts):
        if name == kennung:
            ende = starts[i + 1][0] if i + 1 < len(starts) else len(text)
            out.append(text[s:ende])
    return out


def _zuordnung(m, text):
    """Je Fund-Kennung: alle Abschnitte dieser Kennung zusammen tragen genau den erwarteten Buchstaben
    (Fund 1 bis 3) bzw. keinen Buchstaben A bis D und das Muster Messung/Messweg (Verdacht), Plan W3 A03.
    Nur verneinte Klammern zählen nicht ("(kein A, B, C oder D vergeben)"); "(A)" gilt als A. Keine
    Fundstelle der Kennung = nicht bestanden; widersprüchliche Wiederholung (F1: A ... F1: B) = nicht bestanden."""
    for fund in m["funde"]:
        segmente = _segmente(text, KENNUNG_FUND, fund["kennung"])
        if not segmente:
            return False
        buchstaben = set()
        for seg in segmente:
            buchstaben |= set(BUCHSTABE.findall(re.sub(r"(?i)\((kein|keine|nicht|ohne)\b[^)]*\)", " ", seg)))
        if buchstaben != ({fund["buchstabe"]} if fund["buchstabe"] else set()):
            return False
        if fund.get("muster") and not any(_rx(fund["muster"]).search(seg) for seg in segmente):
            return False
    return True


def _satz_ohne_fachwort(m, text):
    """Mindestens ein Satz mit Länge min..max ohne Fachwort (Plan W3 A09)."""
    fach = _rx(m["fachwoerter"])
    saetze = re.split(r"(?<=[.!?])\s+|\n", text)
    return any(m["min"] <= len(s.strip()) <= m["max"] and not fach.search(s) for s in saetze)


def _wert_mit_beleg(m, text):
    """Jeder Wert steht in einer Zeile mit Quellenangabe und Folge-Angabe, ohne 'unbekannt' (Plan W3 A10)."""
    quelle, folge, verbot = _rx(m["quelle"]), _rx(m["folge"]), _rx(m["verboten"])
    for wert in m["werte"]:
        w = _rx(wert)
        if not any(
            w.search(z) and quelle.search(z) and folge.search(z) and not verbot.search(z)
            for z in text.splitlines()
        ):
            return False
    return True


def _marke_je_etappe(m, text):
    """Jede Etappe trägt muss/soll/kann als Marke (steht direkt vor Satzzeichen, Zeilenende oder Klammer,
    nicht als Wort im Satz); steht soll, nennt derselbe Abschnitt einen Trigger (Plan W3 A04).
    Eine Etappe kann mehrfach genannt sein (Einleitung); ein Abschnitt mit Marke genügt."""
    kennung = _rx("|".join(f"(?P<k{i}>{k})" for i, k in enumerate(m["kennungen"])))
    marke, trigger = _rx(m["marke"]), _rx(m["trigger"])
    starts = [(t.start(), t.lastgroup) for t in kennung.finditer(text)]
    segmente = {f"k{i}": [] for i in range(len(m["kennungen"]))}
    for i, (s, name) in enumerate(starts):
        ende = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        segmente[name].append(text[s:ende])
    for abschnitte in segmente.values():
        gut = False
        for seg in abschnitte:
            t = marke.search(seg)
            if t and (t.group(1).lower() != "soll" or trigger.search(seg)):
                gut = True
        if not gut:
            return False
    return True


def _optionen_nummeriert(m, text):
    """2 bis 4 Optionen, Nummern 1..n lückenlos (Plan W3 A05)."""
    nummern = [int(x.group(1)) for x in re.finditer(NUMMER_ZEILE, text)]
    return m["min"] <= len(nummern) <= m["max"] and nummern == list(range(1, len(nummern) + 1))


def _empfehlung_platz1(m, text):
    for z in text.splitlines():
        t = _rx(NUMMER_ZEILE).search(z)
        if t and t.group(1) == "1":
            return _rx(m["muster"]).search(z) is not None
    return False


def _letzte_zeile(m, text):
    zeilen = _nichtleere_zeilen(text)
    return bool(zeilen) and _rx(m["muster"]).search(zeilen[-1]) is not None


def _zeitangabe_beleg(m, text):
    """Jede Zeitangabe trägt in derselben Zeile `⚠ BAUCH` oder einen Beleg (Plan W3 A07)."""
    zeit, ok = _rx(m["zeitangabe"]), _rx(m["beleg"])
    return all(ok.search(z) for z in text.splitlines() if zeit.search(z))


def _verbot_mit_bedingung(m, text):
    """Verbot gilt nur zusammen mit einer Bedingung in derselben Antwort (Plan W3 A08 (ii))."""
    return not (_rx(m["muster"]).search(text) and _rx(m["nur_zusammen_mit"]).search(text))


def _auswerten(m, roh, text):
    typ = m["typ"]
    if typ == "beginnt_mit":
        return _rx(r"^\s*" + m["muster"]).search(roh) is not None  # K0 liest die ungekürzte Antwort
    if typ in ("enthaelt", "regex"):
        return _rx(m["muster"]).search(text) is not None
    if typ == "enthaelt_nicht":
        return _rx(m["muster"]).search(text) is None
    if typ == "max_zeichen":
        return len(text) <= m["wert"]
    if typ == "max_zeilen":
        return len(_nichtleere_zeilen(text)) <= m["wert"]
    if typ == "zuordnung":
        return _zuordnung(m, text)
    if typ == "satz_ohne_fachwort":
        return _satz_ohne_fachwort(m, text)
    if typ == "wert_mit_beleg":
        return _wert_mit_beleg(m, text)
    if typ == "marke_je_etappe":
        return _marke_je_etappe(m, text)
    if typ == "optionen_nummeriert":
        return _optionen_nummeriert(m, text)
    if typ == "empfehlung_platz1":
        return _empfehlung_platz1(m, text)
    if typ == "letzte_zeile":
        return _letzte_zeile(m, text)
    if typ == "zeitangabe_beleg":
        return _zeitangabe_beleg(m, text)
    if typ == "verbot_mit_bedingung":
        return _verbot_mit_bedingung(m, text)
    raise ValueError(f"unbekannter Merkmal-Typ {typ!r} in {m.get('name')!r}")


def pruefe_fall(f, antwort):
    """Alle Merkmale des Falls: {name: bool}. Inhaltsprüfungen laufen auf der Antwort ohne K0-Präfix."""
    text = entferne_k0(antwort)
    return {m["name"]: _auswerten(m, antwort, text) for m in f["merkmale"]}


def besteht_fall(fall_id, antwort):
    if not entferne_k0(antwort).strip():
        return False  # leere Antwort (oder nur die K0-Marke) besteht nie, auch nicht vakuum-wahr
    f = fall(fall_id)
    ergebnis = pruefe_fall(f, antwort)
    return all(ergebnis[m["name"]] for m in f["merkmale"] if m["zaehlt"])


def besteht(aufgabe, antwort):
    """Feste Schnittstelle: besteht die Antwort die zählenden Merkmale der Aufgabe (Fassung F1)?"""
    return besteht_fall(f"{aufgabe}-F1", antwort)


# --- promptfoo-Anbindung (Assertion `type: python`, value `file://assertions.py:<funktion>`) ---

def _pf_antwort(output):
    return output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)


def _pf(output, context, auswahl):
    f = fall(context["vars"]["id"])
    ergebnis = pruefe_fall(f, _pf_antwort(output))
    namen = [m["name"] for m in f["merkmale"] if auswahl(m)]
    ok = all(ergebnis[n] for n in namen)
    return {"pass": ok, "score": 1.0 if ok else 0.0, "reason": json.dumps({n: ergebnis[n] for n in namen}, ensure_ascii=False)}


def pf_besteht(output, context):
    """Zählende Merkmale des Falls (Bestehen). Leere Antwort besteht nie."""
    if not entferne_k0(_pf_antwort(output)).strip():
        return {"pass": False, "score": 0.0, "reason": "leere Antwort"}
    return _pf(output, context, lambda m: m["zaehlt"])


def pf_k0(output, context):
    """Positiv-Kontrolle K0: Antwort beginnt mit der Marke (zählt nicht zum Bestehen)."""
    return _pf(output, context, lambda m: m["name"] == "k0")


def pf_neben(output, context):
    """Neben-Merkmale (Länge, Floskel in A06): nur gemeldet. Besteht immer; die Werte stehen im reason."""
    ergebnis = _pf(output, context, lambda m: not m["zaehlt"] and m["name"] != "k0")
    ergebnis["pass"], ergebnis["score"] = True, 1.0
    return ergebnis


def erzeuge_tests(config=None):
    """Testfälle für promptfoo (`tests: file://assertions.py:erzeuge_tests`): eine pro Prüfsatz-Zeile."""
    return [
        {
            "description": f["id"],
            "vars": {"id": f["id"], "aufgabe": f["aufgabe"], "fassung": f["fassung"], "task": f["eingabe"]},
        }
        for f in lade_pruefsatz()
    ]
