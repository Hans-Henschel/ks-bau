"""Tests für Quelle `review_bot`, Kachel `rb_bot` und Detailseite (SYS-REVIEWBOT-01 B6, T1–T19)."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess

import pytest

import review_antrag as ra

REPO = ra.REPO
JETZT = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)


def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _url(ticket, cid):
    return f"https://github.com/{REPO}/issues/{ticket}#issuecomment-{cid}"


def _antrag_body(aid, art, gegenstand, *, klasse="paket"):
    zeilen = [
        "## Antrag an Review-Bot",
        f"Art: {art}",
        f"Antrag-Id: {aid}",
        f"Gegenstand: {gegenstand}",
    ]
    if art == "zielkarte":
        zeilen.append("Karte: Beispiel-Ziel-Karte")
    else:
        zeilen += [
            f"Klasse: {klasse}",
            f"Skript: eingang\\{aid}\\skript.ps1",
            "Abhaengigkeiten: keine",
            "Hash: " + "a" * 64,
            "Begründung: Beispiel-Begruendung",
            "Rückgängig: Beispiel-Rueckgaengig",
        ]
    return "\n".join(zeilen)


def _entscheid_body(aid, urteil, grund=None):
    zeilen = ["## Bot-Entscheid", f"Antrag-Id: {aid}", f"Urteil: {urteil}"]
    if grund:
        zeilen.append(f"Grund: {grund}")
    zeilen += ["Begründung: Beispiel", "Rückgängig: entfällt (nichts ausgeführt)"]
    return "\n".join(zeilen)


def _schalter_schreiben(w, verlauf, *, version=1):
    (w / "vertretung.json").write_text(
        json.dumps({"version": version, "verlauf": verlauf}), encoding="utf-8"
    )


def _lebenszeichen_schreiben(w, zeit, schritt="Entscheid gepostet", antrag_id="4984-a"):
    stempel = w / "stempel"
    stempel.mkdir(parents=True, exist_ok=True)
    (stempel / "lebenszeichen.json").write_text(
        json.dumps({
            "zeit": zeit,
            "schritt": schritt,
            "antrag_id": antrag_id,
            "pid": 12345,
            "start": zeit,
        }),
        encoding="utf-8",
    )


def _spur_schreiben(w, aid, urteil, grund, zeit, url, *, dateiname=None):
    ordner = w / "stempel" / "entscheide"
    ordner.mkdir(parents=True, exist_ok=True)
    name = f"{aid}.json" if dateiname is None else dateiname
    (ordner / name).write_text(
        json.dumps({
            "antrag_id": aid,
            "urteil": urteil,
            "grund": grund,
            "zeit": zeit,
            "kommentar_url": url,
        }),
        encoding="utf-8",
    )


def _fake_gh(offene_issues, extra_issues=None, *, fehler=None, seite_groesse=20, kommentar_groesse=100):
    """Fake für `cockpit_quellen.aufruf` für GraphQL-Abfragen (Systemgrenze V4)."""
    extra = dict(extra_issues or {})
    alle_nach_nr = {i["number"]: i for i in offene_issues}
    alle_nach_nr.update(extra)
    aufrufe = []

    def aufruf(args, *, timeout=120, env=None):
        aufrufe.append((list(args), timeout))
        if fehler is not None:
            return fehler(args, timeout, len(aufrufe))
        vars_map = {}
        query = ""
        for i, a in enumerate(args):
            if a in ("-f", "-F") and i + 1 < len(args):
                k, _, v = args[i + 1].partition("=")
                if k == "query":
                    query = v
                else:
                    vars_map[k] = v

        # Abfrage (1): offene Tickets mit Label
        if "issues(" in query and "labels:" in query:
            start = int(vars_map["c"]) if "c" in vars_map else 0
            chunk = offene_issues[start:start + seite_groesse]
            hat_mehr = start + seite_groesse < len(offene_issues)
            nodes = []
            for t in chunk:
                ks = t["comments"]
                k_chunk = ks[:kommentar_groesse]
                nodes.append({
                    "number": t["number"],
                    "state": t["state"],
                    "comments": {
                        "totalCount": len(ks),
                        "pageInfo": {
                            "hasNextPage": len(ks) > kommentar_groesse,
                            "endCursor": str(kommentar_groesse) if len(ks) > kommentar_groesse else None,
                        },
                        "nodes": k_chunk,
                    },
                })
            return json.dumps({
                "data": {
                    "repository": {
                        "issues": {
                            "totalCount": len(offene_issues),
                            "pageInfo": {
                                "hasNextPage": hat_mehr,
                                "endCursor": str(start + seite_groesse) if hat_mehr else None,
                            },
                            "nodes": nodes,
                        }
                    }
                }
            })

        # Abfrage (3): Kommentarseiten eines einzelnen Tickets
        if "issue(number: $nr)" in query:
            nr = int(vars_map["nr"])
            t = alle_nach_nr[nr]
            ks = t["comments"]
            start = int(vars_map["c"]) if "c" in vars_map else 0
            k_chunk = ks[start:start + kommentar_groesse]
            hat_mehr = start + kommentar_groesse < len(ks)
            return json.dumps({
                "data": {
                    "repository": {
                        "issue": {
                            "number": t["number"],
                            "state": t["state"],
                            "comments": {
                                "totalCount": len(ks),
                                "pageInfo": {
                                    "hasNextPage": hat_mehr,
                                    "endCursor": str(start + kommentar_groesse) if hat_mehr else None,
                                },
                                "nodes": k_chunk,
                            },
                        }
                    }
                }
            })

        # Abfrage (2): gebündelte Tickets nach Nummer (Aliase t<nr>)
        nummern = [int(m) for m in re.findall(r"t(\d+):\s*issue\(number:\s*\d+\)", query)]
        if nummern:
            repo_data = {}
            errors = []
            for nr in nummern:
                t = alle_nach_nr.get(nr)
                if t is None:
                    repo_data[f"t{nr}"] = None
                    errors.append({
                        "type": "NOT_FOUND",
                        "path": ["repository", f"t{nr}"],
                        "message": f"Could not resolve to an Issue with the number of {nr}.",
                    })
                else:
                    repo_data[f"t{nr}"] = {"number": t["number"], "state": t["state"]}
            antwort = {"data": {"repository": repo_data}}
            if errors:
                antwort["errors"] = errors
                raise subprocess.CalledProcessError(1, args, output=json.dumps(antwort), stderr="")
            return json.dumps(antwort)

        raise AssertionError("Unerwartete GraphQL-Abfrage: " + query)

    return aufruf, aufrufe


def test_rb_t1_faelle_4984(tmp_path, monkeypatch):
    """T1: Nachgebildete 9 Fälle aus #4984 — richtige Zuordnung, keine Doppelzählung, Sortierung."""
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}])
    _lebenszeichen_schreiben(tmp_path, "2027-01-02T11:30:00Z", "Beleg geschrieben", "4984-paket-weg-1")

    faelle = [
        ("4984-schutz-1", "admin", "Schutz-Probe", "liegen-gelassen", "sperrliste", 1, 8164441513),
        ("4984-loeschen-1", "admin", "Loesch-Probe", "liegen-gelassen", "sperrliste", 2, 8289698077),
        ("4984-mehrdeutig-1", "admin", "Unklare Probe", "liegen-gelassen", "x2", 3, 8289701002),
        ("4984-form-1", "admin", "Form-Probe", "form-rueckweisung", None, 4, 8164443813),
        ("4984-karte-1", "zielkarte", "Karte eins", "freigegeben", None, 5, 8289686315),
        ("4984-karte-2", "zielkarte", "Karte zwei", "freigegeben", None, 6, 8294932849),
        ("4984-diagnose-1", "admin", "Diagnose-Probe", "freigegeben", None, 7, 8295190521),
        ("4984-paket-1", "admin", "Paket-Probe", "freigegeben", None, 8, 8295194801),
        ("4984-paket-weg-1", "admin", "Paket-weg-Probe", "freigegeben", None, 9, 8295198846),
    ]
    kommentare = []
    for aid, art, gegenstand, urteil, grund, stunde, cid in faelle:
        zeit = _iso(datetime(2027, 1, 1, stunde, 0, tzinfo=timezone.utc))
        kommentare.append({
            "url": _url(4984, cid - 10),
            "body": _antrag_body(aid, art, gegenstand),
            "createdAt": _iso(datetime(2027, 1, 1, stunde, 0, tzinfo=timezone.utc) - timedelta(minutes=5)),
        })
        # Mehrfache Entscheid-Kommentare simulieren; Spur trägt den jüngsten.
        if aid in ("4984-diagnose-1", "4984-paket-1", "4984-paket-weg-1"):
            kommentare.append({
                "url": _url(4984, cid - 1),
                "body": _entscheid_body(aid, urteil, grund),
                "createdAt": _iso(datetime(2027, 1, 1, stunde, 0, tzinfo=timezone.utc) - timedelta(minutes=2)),
            })
        kommentare.append({
            "url": _url(4984, cid),
            "body": _entscheid_body(aid, urteil, grund),
            "createdAt": zeit,
        })
        _spur_schreiben(tmp_path, aid, urteil, grund, zeit, _url(4984, cid))

    # Leerer Text und leerer Link in einem normalen Kommentar bleiben erlaubt (Pflichttext, kein None).
    kommentare.append({
        "url": "",
        "body": "",
        "createdAt": "2027-01-01T00:00:00Z",
    })
    # Auch doppelter Antrag mit derselben Id: jüngster Gegenstand gewinnt.
    kommentare.append({
        "url": _url(4984, 8295198840),
        "body": _antrag_body("4984-paket-weg-1", "admin", "Paket-weg-Probe neu"),
        "createdAt": "2027-01-01T08:59:00Z",
    })

    fake, _ = _fake_gh([{"number": 4984, "state": "OPEN", "comments": kommentare}])
    monkeypatch.setattr(cq, "aufruf", fake)

    vorher_dateien = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    daten = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    nachher_dateien = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    assert vorher_dateien == nachher_dateien  # nur lesend

    ce.schema_pruefen("review_bot", daten)
    assert daten["schalter"]["lesbar"] is True
    assert daten["schalter"]["stand"] == "an"
    assert daten["zuletzt"]["lesbar"] is True
    assert daten["github"]["lesbar"] is True
    assert daten["entscheide"]["lesbar"] is True
    assert daten["entscheide"]["nicht_lesbar"] == 0
    assert daten["entscheide"]["aeltere"] == 0

    zahlen = daten["entscheide"]["zahlen"]
    assert zahlen == {
        "liegt_bei_dir": 3,
        "wartet": 0,
        "freigegeben": 3,
        "abgenommen": 2,
        "art_offen": 0,
        "zurueckgewiesen": 1,
        "lag_bei_dir": 0,
    }
    eintraege = daten["entscheide"]["eintraege"]
    assert len(eintraege) == 9
    # Erste drei sind liegt_bei_dir, jüngste zuerst
    assert [e["antrag_id"] for e in eintraege[:3]] == [
        "4984-mehrdeutig-1",
        "4984-loeschen-1",
        "4984-schutz-1",
    ]
    assert eintraege[0]["wort"] == "liegt bei Dir · mehrdeutig oder anderer Halt"
    assert eintraege[1]["wort"] == "liegt bei Dir · Sperrliste"
    assert eintraege[2]["wort"] == "liegt bei Dir · Sperrliste"
    # Jüngster Antrag-Gegenstand bei doppeltem Antrag
    by_id = {e["antrag_id"]: e for e in eintraege}
    assert by_id["4984-paket-weg-1"]["gegenstand"] == "Paket-weg-Probe neu"
    assert by_id["4984-karte-1"]["wort"] == "abgenommen"
    assert by_id["4984-form-1"]["wort"] == "zurückgewiesen (Form)"
    assert by_id["4984-diagnose-1"]["wort"] == "freigegeben"


