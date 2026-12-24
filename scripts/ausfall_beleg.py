"""Gemeinsame Akten-Grenze fuer Anbieter-Rohtext (E6, Ticket #3297)."""

import re

# Wert 500; Quelle: gegencheck.STDERR_GRUND_MAX (bestehender Wert).
# Konsequenz: das Ursachen-Ende bleibt; Original bleibt im fluechtigen Bericht.
STDERR_GRUND_MAX = 500
_GEHEIM = re.compile(r"Bearer\s+\S+|sk-\S+|key\s*=|token\s*=|authorization", re.I)

#: W-FIX-5 (a): Protokollzeile des Werkzeugs (`... level=INFO|DEBUG ...`, meist
#: mit `timestamp=`) ist kein Abbruchgrund. Nur diese Form; neue Protokoll-Formen
#: anderer Werkzeuge bleiben als Rohtext sichtbar (bekannte Grenze).
_PROTOKOLLZEILE = re.compile(r"\blevel=(?:INFO|DEBUG)\b")
#: Fehler-Merkmal in derselben Zeile (Runde 3 R3-5): dann ist es KEIN reines
#: Protokoll und bleibt als Rohtext stehen. Der `timestamp=`-Wert wird vorher
#: entfernt (Millisekunden wie `.503` sind keine Statuszahl).
_FEHLER_MERKMAL = re.compile(r"error|fail|\b[45]\d\d\b", re.I)
_ZEITSTEMPEL = re.compile(r"\btimestamp=\S+")
#: Messfelder tragen Zahlen, die wie ein HTTP-Status aussehen (`http.span=423`,
#: `durationMs=547`), aber keine sind (#5345). `http.status=` und `status=`
#: stehen NICHT hier und bleiben Fehler-Merkmal.
_MESSFELD = re.compile(r"\bhttp\.span=\S+|\bdurationMs=\S+")


def ist_protokollzeile(zeile):
    return (_PROTOKOLLZEILE.search(zeile) is not None
            and _FEHLER_MERKMAL.search(
                _MESSFELD.sub("", _ZEITSTEMPEL.sub("", zeile))) is None)


def stderr_auszug(text, maximum):
    """Letzte `maximum` Zeichen — angeschnittener Protokoll-Rest entfaellt (#5345).

    Liegt der Schnitt mitten in einer Zeile und ist die VOLLSTAENDIGE Zeile eine
    Protokollzeile (`ist_protokollzeile`), entfaellt ihr Rest bis einschliesslich
    Zeilenumbruch. Sonst ist der Auszug zeichengleich zu `text[-maximum:]` — auch
    bei einer einzigen ueberlangen Zeile, an jeder Zeilengrenze (LF: vor oder nach
    "\n"; CRLF: vor "\r\n", zwischen "\r" und "\n" oder nach "\n") und bei einer
    angeschnittenen Fehlerzeile."""
    text = str(text or "")
    if maximum <= 0:
        return ""
    auszug = text[-maximum:]
    if len(text) <= maximum:
        return auszug
    start = len(text) - maximum
    # #5345 Runde 2 (R3-5): Windows-stderr traegt "\r\n". Jede Zeilengrenze haelt
    # den Auszug zeichengleich: die Zeile davor ist vollstaendig, es ist kein
    # Zeileninhalt angeschnitten, und ein vollstaendiger Zeilentrenner darf nicht
    # entfallen (Einwand Runde 1: Schnitt unmittelbar vor "\n" bzw. "\r\n").
    if text[start - 1] == "\n" or text[start] == "\n":
        return auszug
    if text[start - 1] == "\r" and text[start] == "\n":
        return auszug
    if text[start] == "\r" and text[start + 1:start + 2] == "\n":
        return auszug
    if text.count("\n") + (0 if text.endswith("\n") else 1) <= 1:
        return auszug   # eine einzige (ueberlange) Zeile: unveraendert
    nl = text.find("\n", start)
    zeilen_start = text.rfind("\n", 0, start) + 1
    ende = len(text) if nl == -1 else nl
    if ist_protokollzeile(text[zeilen_start:ende]):
        return "" if nl == -1 else text[nl + 1:]
    return auszug


def ohne_hinweise(text):
    """S1-1 ist Lauf-Hinweis, kein Anbieter-Fehler."""
    return "\n".join(z for z in str(text or "").splitlines()
                     if not z.lstrip().startswith(("HINWEIS (S1-1)", "[S1-1]"))).strip()


def schwaerze(text):
    """Ganze Zeile verwerfen, bevor gekuerzt oder Markdown erzeugt wird."""
    return "\n".join("[geschwärzt]" if _GEHEIM.search(z) else z
                     for z in ohne_hinweise(text).splitlines())


def akten_text(text):
    sauber = schwaerze(text)
    n = len(ohne_hinweise(text))
    gekuerzt = len(sauber) > STDERR_GRUND_MAX
    ende = sauber[-STDERR_GRUND_MAX:]
    # Ein Leerzeichen pro Zeilenwechsel: keine mehrzeilige Tabellenzeile und
    # keine durch HTML-Escaping nachtraeglich verlaengerte Rohtext-Zelle.
    return ende.replace("\n", " "), ("gekürzt, %d Zeichen" % n if gekuerzt else "")
