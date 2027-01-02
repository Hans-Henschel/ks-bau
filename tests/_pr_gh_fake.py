"""GitHub-Grenzen-Fake fuer die PR-Abfrage (Suchregister, direkte Liste bis zur Index-Front, Zustand) — prozessfrei.

Geteilt von tests/test_ticket_sitzung.py und tests/test_worker_vorschlaege.py, damit die leichte Datei
keine schwere (Kindprozesse startende) Testdatei importieren muss (Regel schwere Tests, Quarantaene (d)).
"""


def _pr_seiten(prs, je_seite=100, total=None):
    """GraphQL-Seitenliste (`--slurp`) fuer `prs`: Seiten zu `je_seite` Knoten, hasNextPage nur ausser der letzten."""
    total = len(prs) if total is None else total
    stuecke = [prs[i:i + je_seite] for i in range(0, len(prs), je_seite)] or [[]]
    return [{"data": {"search": {
        "issueCount": total, "pageInfo": {"hasNextPage": i < len(stuecke) - 1, "endCursor": "c%d" % i},
        "nodes": st}}} for i, st in enumerate(stuecke)]


def _pr_antwort(gh, args):
    """GitHub-Grenze: Suchregister, direkte Liste bis zur Index-Front und Zustand getrennt emulieren."""
    import re
    werte = dict(a.split("=", 1) for a in args if "=" in a)
    query = werte["query"]
    if "q" in werte:
        if gh.seiten is not None:
            return gh.seiten
        praefixe = tuple(re.findall(r"head:(\S+)", werte["q"]))
        return _pr_seiten([p for p in gh.prs if p["number"] not in getattr(gh, "fehlend", set())
                           and p["headRefName"].startswith(praefixe)])
    if "alle" in werte:
        # Direkte Liste: alle PRs, neueste (hoechste Nummer = spaeteste Anlage) zuerst. Register: ohne `fehlend`,
        # mit `register_plus` zusaetzlich gezaehlten Treffern; Front = neueste PR des Registers (sort:created-desc).
        prs = sorted(gh.prs, key=lambda p: p["number"], reverse=True)
        start = int(werte.get("endCursor", "0"))
        register = [p for p in prs if p["number"] not in getattr(gh, "fehlend", set())]
        gh.direkt_seiten = getattr(gh, "direkt_seiten", 0) + 1
        front = getattr(gh, "front_nr", None) or (register[0]["number"] if register else None)
        antwort = {"data": {"repository": {"pullRequests": {
            "totalCount": len(prs), "pageInfo": {"hasNextPage": start + 100 < len(prs),
                                                 "endCursor": str(start + 100)}, "nodes": prs[start:start + 100]}},
            "front": {"issueCount": len(register) + getattr(gh, "register_plus", 0),
                      "nodes": [{"number": front}] if front else []}}}
        if getattr(gh, "nach_direkt", None):
            gh.nach_direkt()   # Wettlauf-Naht: der Index waechst, nachdem die Direktliste gelesen wurde
        return antwort
    nummern = [int(n) for n in re.findall(r"pullRequest\(number:(\d+)\)", query)]
    by_nr = {p["number"]: p for p in gh.prs}
    by_nr.update(getattr(gh, "zustand", {}))
    return {"data": {"repository": {"p%d" % n: by_nr.get(n) for n in nummern}}}
