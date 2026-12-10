"""Gemeinsame Akten-Grenze fuer Anbieter-Rohtext (E6, Ticket #3297)."""

import re

# Wert 500; Quelle: gegencheck.STDERR_GRUND_MAX (bestehender Wert).
# Konsequenz: das Ursachen-Ende bleibt; Original bleibt im fluechtigen Bericht.
STDERR_GRUND_MAX = 500
_GEHEIM = re.compile(r"Bearer\s+\S+|sk-\S+|key\s*=|token\s*=|authorization", re.I)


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