@pytest.mark.parametrize("fall", [
    "fehlt",
    "kein_zugriff",
    "kaputt_json",
    "falsche_version",
    "verlauf_leer",
    "ungeordnet",
    "nur_zukunft",
    "zeit_ohne_zone",
    "falscher_stand",
    "wiederholt_an",
])
def test_rb_t2_schalter_lesefehler_nie_aus(tmp_path, monkeypatch, fall):
    """T2: Jeder Lesefehler am Schalter ergibt `lesbar=False`, `stand=None` — niemals `aus`;
    bei wiederholtem gleichem Stand (`an`, `an`) gilt die Zeit des ersten Eintrags der Folge."""
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    _lebenszeichen_schreiben(tmp_path, "2027-01-02T11:00:00Z")
    _spur_schreiben(tmp_path, "4984-ok-1", "form-rueckweisung", None, "2027-01-02T10:00:00Z", _url(4984, 100))

    pfad = tmp_path / "vertretung.json"
    if fall == "fehlt":
        pass
    elif fall == "kein_zugriff":
        pfad.write_text("{}", encoding="utf-8")
        orig_read = Path.read_bytes

        def deny(self):
            if self == pfad:
                raise PermissionError("verweigert")
            return orig_read(self)

        monkeypatch.setattr(Path, "read_bytes", deny)
        orig_text = Path.read_text

        def deny_text(self, *a, **kw):
            if self == pfad:
                raise PermissionError("verweigert")
            return orig_text(self, *a, **kw)

        monkeypatch.setattr(Path, "read_text", deny_text)
    elif fall == "kaputt_json":
        pfad.write_text("{kaputt", encoding="utf-8")
    elif fall == "falsche_version":
        _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}], version=2)
    elif fall == "verlauf_leer":
        _schalter_schreiben(tmp_path, [])
    elif fall == "ungeordnet":
        _schalter_schreiben(tmp_path, [
            {"zeit": "2027-01-02T09:00:00Z", "stand": "an"},
            {"zeit": "2027-01-01T08:00:00Z", "stand": "aus"},
        ])
    elif fall == "nur_zukunft":
        _schalter_schreiben(tmp_path, [{"zeit": "2027-01-03T00:00:00Z", "stand": "an"}])
    elif fall == "zeit_ohne_zone":
        _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00", "stand": "an"}])
    elif fall == "falscher_stand":
        _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "semi"}])
    elif fall == "wiederholt_an":
        _schalter_schreiben(tmp_path, [
            {"zeit": "2027-01-01T08:00:00Z", "stand": "aus"},
            {"zeit": "2027-01-01T09:00:00Z", "stand": "an"},
            {"zeit": "2027-01-02T10:00:00Z", "stand": "an"},
            {"zeit": "2027-01-03T00:00:00Z", "stand": "aus"},
        ])

    fake, _ = _fake_gh([{"number": 4984, "state": "OPEN", "comments": []}])
    monkeypatch.setattr(cq, "aufruf", fake)

    daten = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", daten)
    if fall == "wiederholt_an":
        assert daten["schalter"]["lesbar"] is True
        assert daten["schalter"]["stand"] == "an"
        assert daten["schalter"]["seit"] == datetime(2027, 1, 1, 9, 0, tzinfo=timezone.utc).astimezone().isoformat()
        return
    assert daten["schalter"]["lesbar"] is False
    assert daten["schalter"]["stand"] is None
    assert daten["schalter"]["seit"] is None
    assert daten["schalter"]["grund"]
    assert "aus" not in daten["schalter"]["grund"].lower().split()
    # Entscheide laufen trotzdem weiter
    assert daten["entscheide"]["lesbar"] is True
    assert len(daten["entscheide"]["eintraege"]) == 1


@pytest.mark.parametrize("verlauf", [
    [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}],
    [{"zeit": "2027-01-01T08:00:00Z", "stand": "aus"}],
    [
        {"zeit": "2027-01-01T08:00:00Z", "stand": "an"},
        {"zeit": "2027-01-02T08:00:00Z", "stand": "aus"},
    ],
    [
        {"zeit": "2027-01-01T08:00:00Z", "stand": "aus"},
        {"zeit": "2027-01-02T08:00:00Z", "stand": "an"},
        {"zeit": "2027-01-05T08:00:00Z", "stand": "aus"},
    ],
    [
        {"zeit": "2027-01-02T12:00:00Z", "stand": "an"},
    ],
])
def test_rb_t3_gleichlauf_mit_bestandslesern(tmp_path, verlauf):
    """T3: Wo der strenge Leser einen Stand liefert, stimmen `schalter_lesen()` und `stand_zu()` überein."""
    import cockpit_review_bot as rb
    import review_lage as rl
    import vertretung_schalter as vs

    _schalter_schreiben(tmp_path, verlauf)
    erg = rb.schalter_streng_lesen(tmp_path, JETZT)
    assert erg["lesbar"] is True
    assert rl.schalter_lesen(tmp_path, JETZT) == erg["stand"]
    assert vs.stand_zu(JETZT, wurzel=tmp_path) == erg["stand"]


def test_rb_t4_lebenszeichen(tmp_path, monkeypatch):
    """T4: Fehlendes Lebenszeichen isoliert; altes Lebenszeichen ist kein Ausfall; pid/start fehlen."""
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "aus"}])
    _spur_schreiben(tmp_path, "4984-a", "form-rueckweisung", None, "2027-01-02T10:00:00Z", _url(4984, 1))
    fake, _ = _fake_gh([{"number": 4984, "state": "OPEN", "comments": []}])
    monkeypatch.setattr(cq, "aufruf", fake)

    # Fall 1: Datei fehlt
    daten = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", daten)
    assert daten["zuletzt"]["lesbar"] is False
    assert daten["zuletzt"]["grund"] == "Datei fehlt"
    assert daten["zuletzt"]["zeit"] is None
    assert daten["schalter"]["lesbar"] is True
    assert daten["entscheide"]["lesbar"] is True

    # Fall 2: Sehr altes Lebenszeichen (60 Tage alt) — kein Ausfall!
    alt_dt = JETZT - timedelta(days=60)
    alt = _iso(alt_dt)
    _lebenszeichen_schreiben(tmp_path, alt, "Entscheid gepostet", "4984-a")
    daten_alt = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", daten_alt)
    assert daten_alt["zuletzt"]["lesbar"] is True
    assert daten_alt["zuletzt"]["grund"] == ""
    assert daten_alt["zuletzt"]["zeit"] == alt_dt.astimezone().isoformat()
    assert "pid" not in daten_alt["zuletzt"]
    assert "start" not in daten_alt["zuletzt"]


