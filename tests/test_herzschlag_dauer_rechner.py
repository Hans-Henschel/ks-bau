"""W9.10: lokale Wurzeln/Ablagen, nur Prozess-Attrappen.

Regression: ignorierte Wurzel verliert Mini-Sitzungen; gemeinsame Ablage
unterdrueckt fremde Kommentare/Freigaben. Bestand B1/B4: Ereignis-Weg;
dauer_gh_bin_naht: keine zweite Wurzel; wiederanlauf: nur eine Sperre.
Plan-Ausnahme: Bestandsabsicherung, Verify RED durch Mutation statt Altstand.
"""
import datetime
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

import herzschlag as hz
import herzschlag_dauer as hd

# Auftragsdaten: feste Uhr kurz nach Kommentar, keine Laufzeitgrenze.
START = "2026-12-13T10:00:00Z"
ZEIT = "2026-12-13T10:01:00Z"
JETZT = datetime.datetime(2026, 12, 13, 10, 1, 1, tzinfo=datetime.timezone.utc)


def _kommentar(kennung, ticket):
    url = "https://github.com/Hans-Henschel/kalter-stern/issues/" + ticket
    return dict(id=kennung, created_at=ZEIT, updated_at=ZEIT,
                body="Hinweis %s" % kennung, user={"login": "hans"},
                issue_url="https://api.github.com/repos/Hans-Henschel/kalter-stern/issues/" + ticket,
                html_url=url + "#issuecomment-%s" % kennung)


class Rechner:
    def __init__(self, tmp_path, name, sitzungen):
        self.wurzel = tmp_path / name / "worktrees"
        self.wurzel.mkdir(parents=True)
        self.ablage = tmp_path / "ablage_zustand" / name
        self.ablage.mkdir(parents=True)
        self.sitzungen = sitzungen
        for nr in sitzungen:
            (self.wurzel / nr).mkdir()
        self.gesendet = []
        self.agenten_pfade = []
        self.gh_abrufe = []

    def zeilen(self):
        return [json.loads(z) for z in (self.ablage / "herzschlag.jsonl").read_text(
            encoding="utf-8").splitlines()]

    def merkzettel(self):
        return json.loads((self.ablage / "herzschlag_dauer.json").read_text(
            encoding="utf-8"))["eintraege"]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    kommentare = [_kommentar(1001, "3969"), _kommentar(1002, "3119")]

    def verboten(*args, **kwargs):
        pytest.fail("unerwarteter echter Aufruf")

    for modul in (hz, hd):
        monkeypatch.setattr(modul.subprocess, "run", verboten)
        monkeypatch.setattr(modul.subprocess, "Popen", verboten)
    monkeypatch.setattr(hz, "_jetzt", lambda: JETZT)

    def aktivieren(rechner):
        monkeypatch.setenv("KS_WORKTREES_ROOT", str(rechner.wurzel))
        monkeypatch.setenv("KS_ABLAGE_ORDNER", str(rechner.ablage))
        monkeypatch.setenv("KS_ORCA_BIN", json.dumps([str(tmp_path / "orca-nie-starten")]))
        monkeypatch.setenv("KS_GH_BIN", json.dumps([str(tmp_path / "gh-nie-starten")]))
        monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)

        def lauf(befehl, sekunden, was):
            if was == "gh api":
                url = next(x for x in befehl if x.startswith("repos/"))
                q = parse_qs(urlsplit(url).query)
                rechner.gh_abrufe.append(q)
                daten = sorted((k for k in kommentare if k["updated_at"] >= q["since"][0]),
                               key=lambda k: k["updated_at"])
                # Seitenform aus echtem API-Aufruf, kein eigenes Test-Limit.
                groesse, seite = int(q["per_page"][0]), int(q["page"][0])
                daten = daten[(seite - 1) * groesse:seite * groesse]
                stdout = "HTTP/2.0 200 OK\nETag: fest\n\n" + json.dumps(daten)
            elif was == "orca agent list":
                pfad = Path(befehl[befehl.index("--worktree") + 1].removeprefix("path:"))
                rechner.agenten_pfade.append(pfad)
                agenten = [dict(orcaSessionId=sid, state="working",
                               updatedAt=int(JETZT.timestamp() * 1000))
                           for nr, sid in rechner.sitzungen.items()
                           if pfad == rechner.wurzel / nr]
                stdout = json.dumps({"result": {"agents": agenten}})
            elif was == "orca":
                rechner.gesendet.append({k: befehl[befehl.index("--" + k) + 1]
                                        for k in ("to", "subject", "body")})
                stdout = "{}"
            else:
                verboten()
            return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

        monkeypatch.setattr(hz, "_lauf", lauf)

    return SimpleNamespace(aktivieren=aktivieren, kommentare=kommentare, tmp_path=tmp_path)


def _zwei_laeufe(welt):
    a = Rechner(welt.tmp_path, "rechner_a", {"3119": "ses-haupt"})
    b = Rechner(welt.tmp_path, "rechner_b", {"3969": "ses-mini"})
    for rechner in (a, b):
        welt.aktivieren(rechner)
        abfrager = hd.Abfrager(since=START)
        abfrager.abfragen()
        # Echter Stempel-Schreiber ohne Endlosschleife oder Wartezeit.
        assert hd._stempeln(abfrager), "Lebenszeichen muss in Test-Ablage ankommen"
    return a, b


