"""SYS-REVIEWBOT-01 B6 E1: Cockpit-Quelle `review_bot` (Schalter, Lebenszeichen, Entscheide, GitHub-Zusatz).

Nur lesend gegenüber GitHub und Bot-Ordner (`review_antrag.wurzel()`). Jeder Teil liefert einen
eigenen Zustand (`lesbar`, `grund`, `geprueft_um`); ein Teilfehler ist nie ein Quell-Ausfall und
ergibt niemals „aus“, 0 oder „nichts liegt bei Dir“. Entscheide stammen ausschließlich aus der
Bot-Spur (`stempel/entscheide/*.json`), niemals aus Kommentaren.
"""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import time

import cockpit_quellen as cq
import review_antrag as ra
import review_lage as rl

# Wert 60 s · Quelle: ⚠ BAUCH (gemessen 1,7 s für drei Abrufe; unter Quellgrenze 120 s) ·
# Konsequenz: nach 60 s fehlt nur der GitHub-Zusatz; Schalter, Lebenszeichen und Entscheide bleiben frisch.
GITHUB_BUDGET_S = 60
# Wert 30 Tage · Quelle: ⚠ BAUCH (Auftrag B6) · Konsequenz: ältere Entscheide an geschlossenen Tickets
# werden nur in `aeltere` gezählt; bei GitHub-Ausfall gilt kein Fenster.
FENSTER_TAGE = 30
# Wert 20 Tickets je Seite und je Nummern-Bündel · Quelle: wie `PAKET` in cockpit_leitstand.py ·
# Konsequenz: mehr Tickets kosten weitere Abrufe, nichts wird abgeschnitten.
TICKET_SEITE = 20
# Wert 100 Kommentare je Seite · Quelle: GitHub-GraphQL-Grenze ·
# Konsequenz: mehr Kommentare kosten weitere Abrufe, nichts wird abgeschnitten.
KOMMENTAR_SEITE = 100

_OFFENE_QUERY = """query($owner: String!, $repo: String!, $label: String!, $c: String) {
  repository(owner: $owner, name: $repo) {
    issues(states: OPEN, labels: [$label], first: %d, after: $c) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        number
        state
        comments(first: %d) {
          totalCount
          pageInfo { hasNextPage endCursor }
          nodes { url body createdAt }
        }
      }
    }
  }
}""" % (TICKET_SEITE, KOMMENTAR_SEITE)

_KOMMENTARE_QUERY = """query($owner: String!, $repo: String!, $nr: Int!, $c: String) {
  repository(owner: $owner, name: $repo) {
    issue(number: $nr) {
      number
      state
      comments(first: %d, after: $c) {
        totalCount
        pageInfo { hasNextPage endCursor }
        nodes { url body createdAt }
      }
    }
  }
}""" % KOMMENTAR_SEITE

_GRUPPE_RANG = {"liegt_bei_dir": 0, "wartet": 1}
_EPOCHE = datetime(1970, 1, 1, tzinfo=timezone.utc)


class _AntwortUnvollstaendig(ValueError):
    """GraphQL-Antwort ist unvollständig oder fehlerhaft (nicht NOT_FOUND)."""


def _iso(dt):
    return dt.astimezone().isoformat()


def _parse_iso_streng(text):
    if type(text) is not str:
        raise ValueError("Zeit kein Text")
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Zeit ohne Zone")
    try:
        return dt.astimezone()
    except (OSError, OverflowError) as exc:
        raise ValueError("Zeit außerhalb des Bereichs") from exc


def _sort_sekunden(dt):
    return (dt - _EPOCHE).total_seconds()


def _datei_lesen_einmal(pfad):
    """Jede Datei in einem Zug lesen und sofort schließen (Windows-Lesegriff-Fenster minimieren)."""
    try:
        return pfad.read_text(encoding="utf-8"), None
    except FileNotFoundError:
        return None, "Datei fehlt"
    except PermissionError:
        return None, "kein Zugriff"
    except OSError:
        return None, "Lesefehler"
    except UnicodeDecodeError:
        return None, "kein gültiges JSON"


# ---------------------------------------------------------------- Schalter (F3)