@pytest.mark.parametrize("art", ["gh_fehlt", "exit_1", "zeitbudget", "graphql_fehler", "unvollstaendig"])
def test_rb_t5_github_ausfall(tmp_path, monkeypatch, art):
    """T5: Bei GitHub-Ausfall bleiben Entscheide (auch alte) sichtbar; wartet ist None, nie 0."""
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}])
    _lebenszeichen_schreiben(tmp_path, "2027-01-02T11:00:00Z")
    (tmp_path / "stempel" / "entscheide").mkdir(parents=True, exist_ok=True)
    alt_zeit = _iso(JETZT - timedelta(days=90))
    _spur_schreiben(tmp_path, "4984-alt-1", "liegen-gelassen", "sperrliste", alt_zeit, _url(4984, 10))
    _spur_schreiben(tmp_path, "4984-neu-1", "freigegeben", None, "2027-01-02T10:00:00Z", _url(4984, 11))

    def fehler_fn(args, timeout, nr):
        if art == "gh_fehlt":
            raise FileNotFoundError("gh nicht gefunden")
        if art == "exit_1":
            raise subprocess.CalledProcessError(1, args, stderr="network error")
        if art == "zeitbudget":
            raise subprocess.TimeoutExpired(args, timeout)
        if art == "graphql_fehler":
            return json.dumps({"errors": [{"type": "FORBIDDEN", "message": "rate limit"}]})
        if art == "unvollstaendig":
            # totalCount=5, aber nur 1 Knoten und hasNextPage=False
            return json.dumps({
                "data": {
                    "repository": {
                        "issues": {
                            "totalCount": 5,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [],
                        }
                    }
                }
            })
        raise AssertionError(art)

    fake, _ = _fake_gh([], fehler=fehler_fn)
    monkeypatch.setattr(cq, "aufruf", fake)

    daten = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", daten)
    assert daten["schalter"]["lesbar"] is True
    assert daten["zuletzt"]["lesbar"] is True
    assert daten["github"]["lesbar"] is False
    assert daten["github"]["grund"]
    assert daten["github"]["tickets"] is None
    assert daten["entscheide"]["lesbar"] is True
    assert daten["entscheide"]["aeltere"] == 0
    assert daten["entscheide"]["zahlen"]["wartet"] is None
    assert daten["entscheide"]["zahlen"]["liegt_bei_dir"] == 1
    assert daten["entscheide"]["zahlen"]["art_offen"] == 1
    assert len(daten["entscheide"]["eintraege"]) == 2
    for e in daten["entscheide"]["eintraege"]:
        assert e["ticket_offen"] is None
        assert e["art"] is None
        assert e["gegenstand"] is None
    by_id = {e["antrag_id"]: e for e in daten["entscheide"]["eintraege"]}
    assert by_id["4984-neu-1"]["wort"] == "freigegeben oder abgenommen"


def test_rb_t6_blaettern_vollstaendig(tmp_path, monkeypatch):
    """T6: 104 Kommentare (Antrag auf Seite 2) und 21 offene Tickets über 2 Seiten vollständig gelesen."""
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}])
    _lebenszeichen_schreiben(tmp_path, "2027-01-02T11:00:00Z")
    (tmp_path / "stempel" / "entscheide").mkdir(parents=True, exist_ok=True)

    # Ticket 5000 hat 104 Kommentare; der Antrag steht erst auf Kommentar 103 (Seite 2)
    ks = [
        {"url": _url(5000, 1000 + i), "body": f"Notiz {i}", "createdAt": _iso(JETZT - timedelta(hours=200 - i))}
        for i in range(104)
    ]
    ks[102] = {
        "url": _url(5000, 1102),
        "body": _antrag_body("5000-spaet-1", "admin", "Antrag auf Seite 2"),
        "createdAt": _iso(JETZT - timedelta(hours=2)),
    }
    offene = [{"number": 5000, "state": "OPEN", "comments": ks}]
    # Weitere 20 offene Tickets (insgesamt 21 -> 2 Seiten à 20)
    for n in range(5001, 5021):
        offene.append({
            "number": n,
            "state": "OPEN",
            "comments": [{
                "url": _url(n, 2000 + n),
                "body": _antrag_body(f"{n}-ok", "zielkarte", f"Gegenstand {n}"),
                "createdAt": _iso(JETZT - timedelta(hours=1)),
            }] if n == 5020 else [],
        })

    fake, aufrufe = _fake_gh(offene)
    monkeypatch.setattr(cq, "aufruf", fake)

    daten = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", daten)
    assert daten["github"]["lesbar"] is True
    assert daten["github"]["tickets"] == 21
    by_id = {e["antrag_id"]: e for e in daten["entscheide"]["eintraege"]}
    assert "5000-spaet-1" in by_id
    assert by_id["5000-spaet-1"]["gegenstand"] == "Antrag auf Seite 2"
    assert "5020-ok" in by_id
    assert len(aufrufe) >= 3  # 2 Issue-Seiten + mindestens 1 Kommentar-Folgeseite

    # Doppelte Kommentare auf Folgeseite dürfen fehlende Kommentare nicht auffüllen
    def doppelt_fn(args, timeout, nr):
        if nr == 1:
            return json.dumps({
                "data": {
                    "repository": {
                        "issues": {
                            "totalCount": 1,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [{
                                "number": 5000,
                                "state": "OPEN",
                                "comments": {
                                    "totalCount": 104,
                                    "pageInfo": {"hasNextPage": True, "endCursor": "100"},
                                    "nodes": ks[:100],
                                },
                            }],
                        }
                    }
                }
            })
        # Seite 2 wiederholt 4 bereits gelieferte Kommentare statt die fehlenden 4 zu liefern
        return json.dumps({
            "data": {
                "repository": {
                    "issue": {
                        "number": 5000,
                        "state": "OPEN",
                        "comments": {
                            "totalCount": 104,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": ks[:4],
                        },
                    }
                }
            }
        })

    fake_doppelt, _ = _fake_gh([], fehler=doppelt_fn)
    monkeypatch.setattr(cq, "aufruf", fake_doppelt)
    daten_doppelt = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", daten_doppelt)
    assert daten_doppelt["github"]["lesbar"] is False
    assert daten_doppelt["github"]["grund"] == "Antwort unvollständig"
    assert daten_doppelt["schalter"]["lesbar"] is True
    assert daten_doppelt["entscheide"]["lesbar"] is True


def test_rb_t7_spur_streng(tmp_path, monkeypatch):
    """T7: 8 ungültige Spur-Dateien gezählt, keine davon als Entscheid; Bot-Kommentar allein zählt nie."""
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}])
    _lebenszeichen_schreiben(tmp_path, "2027-01-02T11:00:00Z")
    (tmp_path / "stempel" / "entscheide").mkdir(parents=True, exist_ok=True)
    ordner = tmp_path / "stempel" / "entscheide"
    ordner.mkdir(parents=True, exist_ok=True)

    # 1. fremde Id (passt nicht zu ID_RE)
    _spur_schreiben(tmp_path, "keine_id", "freigegeben", None, "2027-01-02T10:00:00Z", _url(4984, 1))
    # 2. falscher Dateiname (antrag_id != stem)
    _spur_schreiben(tmp_path, "4984-a", "freigegeben", None, "2027-01-02T10:00:00Z", _url(4984, 2),
                    dateiname="4984-anders.json")
    # 3. unbekanntes Urteil
    _spur_schreiben(tmp_path, "4984-u", "unbekannt", None, "2027-01-02T10:00:00Z", _url(4984, 3))
    # 4. falscher Grund (Grund bei freigegeben)
    _spur_schreiben(tmp_path, "4984-g", "freigegeben", "sperrliste", "2027-01-02T10:00:00Z", _url(4984, 4))
    # 5. Zeit ohne Zone
    _spur_schreiben(tmp_path, "4984-z", "freigegeben", None, "2027-01-02T10:00:00", _url(4984, 5))
    # 6. Link eines anderen Tickets
    _spur_schreiben(tmp_path, "4984-l", "freigegeben", None, "2027-01-02T10:00:00Z", _url(9999, 6))
    # 7. kaputtes JSON
    (ordner / "4984-kaputt.json").write_text("{kaputt", encoding="utf-8")
    # 8. Feld `grund` fehlt vollständig
    (ordner / "4984-ohne-grund.json").write_text(
        json.dumps({
            "antrag_id": "4984-ohne-grund",
            "urteil": "freigegeben",
            "zeit": "2027-01-02T10:00:00Z",
            "kommentar_url": _url(4984, 7),
        }),
        encoding="utf-8",
    )

    # Dazu ein Bot-Kommentar ohne Spur auf GitHub (darf nie als Entscheid zählen)
    kommentare = [
        {
            "url": _url(4984, 50),
            "body": _antrag_body("4984-nur-kommentar", "admin", "Ohne Spur"),
            "createdAt": "2027-01-02T09:00:00Z",
        },
        {
            "url": _url(4984, 51),
            "body": _entscheid_body("4984-nur-kommentar", "freigegeben"),
            "createdAt": "2027-01-02T09:05:00Z",
        },
    ]
    fake, _ = _fake_gh([{"number": 4984, "state": "OPEN", "comments": kommentare}])
    monkeypatch.setattr(cq, "aufruf", fake)

    daten = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", daten)
    assert daten["entscheide"]["lesbar"] is True
    assert daten["entscheide"]["nicht_lesbar"] == 8
    # Nur der Antrag ohne Spur erscheint als `wartet`, keiner der 8 kaputten und kein Entscheid aus Kommentar
    assert len(daten["entscheide"]["eintraege"]) == 1
    assert daten["entscheide"]["eintraege"][0]["antrag_id"] == "4984-nur-kommentar"
    assert daten["entscheide"]["eintraege"][0]["lage"] == "wartet"