def test_dauer_stellt_in_gesetzter_wurzel_zu(welt):
    b = Rechner(welt.tmp_path, "rechner_b", {"3969": "ses-mini"})
    welt.aktivieren(b)
    assert hd.zustellen(welt.kommentare[0]) is True, "Dauer-Zusteller bestaetigt Versand"
    assert b.agenten_pfade == [b.wurzel / "3969"], "Gesetzte Mini-Wurzel benutzen"
    assert [n["to"] for n in b.gesendet] == ["orca_session_id:ses-mini"], "Genau Mini wecken"
    zeilen = b.zeilen()
    assert len(zeilen) == 1, "Genau eine Ergebniszeile"
    assert {k: zeilen[0][k] for k in ("ergebnis", "ticket", "kommentar_id", "sitzung")} == {
        "ergebnis": "gesendet", "ticket": "3969", "kommentar_id": "1001", "sitzung": "ses-mini"
    }, "Protokoll muss Versand an richtige Sitzung belegen"


def test_dauer_wurzel_ohne_ticket_ordner_schreibt_nur_keine_sitzung(welt, capsys):
    a = Rechner(welt.tmp_path, "rechner_a", {})
    welt.aktivieren(a)
    assert hd.zustellen(welt.kommentare[0]) is True, "Fehlender Ordner ist erledigt"
    assert a.agenten_pfade == [] and a.gesendet == [], "Ohne Ordner keinerlei Orca-Aufruf"
    zeilen = a.zeilen()
    assert len(zeilen) == 1, "Nur eine stille Ergebniszeile"
    assert {k: zeilen[0][k] for k in ("ergebnis", "grund", "sitzung")} == {
        "ergebnis": "keine_sitzung", "grund": "ordner_fehlt", "sitzung": None
    }, "Kein Fehler/Versand bei fehlendem Ordner"
    assert capsys.readouterr().err == "", "Rechner ohne Ordner muss still bleiben"
    hd.Abfrager(since=START).takt()
    assert len(a.gh_abrufe) == 1, "takt muss echten Abrufweg durchlaufen"
    assert a.merkzettel()["bekannte_ids"] == [1001, 1002], "keine_sitzung haelt Cursor nicht auf"
    assert a.agenten_pfade == [] and a.gesendet == [], "Auch takt fragt Orca nicht"
    assert len(a.zeilen()) == 2, "Bereits protokollierte ID nicht erneut verarbeiten"
    assert capsys.readouterr().err == "", "Auch der Abruf bleibt still"


def test_zwei_rechner_ticket_wird_nur_dort_zugestellt_wo_der_ordner_liegt(welt):
    a, b = _zwei_laeufe(welt)
    for rechner, ziel, kennung, ticket, fehlend in (
            (a, "ses-haupt", "1002", "3119", "1001"),
            (b, "ses-mini", "1001", "3969", "1002")):
        assert len(rechner.gh_abrufe) == 1, "Beide Rechner fragen GitHub ab"
        assert len(rechner.gesendet) == 1, "Genau ein lokaler Kommentar pro Rechner"
        nachricht = rechner.gesendet[0]
        assert nachricht["to"] == "orca_session_id:" + ziel, "Nicht Gegenseite wecken"
        assert "Hinweis " + kennung in nachricht["subject"], "Betreff nicht vertauschen"
        assert "#issuecomment-" + kennung in nachricht["body"], "Richtiger Kommentarlink"
        assert rechner.agenten_pfade == [rechner.wurzel / ticket], "Nur eigene Ordner fragen"
        assert [(z["kommentar_id"], z["ergebnis"], z["grund"]) for z in rechner.zeilen()
                if z["kommentar_id"] == fehlend] == [
                    (fehlend, "keine_sitzung", "ordner_fehlt")], "Gegenseite bleibt still"
    assert sorted(n["to"] for r in (a, b) for n in r.gesendet) == [
        "orca_session_id:ses-haupt", "orca_session_id:ses-mini"], "Keine Doppelzustellung/Verlust"


def test_zwei_rechner_zustand_und_sperre_je_rechner_getrennt(welt):
    a, b = _zwei_laeufe(welt)
    for rechner, ergebnisse in ((a, ["keine_sitzung", "gesendet"]),
                                (b, ["gesendet", "keine_sitzung"])):
        assert [z["ergebnis"] for z in rechner.zeilen()] == ergebnisse, "Keine fremden Logzeilen"
        assert rechner.merkzettel()["bekannte_ids"] == [1001, 1002], "Lokale Ergebnisse erledigt"
        welt.aktivieren(rechner)
        assert hd.ist_gesperrt() is True, "Ohne Sperrdatei bleibt jeder Rechner gesperrt"
    for datei in ("herzschlag_dauer.json", "herzschlag.jsonl", "lebenszeichen.json"):
        assert set(welt.tmp_path.rglob(datei)) == {
            a.ablage / datei, b.ablage / datei}, "Dateien nur in getrennten lokalen Ablagen"
    welt.aktivieren(a)
    assert hd.sperre_setzen(False), "Freigabe A schreiben"
    assert hd.ist_gesperrt() is False, "Freigabe wirkt auf A"
    welt.aktivieren(b)
    assert hd.ist_gesperrt() is True, "Freigabe A darf B nicht entsperren"
    welt.aktivieren(a)
    assert hd.sperre_setzen(True), "Rueckfall A schreiben"
    assert hd.ist_gesperrt() is True, "Rueckfall sperrt A wieder"
    welt.aktivieren(b)
    assert hd.ist_gesperrt() is True, "B bleibt beim Rueckfall auf A gesperrt"