def schalter_streng_lesen(w, jetzt):
    """Strenger Schalter-Leser: jeder Fehler ist `lesbar=False`, niemals `aus`."""
    geprueft = _iso(jetzt)

    def fehler(grund):
        return {"lesbar": False, "grund": grund, "geprueft_um": geprueft, "stand": None, "seit": None}

    text, grund = _datei_lesen_einmal(Path(w) / "vertretung.json")
    if grund is not None:
        return fehler(grund)
    try:
        daten = json.loads(text)
    except ValueError:
        return fehler("kein gültiges JSON")
    if type(daten) is not dict:
        return fehler("ungültiges Format")
    if type(daten.get("version")) is not int or daten.get("version") != 1:
        return fehler("unbekannte Version")
    verlauf = daten.get("verlauf")
    if type(verlauf) is not list:
        return fehler("Verlauf fehlt")
    if not verlauf:
        return fehler("Verlauf leer")

    letzte_zeit = None
    stand = None
    seit = None
    for eintrag in verlauf:
        if type(eintrag) is not dict:
            return fehler("Verlauf ungültig")
        s = eintrag.get("stand")
        if s not in ("an", "aus"):
            return fehler("Verlauf ungültig")
        try:
            z = _parse_iso_streng(eintrag.get("zeit"))
        except ValueError:
            return fehler("Verlauf ungültig")
        if letzte_zeit is not None and z < letzte_zeit:
            return fehler("Verlauf ungeordnet")
        letzte_zeit = z
        if z <= jetzt:
            if s != stand:
                stand = s
                seit = z.isoformat()
    if stand is None:
        return fehler("kein gültiger Eintrag")
    return {"lesbar": True, "grund": "", "geprueft_um": geprueft, "stand": stand, "seit": seit}


# ---------------------------------------------------------------- Lebenszeichen (T4)

def lebenszeichen_lesen(w, jetzt):
    """Liest `stempel/lebenszeichen.json` ohne `pid` und `start`. Altes Zeichen ist kein Ausfall."""
    geprueft = _iso(jetzt)

    def fehler(grund):
        return {
            "lesbar": False,
            "grund": grund,
            "geprueft_um": geprueft,
            "zeit": None,
            "schritt": None,
            "antrag_id": None,
        }

    text, grund = _datei_lesen_einmal(Path(w) / "stempel" / "lebenszeichen.json")
    if grund is not None:
        return fehler(grund)
    try:
        daten = json.loads(text)
    except ValueError:
        return fehler("kein gültiges JSON")
    if type(daten) is not dict:
        return fehler("ungültiges Format")
    try:
        zeit_dt = _parse_iso_streng(daten.get("zeit"))
    except ValueError:
        return fehler("Zeit ungültig")
    schritt = daten.get("schritt")
    if type(schritt) is not str or not schritt.strip():
        return fehler("Schritt fehlt")
    antrag_id = daten.get("antrag_id")
    if antrag_id is not None and type(antrag_id) is not str:
        return fehler("Antrag-Id ungültig")
    return {
        "lesbar": True,
        "grund": "",
        "geprueft_um": geprueft,
        "zeit": zeit_dt.isoformat(),
        "schritt": schritt.strip(),
        "antrag_id": antrag_id,
    }


# ---------------------------------------------------------------- Bot-Spur (F4, T7, T8)

def _spur_pruefen(pfad):
    """Prüft eine einzelne Spur-Datei streng; gibt Dict oder None zurück."""
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    if type(daten) is not dict:
        return None
    aid = daten.get("antrag_id")
    if type(aid) is not str or aid != pfad.stem:
        return None
    m_id = ra.ID_RE.fullmatch(aid)
    if m_id is None:
        return None
    ticket_nr = int(m_id.group(1))
    urteil = daten.get("urteil")
    if urteil not in rl.URTEILE:
        return None
    if "grund" not in daten:
        return None
    grund = daten["grund"]
    if urteil == "liegen-gelassen":
        if grund not in ("sperrliste", "x2"):
            return None
    elif grund is not None:
        return None
    try:
        zeit_dt = _parse_iso_streng(daten.get("zeit"))
    except ValueError:
        return None
    url = daten.get("kommentar_url")
    if type(url) is not str:
        return None
    m_url = rl.KOMMENTAR_URL_RE.fullmatch(url)
    if m_url is None or int(m_url.group(1)) != ticket_nr:
        return None
    return {
        "antrag_id": aid,
        "ticket": ticket_nr,
        "urteil": urteil,
        "grund": grund,
        "zeit": zeit_dt.isoformat(),
        "zeit_dt": zeit_dt,
        "url": url,
    }