def test_rb_t8_spur_ordner_nicht_lesbar(tmp_path, monkeypatch):
    """T8: Fehlender/unlesbarer Spur-Ordner -> `lesbar=False`, `zahlen=None`, kein Ersatz; leerer Ordner -> ok."""
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}])
    _lebenszeichen_schreiben(tmp_path, "2027-01-02T11:00:00Z")
    kommentare = [
        {"url": _url(4984, 1), "body": _antrag_body("4984-a", "admin", "Probe"), "createdAt": "2027-01-02T09:00:00Z"},
        {"url": _url(4984, 2), "body": _entscheid_body("4984-a", "freigegeben"), "createdAt": "2027-01-02T09:05:00Z"},
    ]
    fake, _ = _fake_gh([{"number": 4984, "state": "OPEN", "comments": kommentare}])
    monkeypatch.setattr(cq, "aufruf", fake)

    # 1. Ordner fehlt
    d1 = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", d1)
    assert d1["entscheide"]["lesbar"] is False
    assert d1["entscheide"]["grund"] == "Ordner fehlt"
    assert d1["entscheide"]["zahlen"] is None
    assert d1["entscheide"]["nicht_lesbar"] is None
    assert d1["entscheide"]["aeltere"] is None
    assert d1["entscheide"]["eintraege"] == []

    # 2. Ordner existiert, aber kein Zugriff
    ordner = tmp_path / "stempel" / "entscheide"
    ordner.mkdir(parents=True, exist_ok=True)
    orig_iterdir = Path.iterdir

    def deny(self):
        if self == ordner:
            raise PermissionError("verweigert")
        return orig_iterdir(self)

    monkeypatch.setattr(Path, "iterdir", deny)
    d2 = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", d2)
    assert d2["entscheide"]["lesbar"] is False
    assert d2["entscheide"]["grund"] == "kein Zugriff"
    assert d2["entscheide"]["zahlen"] is None
    assert d2["entscheide"]["eintraege"] == []

    # 3. Gegenfall: leerer Ordner (lesbar)
    monkeypatch.setattr(Path, "iterdir", orig_iterdir)
    d3 = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", d3)
    assert d3["entscheide"]["lesbar"] is True
    assert d3["entscheide"]["nicht_lesbar"] == 0
    assert d3["entscheide"]["zahlen"]["wartet"] == 1
    assert d3["entscheide"]["zahlen"]["freigegeben"] == 0


def test_rb_t9_wartet_und_fenster(tmp_path, monkeypatch):
    """T9: Wartesätze je Schalterstand, kaputte Spur, verbrauchte Freigabe, Fenster 30 Tage, Sonder-Tickets."""
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    _lebenszeichen_schreiben(tmp_path, "2027-01-02T11:00:00Z")
    ordner = tmp_path / "stempel" / "entscheide"
    ordner.mkdir(parents=True, exist_ok=True)

    # 1. Kaputte Spur zu Antrag 6001-kaputt -> zählt NICHT als wartet
    (ordner / "6001-kaputt.json").write_text("{kaputt", encoding="utf-8")
    # 2. Verbrauchte Freigabe (Spur da, keine Beleg-Datei unter freigaben/) -> zählt als freigegeben, NICHT wartet
    _spur_schreiben(tmp_path, "6001-verbraucht", "freigegeben", None, "2027-01-02T10:00:00Z", _url(6001, 20))
    # 3. Geschlossenes Ticket 6002: exakt 30 Tage alt (noch im Fenster) vs 30 Tage + 1 Sekunde (zu alt -> aeltere)
    grenze_drin = _iso(JETZT - timedelta(days=30))
    grenze_raus = _iso(JETZT - timedelta(days=30, seconds=1))
    _spur_schreiben(tmp_path, "6002-drin", "liegen-gelassen", "sperrliste", grenze_drin, _url(6002, 30))
    _spur_schreiben(tmp_path, "6002-raus", "liegen-gelassen", "sperrliste", grenze_raus, _url(6002, 31))
    # 4. Offenes Ticket 6003 ohne Label (nicht in offene_issues, aber in extra_issues) -> nachgelesen, auch >30 Tage gezeigt
    _spur_schreiben(tmp_path, "6003-ohnelabel", "liegen-gelassen", "x2",
                    _iso(JETZT - timedelta(days=60)), _url(6003, 40))
    # 5. Unbekanntes Ticket 6004 (NOT_FOUND) -> ohne Fenster gezeigt, ticket_offen=None
    _spur_schreiben(tmp_path, "6004-weg", "liegen-gelassen", "sperrliste",
                    _iso(JETZT - timedelta(days=60)), _url(6004, 50))

    offene = [{
        "number": 6001,
        "state": "OPEN",
        "comments": [
            {"url": _url(6001, 10), "body": _antrag_body("6001-kaputt", "admin", "Kaputt"), "createdAt": "2027-01-02T08:00:00Z"},
            {"url": _url(6001, 11), "body": _antrag_body("6001-verbraucht", "admin", "Verbraucht"), "createdAt": "2027-01-02T08:05:00Z"},
            # Doppelter wartender Antrag: zählt einmal mit dem jüngsten
            {"url": _url(6001, 12), "body": _antrag_body("6001-warte", "admin", "Warte alt"), "createdAt": "2027-01-02T08:10:00Z"},
            {"url": _url(6001, 13), "body": _antrag_body("6001-warte", "admin", "Warte neu"), "createdAt": "2027-01-02T08:20:00Z"},
        ],
    }]
    extra = {
        6002: {"number": 6002, "state": "CLOSED", "comments": []},
        6003: {"number": 6003, "state": "OPEN", "comments": [
            {"url": _url(6003, 39), "body": _antrag_body("6003-ohnelabel", "admin", "Ohne Label"), "createdAt": "2026-11-01T08:00:00Z"},
        ]},
    }
    fake, _ = _fake_gh(offene, extra)
    monkeypatch.setattr(cq, "aufruf", fake)

    # Schalter AN
    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}])
    d_an = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", d_an)
    by_id = {e["antrag_id"]: e for e in d_an["entscheide"]["eintraege"]}
    assert d_an["entscheide"]["nicht_lesbar"] == 1
    assert d_an["entscheide"]["aeltere"] == 1
    assert "6001-kaputt" not in by_id
    assert "6002-raus" not in by_id
    assert by_id["6001-verbraucht"]["lage"] == "freigegeben"
    assert by_id["6001-warte"]["lage"] == "wartet"
    assert by_id["6001-warte"]["wort"] == "wartet auf den Bot"
    assert by_id["6001-warte"]["gegenstand"] == "Warte neu"
    assert by_id["6002-drin"]["lage"] == "lag_bei_dir"
    assert by_id["6002-drin"]["wort"] == "lag bei Dir, Ticket geschlossen"
    assert by_id["6002-drin"]["ticket_offen"] is False
    assert by_id["6003-ohnelabel"]["lage"] == "liegt_bei_dir"
    assert by_id["6003-ohnelabel"]["ticket_offen"] is True
    assert by_id["6003-ohnelabel"]["gegenstand"] == "Ohne Label"
    assert by_id["6004-weg"]["lage"] == "liegt_bei_dir"
    assert by_id["6004-weg"]["ticket_offen"] is None
    assert "Ticket-Zustand nicht geprüft: Ticket nicht gefunden" in by_id["6004-weg"]["wort"]

    # Schalter AUS -> Wartesatz „Bot ist aus, Antrag wartet“
    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "aus"}])
    d_aus = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", d_aus)
    w_aus = next(e for e in d_aus["entscheide"]["eintraege"] if e["antrag_id"] == "6001-warte")
    assert w_aus["wort"] == "Bot ist aus, Antrag wartet"

    # Schalter NICHT LESBAR -> Wartesatz nennt nicht „aus“
    (tmp_path / "vertretung.json").unlink()
    d_un = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", d_un)
    w_un = next(e for e in d_un["entscheide"]["eintraege"] if e["antrag_id"] == "6001-warte")
    assert "aus" not in w_un["wort"].lower().split()
    assert "wartet" in w_un["wort"].lower()


def _gueltige_daten():
    t = "2027-01-02T12:00:00Z"
    return {
        "schalter": {"lesbar": True, "grund": "", "geprueft_um": t, "stand": "an", "seit": "2027-01-01T08:00:00Z"},
        "zuletzt": {"lesbar": True, "grund": "", "geprueft_um": t, "zeit": "2027-01-02T11:00:00Z",
                    "schritt": "Beleg geschrieben", "antrag_id": "4984-a"},
        "github": {"lesbar": True, "grund": "", "geprueft_um": t, "tickets": 1},
        "entscheide": {
            "lesbar": True,
            "grund": "",
            "geprueft_um": t,
            "fenster_tage": 30,
            "nicht_lesbar": 0,
            "aeltere": 0,
            "zahlen": {
                "liegt_bei_dir": 1,
                "wartet": 0,
                "freigegeben": 0,
                "abgenommen": 0,
                "art_offen": 0,
                "zurueckgewiesen": 0,
                "lag_bei_dir": 0,
            },
            "eintraege": [{
                "antrag_id": "4984-a",
                "ticket": 4984,
                "ticket_offen": True,
                "art": "admin",
                "gegenstand": "Probe",
                "lage": "liegt_bei_dir",
                "wort": "liegt bei Dir · Sperrliste",
                "zeit": "2027-01-02T10:00:00Z",
                "url": _url(4984, 1),
            }],
        },
    }


