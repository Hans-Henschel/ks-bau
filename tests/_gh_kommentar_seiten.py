"""#5423: Nur Testdaten-Uebersetzung von alten gh-Attrappen auf REST-Seiten."""
import json
from functools import wraps
import re


def rest_antwort(args, daten, *, kommentar_api=False):
    """Aus bisherigen body/comments-Daten REST-Kopf oder eine Seite bauen.

    Rohe REST-Kommentare bleiben unveraendert (auch absichtlich defekte Pflichtfelder).
    Fehlende technische IDs/Links in alten issue-view-Fixtures werden hier erzeugt.
    """
    if kommentar_api:
        if not isinstance(daten, list):
            return daten
        kommentare = []
        for teil in daten:
            kommentare.extend(teil if isinstance(teil, list) else [teil])
        body = ""
    else:
        if not isinstance(daten, dict):
            return daten
        body = daten.get("body")
        kommentare = daten.get("comments")
    if not isinstance(kommentare, list):
        return {"body": body, "comments": kommentare}
    if "/comments?" not in args[1]:
        return {"body": body, "comments": len(kommentare)}
    nummer = int(args[1].split("page=")[-1])
    aus = []
    for i, c in enumerate(kommentare, 1):
        if kommentar_api or not isinstance(c, dict):
            # #5423: rohe REST-Attrappen hatten bislang nur numerische IDs;
            # Text-Leser brauchen zusaetzlich die Node-Kennung wie issue view.
            aus.append(dict(c, node_id=c.get("node_id", str(c.get("id", ""))))
                       if isinstance(c, dict) else c)
            continue
        kid = c.get("id", i)
        # #5423: issue-view-Kennungen sind Nodes; REST hat beide Kennungsformen.
        aus.append({"id": kid, "node_id": c.get("node_id", str(kid)),
                    "created_at": c.get("createdAt", "2026-12-24T00:00:00Z"),
                    "body": c.get("body"), "html_url": c.get("url", "https://example.test/#issuecomment-%s" % kid),
                    "user": c.get("author")})
    return aus[(nummer - 1) * 100:nummer * 100]


def kein_eltern():
    """Grund von `halte_tafel._gh` fuer GitHubs 404 an `/parent` bei einem Ticket ohne Eltern."""
    from halte_tafel import GhGrund
    return GhGrund("gh endete mit Exit 1: gh: No parent issue found (HTTP 404)", "404")


def seiten_gh(alt, *, kommentar_api=False):
    """Alte Test-Naht weiterverwenden; kein Netz, keine Aenderung an Erwartungen."""
    @wraps(alt)
    def gh(args, zeit, eingabe=None):
        if args[0] == "api" and re.fullmatch(r"repos/[^/]+/[^/]+/issues/\d+/parent", args[1]):
            return None, kein_eltern()  # #6418: die alten Testdaten kennen keine Eltern-Tickets
        if args[0] != "api" or not re.fullmatch(r"repos/[^/]+/[^/]+/issues/[^/?]+(?:/comments\?per_page=100&page=\d+)?", args[1]):
            return alt(args, zeit, eingabe)
        nr = args[1].split("/issues/")[1].split("/")[0]
        if kommentar_api:
            pfad = args[1].split("/issues/")[0] + "/issues/" + nr + "/comments?per_page=100"
            alte_args = ["api", pfad, "--paginate", "--slurp"]
        else:
            alte_args = ["issue", "view", nr, "--json", "body,comments"]
        roh, grund = alt(alte_args, zeit, eingabe)
        if roh is None:
            return roh, grund
        try:
            daten = json.loads(roh)
        except ValueError:
            return roh, grund
        return json.dumps(rest_antwort(args, daten, kommentar_api=kommentar_api)), grund
    return gh