def spuren_lesen(w, jetzt):
    """Liest alle `stempel/entscheide/*.json`. Ungültige Dateien werden gezählt, ihre Id bleibt belegt."""
    geprueft = _iso(jetzt)
    ordner = Path(w) / "stempel" / "entscheide"
    try:
        eintraege = sorted(ordner.iterdir(), key=lambda p: p.name)
    except FileNotFoundError:
        return False, "Ordner fehlt", geprueft, [], set(), None
    except NotADirectoryError:
        return False, "kein Ordner", geprueft, [], set(), None
    except PermissionError:
        return False, "kein Zugriff", geprueft, [], set(), None
    except OSError:
        return False, "Lesefehler", geprueft, [], set(), None

    spuren = []
    spur_ids = set()
    nicht_lesbar = 0
    for pfad in eintraege:
        if pfad.suffix != ".json":
            continue
        spur_ids.add(pfad.stem)
        gepr = _spur_pruefen(pfad)
        if gepr is None:
            nicht_lesbar += 1
        else:
            spuren.append(gepr)
    return True, "", geprueft, spuren, spur_ids, nicht_lesbar


# ---------------------------------------------------------------- GitHub-Zusatz (F5, T5, T6)

def _restzeit(frist):
    rest = frist - time.monotonic()
    if rest <= 0:
        raise TimeoutError("Zeitbudget überschritten")
    return rest


def _dict_pruefen(wert, name):
    if type(wert) is not dict:
        raise _AntwortUnvollstaendig(f"{name} kein Objekt")
    return wert


def _liste_pruefen(wert, name):
    if type(wert) is not list:
        raise _AntwortUnvollstaendig(f"{name} keine Liste")
    return wert


def _int_pruefen(wert, name):
    if type(wert) is not int or wert < 0:
        raise _AntwortUnvollstaendig(f"{name} keine Ganzzahl")
    return wert


def _str_pruefen(wert, name):
    if type(wert) is not str:
        raise _AntwortUnvollstaendig(f"{name} kein Text")
    return wert


def _state_pruefen(wert, name, *, erlaubt=("OPEN", "CLOSED")):
    state = _str_pruefen(wert, name)
    if state not in erlaubt:
        raise _AntwortUnvollstaendig(f"{name} ungültig: {state}")
    return state


def _verbindung_pruefen(wert, name):
    verb = _dict_pruefen(wert, name)
    gesamt = _int_pruefen(verb.get("totalCount"), f"{name}.totalCount")
    info = _dict_pruefen(verb.get("pageInfo"), f"{name}.pageInfo")
    if type(info.get("hasNextPage")) is not bool:
        raise _AntwortUnvollstaendig(f"{name}.pageInfo.hasNextPage kein Wahrheitswert")
    nodes = _liste_pruefen(verb.get("nodes"), f"{name}.nodes")
    for knoten in nodes:
        _dict_pruefen(knoten, f"{name}.nodes[]")
    return gesamt, info, nodes