def test_rb_t10_schema_widersprueche():
    """T10: `schema_pruefen('review_bot', ...)` fängt jeden Widerspruch des Datenvertrags."""
    import cockpit_erzeuger as ce

    basis = _gueltige_daten()
    ce.schema_pruefen("review_bot", basis)

    def mutieren(fn):
        d = deepcopy(basis)
        fn(d)
        with pytest.raises(ValueError):
            ce.schema_pruefen("review_bot", d)

    # 1. nicht lesbar ohne Grund
    mutieren(lambda d: d["schalter"].update(lesbar=False, grund="", stand=None, seit=None))
    # 2. nicht lesbar mit Wert
    mutieren(lambda d: d["schalter"].update(lesbar=False, grund="Datei fehlt", stand="aus", seit=None))
    # 3. lesbar mit Grund
    mutieren(lambda d: d["schalter"].update(grund="irgendwas"))
    # 4. entscheide nicht lesbar mit Liste oder Zahlen
    mutieren(lambda d: d["entscheide"].update(lesbar=False, grund="Ordner fehlt", nicht_lesbar=None, aeltere=None, zahlen=None))
    # 5. wartet None trotz lesbarem GitHub
    mutieren(lambda d: d["entscheide"]["zahlen"].update(wartet=None))
    # 6. wartet 0 trotz nicht lesbarem GitHub
    def _gh_aus_mit_wartet(d):
        d["github"].update(lesbar=False, grund="Abruf fehlgeschlagen", tickets=None)
        d["entscheide"]["eintraege"][0].update(ticket_offen=None, art=None, gegenstand=None)
    mutieren(_gh_aus_mit_wartet)
    # 7. Summe von zahlen != len(eintraege)
    mutieren(lambda d: d["entscheide"]["zahlen"].update(freigegeben=1))
    # 8. Einzelzahl passt nicht zu lage
    def _falsche_lage_zahl(d):
        d["entscheide"]["zahlen"].update(liegt_bei_dir=0, freigegeben=1)
    mutieren(_falsche_lage_zahl)
    # 9. doppelte antrag_id
    def _doppelt(d):
        d["entscheide"]["eintraege"].append(deepcopy(d["entscheide"]["eintraege"][0]))
        d["entscheide"]["zahlen"]["liegt_bei_dir"] = 2
    mutieren(_doppelt)
    # 10. wartet an geschlossenem Ticket
    def _wartet_zu(d):
        d["entscheide"]["eintraege"][0].update(lage="wartet", ticket_offen=False)
        d["entscheide"]["zahlen"].update(liegt_bei_dir=0, wartet=1)
    mutieren(_wartet_zu)
    # 11. lag_bei_dir an offenem Ticket
    def _lag_offen(d):
        d["entscheide"]["eintraege"][0].update(lage="lag_bei_dir", ticket_offen=True)
        d["entscheide"]["zahlen"].update(liegt_bei_dir=0, lag_bei_dir=1)
    mutieren(_lag_offen)
    # 12. liegt_bei_dir an geschlossenem Ticket
    mutieren(lambda d: d["entscheide"]["eintraege"][0].update(ticket_offen=False))
    # 13. ohne GitHub darf ticket_offen/art/gegenstand nicht gesetzt sein
    def _gh_aus_mit_zusatz(d):
        d["github"].update(lesbar=False, grund="Abruf fehlgeschlagen", tickets=None)
        d["entscheide"]["zahlen"].update(wartet=None)
    mutieren(_gh_aus_mit_zusatz)


@pytest.fixture(scope="module")
def _rb_glance(tmp_path_factory):
    """V2: eine Glance-Instanz für T11–T15 gemeinsam."""
    import cockpit_erzeuger as ce
    import test_cockpit_seite as seite

    with seite.glance_starten(tmp_path_factory.mktemp("glance-rb"), True) as (url, ziel):
        pfad = ziel / "assets/daten/review_bot.json"
        zaehler = [0]

        def setzen(daten, *, zustand="ok", fehler=None):
            zaehler[0] += 1
            zeit = f"2027-01-02T12:00:{zaehler[0]:02d}Z"
            ce.schema_pruefen("review_bot", daten)
            ce.json_schreiben(pfad, {
                "schema": 1,
                "quelle": "review_bot",
                "erzeugt_um": zeit,
                "versuch_um": zeit,
                "zustand": zustand,
                "fehler": fehler,
                "dauer_s": 0.1,
                "daten": daten,
            })
            marke = f'data-erzeugt="{zeit}"'
            seite.warte_auf(
                lambda: marke in seite.kachel_html(seite.http(url + "/api/pages/uebersicht/content/"), "rb_bot"),
                "Glance liefert neue review_bot.json auf uebersicht nicht aus",
            )
            seite.warte_auf(
                lambda: marke in seite.http(url + "/api/pages/rb_bot-detail/content/"),
                "Glance liefert neue review_bot.json auf rb_bot-detail nicht aus",
            )
            return zeit

        yield url, setzen


@contextmanager
def _rb_browser(*, viewport=None):
    exe = os.environ.get("KS_COCKPIT_BROWSER")
    if not exe:
        pytest.skip("bewusst: Browser-Probe nur mit ausdrücklich benanntem KS_COCKPIT_BROWSER")
    from playwright.sync_api import sync_playwright

    with (
        sync_playwright() as pw,
        pw.chromium.launch(executable_path=exe, headless=True) as br,
        br.new_context(**({"viewport": viewport} if viewport else {})) as ctx,
    ):
        ctx.set_default_timeout(15000)
        yield ctx.new_page()


def test_rb_t11_kachel_und_seite(_rb_glance):
    """T11: Gerenderte Kachel und Detailseite: gut, je Teil ausgefallen, ganze Quelle ausgefallen, HTML escaped."""
    import test_cockpit_seite as seite
    from bs4 import BeautifulSoup

    url, setzen_roh = _rb_glance

    def setzen(daten, *, zustand="ok", fehler=None):
        setzen_roh(daten, zustand=zustand, fehler=fehler)
        kachel = BeautifulSoup(
            seite.kachel_html(seite.http(url + "/api/pages/uebersicht/content/"), "rb_bot"),
            "html.parser",
        ).select_one("#p-rb_bot")
        detail = BeautifulSoup(
            seite.http(url + "/api/pages/rb_bot-detail/content/"),
            "html.parser",
        ).select_one("#p-rb_bot")
        return kachel, detail

    # 1. Gut + HTML im Gegenstand
    gut = _gueltige_daten()
    gut["entscheide"]["eintraege"][0]["gegenstand"] = 'Probe <img src=x onerror=alert(1)> & Text'
    k, d = setzen(gut)
    assert k["data-dienst-ausfall"] == "false"
    assert d["data-dienst-ausfall"] == "false"
    assert k.select("img") == []
    assert d.select("img") == []
    k_text = k.get_text(" ", strip=True)
    d_text = d.get_text(" ", strip=True)
    for text in (k_text, d_text):
        assert "Schalter: an" in text
        assert "Zuletzt gearbeitet:" in text
        assert "Liegt bei Dir: 1" in text
        assert "Wartet auf den Bot: 0" in text
        assert "<img src=x onerror=alert(1)>" in text
    assert k.select_one('a[href="/rb_bot-detail"]') is not None
    assert d.select_one(".detail-liste") is not None

    # 2. Schalter nicht lesbar -> rot, kein "aus", Entscheide bleiben
    s_aus = deepcopy(gut)
    s_aus["schalter"].update(lesbar=False, grund="Datei fehlt", stand=None, seit=None)
    k, d = setzen(s_aus)
    assert k["data-dienst-ausfall"] == "true"
    assert "Schalter: nicht lesbar: Datei fehlt" in k.get_text(" ", strip=True)
    assert "Schalter: aus" not in k.get_text(" ", strip=True)
    assert "Liegt bei Dir: 1" in k.get_text(" ", strip=True)

    # 3. Zuletzt gearbeitet nicht lesbar -> rot
    z_aus = deepcopy(gut)
    z_aus["zuletzt"].update(lesbar=False, grund="Datei fehlt", zeit=None, schritt=None, antrag_id=None)
    k, _ = setzen(z_aus)
    assert k["data-dienst-ausfall"] == "true"
    assert "Zuletzt gearbeitet: nicht lesbar: Datei fehlt" in k.get_text(" ", strip=True)

    # 4. GitHub nicht lesbar -> rot, Ticket-Zustand nicht geprüft, Wartet unbekannt, Antrag-Id sichtbar
    gh_aus = deepcopy(gut)
    gh_aus["github"].update(lesbar=False, grund="Abruf fehlgeschlagen", tickets=None)
    gh_aus["entscheide"]["zahlen"]["wartet"] = None
    gh_aus["entscheide"]["eintraege"][0].update(ticket_offen=None, art=None, gegenstand=None)
    k, d = setzen(gh_aus)
    assert k["data-dienst-ausfall"] == "true"
    kt = k.get_text(" ", strip=True)
    assert "Ticket-Zustand nicht geprüft: Abruf fehlgeschlagen" in kt
    assert "auch ältere und solche an geschlossenen Tickets" in kt
    assert "Wartet auf den Bot: unbekannt" in kt
    assert "4984-a" in kt
    assert "4984-a" in d.get_text(" ", strip=True)

    # 5. Spur-Ordner nicht lesbar -> rot, keine Zahlen
    sp_aus = deepcopy(gut)
    sp_aus["entscheide"].update(lesbar=False, grund="Ordner fehlt", nicht_lesbar=None, aeltere=None,
                                zahlen=None, eintraege=[])
    k, d = setzen(sp_aus)
    assert k["data-dienst-ausfall"] == "true"
    kt = k.get_text(" ", strip=True)
    assert "Entscheide nicht lesbar: Ordner fehlt" in kt
    assert "Liegt bei Dir:" not in kt
    assert d.select_one(".detail-liste") is None

    # 6. Ganze Quelle ausgefallen mit letzten guten Daten -> Ausfall-Kopf + „zuletzt gelesen: an“
    k, d = setzen(gut, zustand="ausgefallen",
                  fehler={"art": "zeitgrenze", "text": "V2: Quelle nach 120 s beendet",
                          "seit": "2027-01-02T12:00:00Z"})
    assert k["data-dienst-ausfall"] == "true"
    for node in (k, d):
        nt = node.get_text(" ", strip=True)
        assert "Quelle ausgefallen · letzter Stand" in nt
        assert "Schalter: zuletzt gelesen: an" in nt


