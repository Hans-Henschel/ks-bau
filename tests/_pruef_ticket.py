"""Ticket-Attrappe fuer den Pruef-Kommentar (#3187 W5).

Produktive Freigabe-Wege des Graphen speichern ihre Urteile als Kommentar am
Ticket. Tests ersetzen dafuer nur die Systemgrenze: die Ticket-Nummer des
Arbeitsordners und `ticket_sitzung._gh` (Kommentare im Speicher, kein Netz).
Der Versandweg `pruefung_senden` selbst laeuft echt; der Nachtrag (`gh api`)
wirkt auf dieselben Kommentare.
"""
import json
from pathlib import Path


def pruef_ticket_attrappe(monkeypatch, gp, nr="77"):
    """Gibt die Liste der gespeicherten Kommentare zurueck (wird fortgeschrieben).
    `nr=None`: der Test fuehrt einen echten Ticket-Ordner, nur `gh` wird ersetzt."""
    import ticket_sitzung as ts

    kommentare = []

    ticket = nr or "77"

    def gh(*args, **kwargs):
        if args[:1] == ("api",):
            pfad = next(a for a in args if "issues/comments/" in a)
            k = next(k for k in kommentare if k["id"] == pfad.rsplit("/", 1)[1])
            if "PATCH" in args:
                daten = Path(args[args.index("--input") + 1]).read_text(encoding="utf-8")
                k["body"] = json.loads(daten)["body"]
            return json.dumps({"body": k["body"],
                               "issue_url": "https://x/repos/o/r/issues/%s" % ticket})
        if args[:2] == ("issue", "view") and args[-1] == "comments":
            return json.dumps({"comments": kommentare})
        if args[:2] == ("issue", "comment") and "--body-file" in args:
            text = Path(args[args.index("--body-file") + 1]).read_text(encoding="utf-8")
            kid = str(len(kommentare) + 1)
            url = "https://github.com/o/r/issues/%s#issuecomment-%s" % (ticket, kid)
            kommentare.append({"id": kid, "url": url, "body": text})
            return url + "\n"
        raise RuntimeError("Test-Sperre: unerwarteter gh-Aufruf %r" % (args[:3],))

    monkeypatch.setattr(ts, "_gh", gh)
    if nr is not None:
        monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda wurzel: (nr, ""))
    return kommentare