def _graphql(query, felder, frist, *, erlaubte_not_found=None, nicht_gefunden=None):
    args = ["gh", "api", "graphql", *felder, "-f", "query=" + query]
    try:
        roh = cq.aufruf(args, timeout=_restzeit(frist))
        antwort = json.loads(roh)
    except subprocess.CalledProcessError as exc:
        if erlaubte_not_found is None:
            raise
        try:
            antwort = json.loads(exc.output or "")
        except ValueError:
            raise exc
        if type(antwort) is not dict:
            raise _AntwortUnvollstaendig("Antwort kein Objekt") from exc
        fehler = antwort.get("errors")
        if (type(fehler) is not list or not fehler
                or any(type(f) is not dict or f.get("type") != "NOT_FOUND"
                       or f.get("path") not in erlaubte_not_found
                       for f in fehler)):
            raise exc
        if nicht_gefunden is not None:
            nicht_gefunden.update(f["path"][1] for f in fehler)
        return _dict_pruefen(antwort.get("data"), "data")
    except ValueError as exc:
        raise _AntwortUnvollstaendig("Antwort kein JSON") from exc

    _dict_pruefen(antwort, "Antwort")
    fehler = antwort.get("errors")
    if fehler:
        _liste_pruefen(fehler, "errors")
        if (erlaubte_not_found is not None
                and all(type(f) is dict and f.get("type") == "NOT_FOUND"
                        and f.get("path") in erlaubte_not_found
                        for f in fehler)):
            if nicht_gefunden is not None:
                nicht_gefunden.update(f["path"][1] for f in fehler)
            return _dict_pruefen(antwort.get("data"), "data")
        raise _AntwortUnvollstaendig("GraphQL-Fehler")
    return _dict_pruefen(antwort.get("data"), "data")


def _kommentare_weiter(owner, name, nr, verbindung, frist):
    """Kommentare einer Issue-Verbindung vollständig blättern und gegen totalCount prüfen."""
    gesamt, info, erste_nodes = _verbindung_pruefen(verbindung, "comments")
    nodes = list(erste_nodes)
    cursor = info.get("endCursor")
    while info.get("hasNextPage"):
        if type(cursor) is not str or not cursor:
            raise _AntwortUnvollstaendig("fehlender Cursor")
        data = _graphql(
            _KOMMENTARE_QUERY,
            ["-F", "owner=" + owner, "-F", "repo=" + name, "-F", f"nr={nr}", "-f", "c=" + cursor],
            frist,
        )
        repo = _dict_pruefen(data.get("repository"), "repository")
        issue = repo.get("issue")
        if issue is None:
            raise _AntwortUnvollstaendig("Ticket verschwunden")
        issue = _dict_pruefen(issue, "issue")
        _state_pruefen(issue.get("state"), "issue.state")
        _, info, folge_nodes = _verbindung_pruefen(issue.get("comments"), "comments")
        nodes.extend(folge_nodes)
        neu = info.get("endCursor")
        if info.get("hasNextPage") and (type(neu) is not str or not neu or neu == cursor):
            raise _AntwortUnvollstaendig("Cursor wiederholt")
        cursor = neu
    eindeutige_urls = {_str_pruefen(knoten.get("url"), "comment.url") for knoten in nodes}
    if len(eindeutige_urls) < gesamt:
        raise _AntwortUnvollstaendig("weniger eindeutige Kommentare als totalCount")
    return nodes


def _offene_tickets_lesen(owner, name, frist):
    """Abfrage (1): alle offenen Tickets mit Label `antrag-an-bot` samt aller Kommentarseiten."""
    tickets = {}
    cursor = None
    gesamt = None
    while True:
        felder = ["-F", "owner=" + owner, "-F", "repo=" + name, "-F", "label=" + ra.LABEL]
        if cursor is not None:
            felder += ["-f", "c=" + cursor]
        data = _graphql(_OFFENE_QUERY, felder, frist)
        repo = _dict_pruefen(data.get("repository"), "repository")
        seite_gesamt, info, knoten = _verbindung_pruefen(repo.get("issues"), "issues")
        gesamt = seite_gesamt if gesamt is None else gesamt
        for node in knoten:
            nr = _int_pruefen(node.get("number"), "issue.number")
            state = _state_pruefen(node.get("state"), "issue.state", erlaubt=("OPEN",))
            ks = _kommentare_weiter(owner, name, nr, node.get("comments"), frist)
            tickets[nr] = {"number": nr, "state": state, "comments": ks}
        if not info.get("hasNextPage"):
            break
        neu = info.get("endCursor")
        if type(neu) is not str or not neu or neu == cursor:
            raise _AntwortUnvollstaendig("Cursor wiederholt")
        cursor = neu
    if len(tickets) < gesamt:
        raise _AntwortUnvollstaendig("weniger Tickets als totalCount")
    return tickets