def test_rb_t12_detailseite_nur_eigene_koepfe(_rb_glance):
    """T12: `rb_bot-detail` trägt nur die eigenen Köpfe, keine fremden `e8`-Dienste-Kopfkarten."""
    url, setzen = _rb_glance
    setzen(_gueltige_daten())
    with _rb_browser(viewport={"width": 1280, "height": 900}) as page:
        page.goto(url + "/rb_bot-detail")
        page.locator("#p-rb_bot .rb-koepfe").wait_for(state="visible")
        assert page.locator(".detail-kopf .dk-zahlen").count() == 0
        assert page.locator(".dk-e8-dienste").count() == 0
        kopf_text = page.locator(".detail-kopf").inner_text()
        for fremd in (
            "Dienste oben",
            "Dienste unten",
            "Prometheus-Serien",
            "Aufträge oben",
            "Aufträge unten",
            "Bestand nicht ermittelt",
        ):
            assert fremd not in kopf_text
        eigen_text = page.locator("#p-rb_bot .rb-koepfe").inner_text()
        assert "Schalter:" in eigen_text
        assert "Zuletzt gearbeitet:" in eigen_text


def test_rb_t13_detail_spalten_fluchten(_rb_glance):
    """T13: Kopfzeile und Zeilen der Detail-Liste fluchten über die linken Kanten; Gegenstand ist am breitesten."""
    url, setzen = _rb_glance
    daten = _gueltige_daten()
    daten["entscheide"]["eintraege"][0]["gegenstand"] = "Ein langer Gegenstandstext für die Spaltenbreiten-Messung"
    setzen(daten)
    with _rb_browser(viewport={"width": 1280, "height": 900}) as page:
        page.goto(url + "/rb_bot-detail")
        page.locator(".detail-liste.dl-e7-rb .dl-eintrag > summary").first.wait_for(state="visible")
        messung = page.evaluate("""() => {
            const kopf = Array.from(document.querySelectorAll('.dl-spalten.dl-e7-rb > span')).map(el => {
                const r = el.getBoundingClientRect();
                return {text: el.textContent.trim(), left: r.left, width: r.width};
            });
            const zeile = Array.from(document.querySelectorAll('.detail-liste.dl-e7-rb .dl-eintrag > summary')[0].querySelectorAll(':scope > span')).map(el => {
                const r = el.getBoundingClientRect();
                return {text: el.textContent.trim(), left: r.left, width: r.width};
            });
            return {kopf, zeile};
        }""")
        kopf = messung["kopf"]
        zeile = messung["zeile"]
        assert [c["text"] for c in kopf] == ["Zeit", "Ticket", "Gegenstand", "Stand"]
        assert len(zeile) == 4
        for idx in range(4):
            assert abs(kopf[idx]["left"] - zeile[idx]["left"]) <= 1.0, (
                f"Spalte {idx} ({kopf[idx]['text']}) verschoben: Kopf left={kopf[idx]['left']}, Zeile left={zeile[idx]['left']}"
            )
        assert zeile[2]["width"] > max(zeile[0]["width"], zeile[1]["width"], zeile[3]["width"]), (
            f"Gegenstand nicht am breitesten: {[round(c['width'], 1) for c in zeile]}"
        )


def test_rb_t14_zeiten_eine_zone(_rb_glance, tmp_path, monkeypatch):
    """T14: Dieselbe feste Zeit in zwei Versätzen erscheint in Kachel, Kopf und Detail-Liste in einer (örtlichen) Zone."""
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    url, setzen = _rb_glance
    # Fester Zeitpunkt 2027-01-02 00:57 UTC in zwei verschiedenen Eingabe-Versätzen (UTC und +05:00)
    fest_utc = datetime(2027, 1, 2, 0, 57, tzinfo=timezone.utc)
    zeit_utc_text = "2027-01-02T00:57:00Z"
    zeit_plus5_text = "2027-01-02T05:57:00+05:00"
    erwartet_lokal = fest_utc.astimezone()
    erwartet_hm = erwartet_lokal.strftime("%H:%M")

    _schalter_schreiben(tmp_path, [{"zeit": zeit_utc_text, "stand": "an"}])
    _lebenszeichen_schreiben(tmp_path, zeit_plus5_text, "Entscheid gepostet", "4984-tz-1")
    _spur_schreiben(tmp_path, "4984-tz-1", "liegen-gelassen", "sperrliste", zeit_plus5_text, _url(4984, 700))
    fake, _ = _fake_gh([{
        "number": 4984,
        "state": "OPEN",
        "comments": [{
            "url": _url(4984, 699),
            "body": _antrag_body("4984-tz-1", "admin", "Zeitzonen-Probe"),
            "createdAt": zeit_utc_text,
        }],
    }])
    monkeypatch.setattr(cq, "aufruf", fake)

    daten = rb.lesen(wurzel=tmp_path, jetzt=fest_utc)
    # Alle ausgegebenen Zeiten tragen den örtlichen Versatz (wie jetzt_iso())
    erwartet_offset = erwartet_lokal.utcoffset()
    for feld, wert in (
        ("schalter.seit", daten["schalter"]["seit"]),
        ("schalter.geprueft_um", daten["schalter"]["geprueft_um"]),
        ("zuletzt.zeit", daten["zuletzt"]["zeit"]),
        ("zuletzt.geprueft_um", daten["zuletzt"]["geprueft_um"]),
        ("github.geprueft_um", daten["github"]["geprueft_um"]),
        ("entscheide.geprueft_um", daten["entscheide"]["geprueft_um"]),
        ("eintrag.zeit", daten["entscheide"]["eintraege"][0]["zeit"]),
    ):
        dt = datetime.fromisoformat(wert)
        assert dt.utcoffset() == erwartet_offset, f"{feld}={wert} hat nicht den örtlichen Versatz {erwartet_offset}"
        assert not wert.endswith("Z") or erwartet_offset == timedelta(0), f"{feld}={wert} ist noch UTC-Z"

    setzen(daten)
    with _rb_browser(viewport={"width": 1280, "height": 900}) as page:
        page.goto(url + "/uebersicht#g2")
        page.locator("#g2[open] #p-rb_bot .rb-liste").wait_for(state="visible")
        kachel_koepfe = page.locator("#p-rb_bot .rb-koepfe").inner_text()
        kachel_liste = page.locator("#p-rb_bot .rb-liste").inner_text()
        assert f"seit 02.01. {erwartet_hm}" in kachel_koepfe, kachel_koepfe
        assert f"geprüft 02.01. {erwartet_hm}" in kachel_koepfe, kachel_koepfe
        assert f"Zuletzt gearbeitet: 02.01. {erwartet_hm}" in kachel_koepfe, kachel_koepfe
        assert f"02.01. {erwartet_hm}" in kachel_liste, kachel_liste

        page.goto(url + "/rb_bot-detail")
        page.locator(".detail-liste.dl-e7-rb .dl-eintrag > summary .dl-zeit").first.wait_for(state="visible")
        detail_koepfe = page.locator("#p-rb_bot .rb-koepfe").inner_text()
        detail_zeit = page.locator(".detail-liste.dl-e7-rb .dl-eintrag > summary .dl-zeit").first.inner_text()
        assert f"seit 02.01. {erwartet_hm}" in detail_koepfe, detail_koepfe
        assert f"Zuletzt gearbeitet: 02.01. {erwartet_hm}" in detail_koepfe, detail_koepfe
        assert erwartet_hm in detail_zeit, detail_zeit


def test_rb_t15_liegt_bei_dir_zuerst(_rb_glance):
    """T15: Startreihenfolge auf Detailseite ist Liegt bei Dir -> wartet -> Rest; Neueste/Älteste bleiben wählbar."""
    url, setzen = _rb_glance
    daten = _gueltige_daten()
    # Bewusst umgekehrte Zeiten: freigegeben am jüngsten, wartet in der Mitte, liegt_bei_dir am ältesten.
    # Quelle liefert bereits in Quellreihenfolge: liegt_bei_dir (09:00, 08:00), wartet (10:00), freigegeben (11:00).
    t_neu_frei = datetime(2027, 1, 2, 11, 0, tzinfo=timezone.utc).astimezone().isoformat()
    t_wartet = datetime(2027, 1, 2, 10, 0, tzinfo=timezone.utc).astimezone().isoformat()
    t_lbd_neu = datetime(2027, 1, 2, 9, 0, tzinfo=timezone.utc).astimezone().isoformat()
    t_lbd_alt = datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc).astimezone().isoformat()
    daten["entscheide"]["zahlen"] = {
        "liegt_bei_dir": 2,
        "wartet": 1,
        "freigegeben": 1,
        "abgenommen": 0,
        "art_offen": 0,
        "zurueckgewiesen": 0,
        "lag_bei_dir": 0,
    }
    daten["entscheide"]["eintraege"] = [
        {
            "antrag_id": "4984-lbd-neu",
            "ticket": 4984,
            "ticket_offen": True,
            "art": "admin",
            "gegenstand": "Liegt bei Dir jung",
            "lage": "liegt_bei_dir",
            "wort": "liegt bei Dir · Sperrliste",
            "zeit": t_lbd_neu,
            "url": _url(4984, 201),
        },
        {
            "antrag_id": "4984-lbd-alt",
            "ticket": 4984,
            "ticket_offen": True,
            "art": "admin",
            "gegenstand": "Liegt bei Dir alt",
            "lage": "liegt_bei_dir",
            "wort": "liegt bei Dir · mehrdeutig oder anderer Halt",
            "zeit": t_lbd_alt,
            "url": _url(4984, 202),
        },
        {
            "antrag_id": "4984-wartet",
            "ticket": 4984,
            "ticket_offen": True,
            "art": "admin",
            "gegenstand": "Wartender Antrag",
            "lage": "wartet",
            "wort": "wartet auf den Bot",
            "zeit": t_wartet,
            "url": _url(4984, 203),
        },
        {
            "antrag_id": "4984-frei",
            "ticket": 4984,
            "ticket_offen": True,
            "art": "admin",
            "gegenstand": "Jüngste Freigabe",
            "lage": "freigegeben",
            "wort": "freigegeben",
            "zeit": t_neu_frei,
            "url": _url(4984, 204),
        },
    ]
    setzen(daten)

    def reihenfolge(page):
        return page.locator(".detail-liste.dl-e7-rb .dl-eintrag > summary .dl-titel").all_inner_texts()

    with _rb_browser(viewport={"width": 1280, "height": 900}) as page:
        page.goto(url + "/rb_bot-detail")
        page.locator(".dl-bedienung").wait_for(state="visible")
        assert reihenfolge(page) == [
            "Liegt bei Dir jung",
            "Liegt bei Dir alt",
            "Wartender Antrag",
            "Jüngste Freigabe",
        ]
        # Neueste zuerst wählbar
        page.locator("select.dl-reihenfolge").select_option(label="Neueste zuerst")
        assert reihenfolge(page) == [
            "Jüngste Freigabe",
            "Wartender Antrag",
            "Liegt bei Dir jung",
            "Liegt bei Dir alt",
        ]
        # Älteste zuerst wählbar
        page.locator("select.dl-reihenfolge").select_option(label="Älteste zuerst")
        assert reihenfolge(page) == [
            "Liegt bei Dir alt",
            "Liegt bei Dir jung",
            "Wartender Antrag",
            "Jüngste Freigabe",
        ]