def _tickets_nachlesen_zustand(owner, name, nummern, frist):
    """Abfrage (2): `number state` gebündelt je 20 Nummern; NOT_FOUND gilt nur für das jeweilige Ticket."""
    gefunden = {}
    for i in range(0, len(nummern), TICKET_SEITE):
        paket = nummern[i:i + TICKET_SEITE]
        aliase = " ".join(f"t{n}: issue(number: {n}) {{ number state }}" for n in paket)
        query = ("query($owner: String!, $repo: String!) { repository(owner: $owner, name: $repo) { "
                 + aliase + " } }")
        erlaubt = [["repository", f"t{n}"] for n in paket]
        nicht_gefunden = set()
        data = _graphql(query, ["-F", "owner=" + owner, "-F", "repo=" + name], frist,
                        erlaubte_not_found=erlaubt, nicht_gefunden=nicht_gefunden)
        repo_data = _dict_pruefen(data.get("repository"), "repository")
        for n in paket:
            alias = f"t{n}"
            if alias not in repo_data or repo_data[alias] is None:
                if alias in nicht_gefunden:
                    continue
                raise _AntwortUnvollstaendig(f"{alias} fehlt ohne NOT_FOUND")
            t = _dict_pruefen(repo_data[alias], alias)
            nr = _int_pruefen(t.get("number"), f"{alias}.number")
            state = _state_pruefen(t.get("state"), f"{alias}.state")
            gefunden[n] = {"number": nr, "state": state, "comments": None}
    return gefunden


def _ticket_kommentare_holen(owner, name, nr, frist):
    """Abfrage (3): alle Kommentare eines nachgelesenen Tickets."""
    data = _graphql(
        _KOMMENTARE_QUERY,
        ["-F", "owner=" + owner, "-F", "repo=" + name, "-F", f"nr={nr}"],
        frist,
    )
    repo = _dict_pruefen(data.get("repository"), "repository")
    issue = repo.get("issue")
    if issue is None:
        raise _AntwortUnvollstaendig("Ticket nicht gefunden")
    issue = _dict_pruefen(issue, "issue")
    _state_pruefen(issue.get("state"), "issue.state")
    return _kommentare_weiter(owner, name, nr, issue.get("comments"), frist)


def _gh_fehlertext(exc):
    if isinstance(exc, FileNotFoundError):
        return "gh nicht gefunden"
    if isinstance(exc, (subprocess.TimeoutExpired, TimeoutError)):
        return "Zeitbudget überschritten"
    if isinstance(exc, subprocess.CalledProcessError):
        return "Abruf fehlgeschlagen"
    return "Antwort unvollständig"


# ---------------------------------------------------------------- Anträge & Auswertung

def _antraege_sammeln(gh_tickets):
    """Parst Anträge aus allen gelesenen Ticket-Kommentaren; je Antrag-Id gilt der jüngste."""
    antraege = {}
    for nr, ticket in gh_tickets.items():
        ks = ticket.get("comments")
        if ks is None:
            continue
        offen = ticket["state"] == "OPEN"
        for idx, k in enumerate(ks):
            _dict_pruefen(k, "comment")
            body = _str_pruefen(k.get("body"), "comment.body")
            url = _str_pruefen(k.get("url"), "comment.url")
            if ra.entscheid_parsen(body) is not None:
                continue
            felder = ra.antrag_parsen(body)
            if felder is None:
                continue
            aid = felder.get("Antrag-Id", "")
            m = ra.ID_RE.fullmatch(aid)
            if m is None or int(m.group(1)) != nr:
                nr_m = re.search(r"issuecomment-(\d+)\Z", url)
                if nr_m is None:
                    raise _AntwortUnvollstaendig("Kommentar-Link ohne Nummer")
                aid = f"{nr}-kommentar-{nr_m.group(1)}"
            zeit_text = k.get("createdAt")
            zeit_dt = _parse_iso_streng(zeit_text)
            art = felder.get("Art") if felder.get("Art") in ra.ARTEN else None
            geg_roh = felder.get("Gegenstand")
            gegenstand = " ".join(geg_roh.split()) if type(geg_roh) is str and geg_roh.strip() else None
            kandidat = {
                "antrag_id": aid,
                "ticket": nr,
                "ticket_offen": offen,
                "art": art,
                "gegenstand": gegenstand,
                "zeit": zeit_dt.isoformat(),
                "zeit_dt": zeit_dt,
                "url": url,
                "_rang": (zeit_dt, idx),
            }
            alt = antraege.get(aid)
            if alt is None or kandidat["_rang"] >= alt["_rang"]:
                antraege[aid] = kandidat
    return antraege