@pytest.mark.parametrize("ort,zeit", [
    ("schalter", "1969-12-31T23:59:59Z"),
    ("schalter", "9999-12-31T23:59:59-12:00"),
    ("lebenszeichen", "1969-12-31T23:59:59Z"),
    ("lebenszeichen", "0001-01-01T00:00:00+12:00"),
    ("spur", "1969-12-31T23:59:59Z"),
    ("spur", "9999-12-31T23:59:59-12:00"),
    ("antrag", "1969-12-31T23:59:59Z"),
    ("antrag", "0001-01-01T00:00:00+12:00"),
])
def test_rb_t16_zeit_am_rand(tmp_path, monkeypatch, ort, zeit):
    """T16: Zeit vor 1970 oder am Rand des Datumsbereichs reißt nie `lesen()` ab."""
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    gueltig = "2027-01-02T10:00:00Z"
    _schalter_schreiben(tmp_path, [{"zeit": zeit if ort == "schalter" else "2027-01-01T08:00:00Z", "stand": "an"}])
    _lebenszeichen_schreiben(tmp_path, zeit if ort == "lebenszeichen" else "2027-01-02T11:00:00Z")
    _spur_schreiben(tmp_path, "4984-ok", "form-rueckweisung", None, gueltig, _url(4984, 1))
    if ort == "spur":
        _spur_schreiben(tmp_path, "4985-rand", "liegen-gelassen", "sperrliste", zeit, _url(4985, 2))

    kommentare = [{
        "url": _url(4984, 10),
        "body": _antrag_body("4984-rand-antrag", "admin", "Rand-Antrag"),
        "createdAt": zeit if ort == "antrag" else "2027-01-02T09:00:00Z",
    }]
    extra = {4985: {"number": 4985, "state": "CLOSED", "comments": []}}
    fake, _ = _fake_gh([{"number": 4984, "state": "OPEN", "comments": kommentare}], extra)
    monkeypatch.setattr(cq, "aufruf", fake)

    daten = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", daten)

    ueberlauf_immer = zeit.startswith(("0001-", "9999-"))
    if ort == "schalter":
        assert daten["zuletzt"]["lesbar"] is True
        assert daten["github"]["lesbar"] is True
        assert daten["entscheide"]["lesbar"] is True
        if ueberlauf_immer:
            assert daten["schalter"]["lesbar"] is False
            assert daten["schalter"]["stand"] is None
    elif ort == "lebenszeichen":
        assert daten["schalter"]["lesbar"] is True
        assert daten["github"]["lesbar"] is True
        assert daten["entscheide"]["lesbar"] is True
        if ueberlauf_immer:
            assert daten["zuletzt"]["lesbar"] is False
    elif ort == "spur":
        assert daten["schalter"]["lesbar"] is True
        assert daten["zuletzt"]["lesbar"] is True
        assert daten["github"]["lesbar"] is True
        assert daten["entscheide"]["lesbar"] is True
        if ueberlauf_immer:
            assert daten["entscheide"]["nicht_lesbar"] == 1
    elif ort == "antrag":
        assert daten["schalter"]["lesbar"] is True
        assert daten["zuletzt"]["lesbar"] is True
        assert daten["entscheide"]["lesbar"] is True
        if ueberlauf_immer:
            assert daten["github"]["lesbar"] is False
            assert daten["github"]["grund"] == "Antwort unvollständig"


@pytest.mark.parametrize("fall", [
    "liste_statt_objekt",
    "pageinfo_null",
    "hasnextpage_kein_bool",
    "null_knoten_issues",
    "null_knoten_kommentare",
    "exit_1_json_liste",
    "alias_fehlt_ohne_not_found",
    "alias_null_ohne_not_found",
    "kommentar_body_null",
    "kommentar_url_null",
    "offen_state_geschlossen",
    "offen_state_unbekannt",
    "nachlesen_state_unbekannt",
])
def test_rb_t17_github_falsch_geformt(tmp_path, monkeypatch, fall):
    """T17: Falsch geformte GitHub-Antwort macht nur den GitHub-Teil zu „Antwort unvollständig“."""
    import cockpit_erzeuger as ce
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}])
    _lebenszeichen_schreiben(tmp_path, "2027-01-02T11:00:00Z")
    _spur_schreiben(tmp_path, "4984-bleibt", "liegen-gelassen", "sperrliste", "2027-01-02T10:00:00Z", _url(4984, 1))

    leere_offene = json.dumps({
        "data": {
            "repository": {
                "issues": {
                    "totalCount": 0,
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                    "nodes": [],
                }
            }
        }
    })

    def fehler_fn(args, timeout, nr):
        if fall == "liste_statt_objekt":
            return json.dumps([{"unexpected": True}])
        if fall == "pageinfo_null":
            return json.dumps({
                "data": {"repository": {"issues": {"totalCount": 0, "pageInfo": None, "nodes": []}}}
            })
        if fall == "hasnextpage_kein_bool":
            return json.dumps({
                "data": {
                    "repository": {
                        "issues": {
                            "totalCount": 0,
                            "pageInfo": {"hasNextPage": None, "endCursor": None},
                            "nodes": [],
                        }
                    }
                }
            })
        if fall == "null_knoten_issues":
            return json.dumps({
                "data": {
                    "repository": {
                        "issues": {
                            "totalCount": 1,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [None],
                        }
                    }
                }
            })
        if fall == "null_knoten_kommentare":
            return json.dumps({
                "data": {
                    "repository": {
                        "issues": {
                            "totalCount": 1,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [{
                                "number": 4984,
                                "state": "OPEN",
                                "comments": {
                                    "totalCount": 1,
                                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                                    "nodes": [None],
                                },
                            }],
                        }
                    }
                }
            })
        if fall == "exit_1_json_liste":
            if nr == 1:
                return leere_offene
            raise subprocess.CalledProcessError(1, args, output="[]", stderr="")
        if fall == "alias_fehlt_ohne_not_found":
            if nr == 1:
                return leere_offene
            return json.dumps({"data": {"repository": {}}})
        if fall == "alias_null_ohne_not_found":
            if nr == 1:
                return leere_offene
            return json.dumps({"data": {"repository": {"t4984": None}}})
        if fall in ("kommentar_body_null", "kommentar_url_null"):
            kommentar = {
                "url": None if fall == "kommentar_url_null" else _url(4984, 10),
                "body": None if fall == "kommentar_body_null" else "Notiz",
                "createdAt": "2027-01-02T09:00:00Z",
            }
            return json.dumps({
                "data": {
                    "repository": {
                        "issues": {
                            "totalCount": 1,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [{
                                "number": 4984,
                                "state": "OPEN",
                                "comments": {
                                    "totalCount": 1,
                                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                                    "nodes": [kommentar],
                                },
                            }],
                        }
                    }
                }
            })
        if fall in ("offen_state_geschlossen", "offen_state_unbekannt"):
            return json.dumps({
                "data": {
                    "repository": {
                        "issues": {
                            "totalCount": 1,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [{
                                "number": 4984,
                                "state": "CLOSED" if fall == "offen_state_geschlossen" else "UNKNOWN",
                                "comments": {
                                    "totalCount": 0,
                                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                                    "nodes": [],
                                },
                            }],
                        }
                    }
                }
            })
        if fall == "nachlesen_state_unbekannt":
            if nr == 1:
                return leere_offene
            if nr == 2:
                return json.dumps({"data": {"repository": {"t4984": {"number": 4984, "state": "UNKNOWN"}}}})
            return json.dumps({
                "data": {
                    "repository": {
                        "issue": {
                            "number": 4984,
                            "state": "UNKNOWN",
                            "comments": {
                                "totalCount": 0,
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                                "nodes": [],
                            },
                        }
                    }
                }
            })
        raise AssertionError(fall)

    fake, _ = _fake_gh([], fehler=fehler_fn)
    monkeypatch.setattr(cq, "aufruf", fake)

    daten = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    ce.schema_pruefen("review_bot", daten)
    assert daten["github"]["lesbar"] is False
    assert daten["github"]["grund"] == "Antwort unvollständig"
    assert daten["schalter"]["lesbar"] is True
    assert daten["zuletzt"]["lesbar"] is True
    assert daten["entscheide"]["lesbar"] is True
    assert len(daten["entscheide"]["eintraege"]) == 1
    assert daten["entscheide"]["eintraege"][0]["antrag_id"] == "4984-bleibt"


def test_rb_t18_stand_und_hinweis_sichtbar(_rb_glance, tmp_path, monkeypatch):
    """T18: Langer Gegenstand (200 Zeichen, 400 px) und nicht gefundenes Ticket lassen Stand, Zeit und Hinweis sichtbar."""
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    url, setzen = _rb_glance
    langer_gegenstand = "Langer Gegenstand " + ("A" * 182)
    assert len(langer_gegenstand) == 200

    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}])
    _lebenszeichen_schreiben(tmp_path, "2027-01-02T11:00:00Z")
    _spur_schreiben(tmp_path, "4984-lang", "liegen-gelassen", "sperrliste", "2027-01-02T10:00:00Z", _url(4984, 1))
    _spur_schreiben(tmp_path, "6004-weg", "liegen-gelassen", "x2", "2027-01-02T09:00:00Z", _url(6004, 2))

    fake, _ = _fake_gh([{
        "number": 4984,
        "state": "OPEN",
        "comments": [{
            "url": _url(4984, 10),
            "body": _antrag_body("4984-lang", "admin", langer_gegenstand),
            "createdAt": "2027-01-02T09:50:00Z",
        }],
    }])
    monkeypatch.setattr(cq, "aufruf", fake)

    daten = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    setzen(daten)

    with _rb_browser(viewport={"width": 400, "height": 900}) as page:
        # 1. Kachel bei 400 px Breite: nur Gegenstand darf gekürzt sein (voller Text im title), Stand/Zeit/Hinweis sichtbar
        page.goto(url + "/uebersicht#g2")
        page.locator("#g2[open] #p-rb_bot .rb-liste .rb-zeile").first.wait_for(state="visible")
        zeilen = page.evaluate("""() => Array.from(document.querySelectorAll('#p-rb_bot .rb-liste .rb-zeile')).map(li => {
            const lr = li.getBoundingClientRect();
            const titel = li.querySelector('a.rb-titel') || li.querySelector('a');
            const wort = li.querySelector('.rb-wort');
            const meta = li.querySelector('.rb-meta') || li.querySelector('.ds');
            const tr = titel.getBoundingClientRect();
            const wr = wort.getBoundingClientRect();
            const mr = meta.getBoundingClientRect();
            return {
                li_right: lr.right,
                li_scroll_ok: li.scrollWidth <= li.clientWidth + 1,
                titel_attr: titel.getAttribute('title') || '',
                titel_text: titel.textContent.trim(),
                titel_overflow: titel.scrollWidth > titel.clientWidth + 1,
                titel_right_ok: tr.right <= lr.right + 1,
                wort_text: wort.innerText.trim(),
                wort_visible: wr.width > 0 && wr.height > 0 && wr.right <= lr.right + 1,
                meta_text: meta.innerText.trim(),
                meta_visible: mr.width > 0 && mr.height > 0 && mr.right <= lr.right + 1 && meta.scrollWidth <= meta.clientWidth + 1,
            };
        })""")
        assert len(zeilen) == 2
        lang_z = next(z for z in zeilen if z["titel_text"] == langer_gegenstand)
        weg_z = next(z for z in zeilen if z["titel_text"] == "6004-weg")
        assert lang_z["titel_attr"] == langer_gegenstand
        assert lang_z["titel_overflow"] is True
        assert lang_z["li_scroll_ok"] is True
        assert lang_z["wort_visible"] is True
        assert lang_z["meta_visible"] is True
        assert "liegt bei Dir · Sperrliste" in lang_z["wort_text"]
        assert "#4984" in lang_z["meta_text"]
        assert weg_z["li_scroll_ok"] is True
        assert weg_z["wort_visible"] is True
        assert weg_z["meta_visible"] is True
        assert "Ticket-Zustand nicht geprüft: Ticket nicht gefunden" in weg_z["meta_text"]

        # 2. Detailseite: nicht gefundenes Ticket zeigt den Hinweis sichtbar am Eintrag
        page.goto(url + "/rb_bot-detail")
        page.locator(".detail-liste.dl-e7-rb .dl-eintrag > summary").first.wait_for(state="visible")
        detail_zeilen = page.evaluate("""() => Array.from(document.querySelectorAll('.detail-liste.dl-e7-rb .dl-eintrag > summary')).map(s => {
            const titel = s.querySelector('.dl-titel').innerText.trim();
            const status = s.querySelector('.dl-status');
            const sr = status.getBoundingClientRect();
            return {titel, status: status.innerText.trim(), visible: sr.width > 0 && sr.height > 0};
        })""")
        weg_d = next(z for z in detail_zeilen if z["titel"] == "6004-weg")
        assert weg_d["visible"] is True
        assert "Ticket-Zustand nicht geprüft: Ticket nicht gefunden" in weg_d["status"]


def test_rb_t19_pruefer_soll_gleich_kachel(_rb_glance, tmp_path, monkeypatch):
    """T19: `pruefen_e15.Probe.startseite_top5` stimmt für `rb_bot` mit der gerenderten Kachel überein."""
    import importlib.util
    import cockpit_quellen as cq
    import cockpit_review_bot as rb

    spec = importlib.util.spec_from_file_location(
        "cockpit_pruefen_e15_t19",
        Path(__file__).resolve().parents[1] / "tools/cockpit/pruefen_e15.py",
    )
    pruefer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pruefer)
    probe = pruefer.Probe.__new__(pruefer.Probe)

    url, setzen = _rb_glance
    _schalter_schreiben(tmp_path, [{"zeit": "2027-01-01T08:00:00Z", "stand": "an"}])
    _lebenszeichen_schreiben(tmp_path, "2027-01-02T11:00:00Z")

    # 7 Einträge (>5): 1 nicht gefundenes Ticket (jüngstes unter liegt_bei_dir -> sicher in Top 5) + 6 auf #4984
    _spur_schreiben(tmp_path, "6004-weg", "liegen-gelassen", "x2", "2027-01-02T11:00:00Z", _url(6004, 2))
    kommentare = []
    for idx in range(1, 7):
        aid = f"4984-fall-{idx}"
        cid = 100 + idx
        _spur_schreiben(
            tmp_path,
            aid,
            "freigegeben",
            None,
            _iso(datetime(2027, 1, 2, 10, idx, tzinfo=timezone.utc)),
            _url(4984, cid),
        )
        gegenstand = (
            "Stand 2027-01-02 mit **Fett** und `code` [Link](https://example.invalid)"
            if idx == 6
            else f"Gegenstand {idx}"
        )
        kommentare.append({
            "url": _url(4984, cid - 50),
            "body": _antrag_body(aid, "admin", gegenstand),
            "createdAt": _iso(datetime(2027, 1, 2, 9, idx, tzinfo=timezone.utc)),
        })

    def huelle_zu(zeit, daten):
        return {
            "schema": 1,
            "quelle": "review_bot",
            "erzeugt_um": zeit,
            "versuch_um": zeit,
            "zustand": "ok",
            "fehler": None,
            "dauer_s": 0.1,
            "daten": daten,
        }

    # 1. >5 Einträge + nicht gefundenes Ticket (GitHub lesbar)
    fake_ok, _ = _fake_gh([{"number": 4984, "state": "OPEN", "comments": kommentare}])
    monkeypatch.setattr(cq, "aufruf", fake_ok)
    daten_ok = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    assert daten_ok["github"]["lesbar"] is True
    assert len(daten_ok["entscheide"]["eintraege"]) == 7
    assert daten_ok["entscheide"]["eintraege"][0]["antrag_id"] == "6004-weg"
    zeit_ok = setzen(daten_ok)

    # 2. GitHub-Ausfall (>5 Einträge, ticket_offen überall None)
    def gh_kaputt(args, timeout, nr):
        raise subprocess.CalledProcessError(1, args, stderr="network error")

    fake_aus, _ = _fake_gh([], fehler=gh_kaputt)
    monkeypatch.setattr(cq, "aufruf", fake_aus)
    daten_aus = rb.lesen(wurzel=tmp_path, jetzt=JETZT)
    assert daten_aus["github"]["lesbar"] is False
    assert len(daten_aus["entscheide"]["eintraege"]) == 7

    with _rb_browser(viewport={"width": 1280, "height": 900}) as page:
        # Fall 1: >5 Einträge + nicht gefundenes Ticket
        page.goto(url + "/uebersicht#g2")
        page.locator(f'#g2[open] #p-rb_bot[data-erzeugt="{zeit_ok}"] .rb-liste').wait_for(state="visible")
        befund_ok = probe.startseite_top5(page, {"review_bot": huelle_zu(zeit_ok, daten_ok)})["rb_bot"]
        assert befund_ok["ok"] is True, befund_ok
        assert befund_ok["weitere_soll"] == 2
        assert befund_ok["ist"]["weitere"] == 2
        erste_zeile = befund_ok["ist"]["rows"][0][0]
        assert erste_zeile.count("Ticket-Zustand nicht geprüft: Ticket nicht gefunden") == 1
        assert "Stand 02.01. mit Fett und code Link" in befund_ok["ist"]["rows"][1][0]

        # Fall 2: GitHub-Ausfall
        zeit_aus = setzen(daten_aus)
        page.reload()
        page.locator(f'#g2[open] #p-rb_bot[data-erzeugt="{zeit_aus}"] .rb-liste').wait_for(state="visible")
        befund_aus = probe.startseite_top5(page, {"review_bot": huelle_zu(zeit_aus, daten_aus)})["rb_bot"]
        assert befund_aus["ok"] is True, befund_aus
        assert befund_aus["weitere_soll"] == 2
        assert befund_aus["ist"]["weitere"] == 2
        assert all("Ticket-Zustand nicht geprüft" in r[0] for r in befund_aus["ist"]["rows"])