def _lage_und_wort(urteil, grund, ticket_offen, art):
    if urteil == "liegen-gelassen":
        if ticket_offen is False:
            return "lag_bei_dir", "lag bei Dir, Ticket geschlossen"
        zusatz = "Sperrliste" if grund == "sperrliste" else "mehrdeutig oder anderer Halt"
        return "liegt_bei_dir", f"liegt bei Dir · {zusatz}"
    if urteil == "form-rueckweisung":
        return "zurueckgewiesen", "zurückgewiesen (Form)"
    # urteil == "freigegeben"
    if art == "admin":
        return "freigegeben", "freigegeben"
    if art == "zielkarte":
        return "abgenommen", "abgenommen"
    return "art_offen", "freigegeben oder abgenommen"


def _wartet_wort(schalter):
    if schalter["lesbar"] and schalter["stand"] == "an":
        return "wartet auf den Bot"
    if schalter["lesbar"] and schalter["stand"] == "aus":
        return "Bot ist aus, Antrag wartet"
    return "Schalter nicht lesbar, Antrag wartet"


def lesen(*, wurzel=None, jetzt=None, budget_s=GITHUB_BUDGET_S):
    """Voll-Lauf der Quelle `review_bot` in Reihenfolge F2: Schalter, Lebenszeichen, GitHub, Spur."""
    if jetzt is None:
        jetzt = datetime.now().astimezone()
    w = Path(wurzel) if wurzel is not None else ra.wurzel()
    owner, name = ra.REPO.split("/")

    # 1. Schalter
    schalter = schalter_streng_lesen(w, jetzt)
    # 2. Lebenszeichen
    zuletzt = lebenszeichen_lesen(w, jetzt)

    # 3. GitHub Teil (1): offene Tickets mit Label
    frist = time.monotonic() + budget_s
    gh_geprueft = _iso(jetzt)
    gh_ok = True
    gh_grund = ""
    gh_tickets = {}
    try:
        gh_tickets = _offene_tickets_lesen(owner, name, frist)
    except (OSError, subprocess.SubprocessError, TimeoutError, ValueError) as exc:
        gh_ok = False
        gh_grund = _gh_fehlertext(exc)
        gh_tickets = {}

    # 4. Spur (nach GitHub-Abfrage 1, damit eben entschiedene Anträge schon ihre Spur haben)
    spur_ok, spur_grund, spur_geprueft, spuren, spur_ids, nicht_lesbar = spuren_lesen(w, jetzt)

    # 5. GitHub Teil (2) & (3): fehlende Spur-Tickets nach Nummer, Kommentare nur wenn angezeigt
    if gh_ok and spur_ok and spuren:
        fehlende = sorted({s["ticket"] for s in spuren} - set(gh_tickets))
        if fehlende:
            try:
                extra = _tickets_nachlesen_zustand(owner, name, fehlende, frist)
                gh_tickets.update(extra)
                grenze = timedelta(days=FENSTER_TAGE)
                kommentar_nrs = sorted({
                    s["ticket"] for s in spuren
                    if s["ticket"] in extra and (
                        extra[s["ticket"]]["state"] == "OPEN"
                        or (jetzt - s["zeit_dt"]) <= grenze
                    )
                })
                for nr in kommentar_nrs:
                    gh_tickets[nr]["comments"] = _ticket_kommentare_holen(owner, name, nr, frist)
            except (OSError, subprocess.SubprocessError, TimeoutError, ValueError) as exc:
                gh_ok = False
                gh_grund = _gh_fehlertext(exc)
                gh_tickets = {}

    # Anträge aus Kommentaren sammeln (Validierung kann ebenfalls Antwort unvollständig melden)
    antraege = {}
    if gh_ok:
        try:
            antraege = _antraege_sammeln(gh_tickets)
        except ValueError as exc:
            gh_ok = False
            gh_grund = _gh_fehlertext(exc)
            gh_tickets = {}
            antraege = {}

    github = {
        "lesbar": gh_ok,
        "grund": "" if gh_ok else gh_grund,
        "geprueft_um": gh_geprueft,
        "tickets": len(gh_tickets) if gh_ok else None,
    }

    if not spur_ok:
        entscheide = {
            "lesbar": False,
            "grund": spur_grund,
            "geprueft_um": spur_geprueft,
            "fenster_tage": FENSTER_TAGE,
            "nicht_lesbar": None,
            "aeltere": None,
            "zahlen": None,
            "eintraege": [],
        }
        return {"schalter": schalter, "zuletzt": zuletzt, "github": github, "entscheide": entscheide}

    grenze = timedelta(days=FENSTER_TAGE)
    aeltere = 0
    roh_eintraege = []
    for s in spuren:
        if gh_ok:
            t_info = gh_tickets.get(s["ticket"])
            ticket_offen = None if t_info is None else (t_info["state"] == "OPEN")
            if ticket_offen is False and (jetzt - s["zeit_dt"]) > grenze:
                aeltere += 1
                continue
            antrag = antraege.get(s["antrag_id"])
            art = antrag["art"] if antrag is not None else None
            gegenstand = antrag["gegenstand"] if antrag is not None else None
        else:
            ticket_offen = None
            art = None
            gegenstand = None
        lage, wort = _lage_und_wort(s["urteil"], s["grund"], ticket_offen, art)
        if gh_ok and ticket_offen is None:
            wort = f"{wort} · Ticket-Zustand nicht geprüft: Ticket nicht gefunden"
        roh_eintraege.append((
            _GRUPPE_RANG.get(lage, 2),
            -_sort_sekunden(s["zeit_dt"]),
            s["antrag_id"],
            {
                "antrag_id": s["antrag_id"],
                "ticket": s["ticket"],
                "ticket_offen": ticket_offen,
                "art": art,
                "gegenstand": gegenstand,
                "lage": lage,
                "wort": wort,
                "zeit": s["zeit"],
                "url": s["url"],
            },
        ))

    if gh_ok:
        w_wort = _wartet_wort(schalter)
        for aid, antrag in antraege.items():
            if not antrag["ticket_offen"] or aid in spur_ids:
                continue
            roh_eintraege.append((
                _GRUPPE_RANG["wartet"],
                -_sort_sekunden(antrag["zeit_dt"]),
                aid,
                {
                    "antrag_id": aid,
                    "ticket": antrag["ticket"],
                    "ticket_offen": True,
                    "art": antrag["art"],
                    "gegenstand": antrag["gegenstand"],
                    "lage": "wartet",
                    "wort": w_wort,
                    "zeit": antrag["zeit"],
                    "url": antrag["url"],
                },
            ))

    roh_eintraege.sort(key=lambda t: (t[0], t[1], t[2]))
    eintraege = [t[3] for t in roh_eintraege]
    zahlen = {
        "liegt_bei_dir": 0,
        "freigegeben": 0,
        "abgenommen": 0,
        "art_offen": 0,
        "zurueckgewiesen": 0,
        "lag_bei_dir": 0,
        "wartet": 0 if gh_ok else None,
    }
    for e in eintraege:
        zahlen[e["lage"]] += 1

    entscheide = {
        "lesbar": True,
        "grund": "",
        "geprueft_um": spur_geprueft,
        "fenster_tage": FENSTER_TAGE,
        "nicht_lesbar": nicht_lesbar,
        "aeltere": aeltere,
        "zahlen": zahlen,
        "eintraege": eintraege,
    }
    return {"schalter": schalter, "zuletzt": zuletzt, "github": github, "entscheide": entscheide}
