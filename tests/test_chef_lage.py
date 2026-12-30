"""Chef: Kandidaten, Meldestand und Tor, nicht Orcas Verhalten."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
import worker_ablage as a
from start_hilfe import flags_verborgen, verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echtes Git in gitlage sowie Kind-/Enkelprozesse pruefen Torende, Baum-Abbruch und OS-Lock-Freigabe; Attrappen belegen diese Zusicherungen nicht.",
    zustaendig="#4085",
)

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)


@pytest.fixture
def c(tmp_path, monkeypatch):
    import chef_lage
    monkeypatch.setattr(a.ablage_zustand, "pfad", lambda name: str(tmp_path / name))
    monkeypatch.setattr(chef_lage, "jetzt", lambda: NOW)
    monkeypatch.setattr(chef_lage, "_start_original", chef_lage.nachzug_starten, raising=False)
    monkeypatch.setattr(chef_lage, "nachzug_starten", lambda: False)
    monkeypatch.setattr(chef_lage, "sammeln", lambda: ([], set()))
    return chef_lage


def halt(nr, *, offen=True, stellung="semi", alter=5):
    # cockpit_quellen.halte_parse: Alter unbekannt erlaubt, Offen-Zustand dreiwertig.
    return {"nr": nr, "ticket_offen": offen, "stellung": stellung, "alter_tage": alter,
            "text": "Handgriff", "frage": "Entscheiden?", "url": f"https://example.invalid/{nr}"}


def halte_daten(handgriffe=(), protokolle=()):
    return {"nicht_lesbar": [], "handgriffe": list(handgriffe), "protokolle": list(protokolle)}


# Fehler: geschlossene Tickets bleiben bisher Hans-Aufgaben.
def test_geschlossenes_ticket_ist_kein_kandidat(c):
    d = halte_daten([halt(1, offen=False), halt(2)], [halt(1, offen=False)])
    assert [p["nr"] for p in c.aus_quelle("halte", d, NOW)] == [2]
    # Unbekannter Ticketzustand ist kein Beleg fuer Erledigung.
    assert len(c.aus_quelle("halte", halte_daten([halt(3, offen=None)]), NOW)) == 1


# Fehler: vom Set entschiedene aus-Protokolle wecken Hans erneut.
def test_aus_protokoll_ist_kein_kandidat_semi_schon(c):
    d = halte_daten(protokolle=[halt(1, stellung="aus"), halt(2)])
    assert [p["nr"] for p in c.aus_quelle("halte", d, NOW)] == [2]


# Fehler: alle Routinen-Faelle statt nur der Waechter-Faelle werden aufgenommen.
def test_nicht_waechter_fall_ist_kein_kandidat(c):
    import worker_tafel
    d = tafel()
    d["faelle"] = [{"routine": r, "text": {"kennung": r}, "seit": NOW.isoformat()}
                   for r in ("schlange", "pakete")]
    p = c.aus_quelle("tafel", d, NOW)
    assert "schlange" in worker_tafel.KURZ_FALL_ROUTINEN
    assert "pakete" not in worker_tafel.KURZ_FALL_ROUTINEN
    assert len(p) == 1 and p[0]["schluessel"].startswith("fall:schlange:")


# Fehler: breite Aufnahme liefert 1702 statt 256; Quellenverhaeltnis Analyse 2026-12-13.
def test_kandidatenzahl_gegen_attrappe_unter_schwelle(c, monkeypatch):
    halte = halte_daten(
        [halt(i, offen=i < 50) for i in range(121)],
        [halt(i, offen=i >= 424, stellung="aus") for i in range(687)])
    t = tafel()
    t["faelle"] = [{"routine": "schlange" if i < 10 else "pakete",
                    "text": {"kennung": str(i), **({"beendet": NOW.isoformat()} if i < 6 else {})},
                    "seit": NOW.isoformat()} for i in range(698)]
    t["handlung"] = [{"art": "fehler", "text": f"probe{i} · FEHLER · Grund"} for i in range(10)]
    daten = {"halte": halte, "tafel": t,
             "wiedervorlagen": {"eintraege": [{"quelle": "bauplan", "id": str(i), "ausloeser": "Review"}
                                              for i in range(135)]},
             "wartende": {"eintraege": [{"nr": i, "frage": "Frage", "stand_notiz": "A",
                                        "zuletzt_aktiv": NOW.isoformat()} for i in range(43)]},
             "lastwaechter": kommentare(2)}
    # Zwei verschiedene wiederholte Funde wie in der Messung, nicht bloss zwei Belege.
    daten["lastwaechter"]["comments"] += [
        dict(e, body=e["body"].replace("python, Art", "node, Art"))
        for e in daten["lastwaechter"]["comments"]]
    assert 121 + 687 + 698 + 135 + 43 + 10 + 6 + 2 == 1702
    monkeypatch.setattr(c, "rueckstand_lesen", lambda **kw: [
        c.kandidat(f"ende:{i}", "behoben", "fertig", "rueckstand") for i in range(6)])
    monkeypatch.setattr(c, "quellen_laufen", lambda **kw: daten)
    monkeypatch.setattr(c, "sammeln", c._sammeln)
    d = c.lage(alle=True)
    assert not d["quellenfehler"]
    assert len(d["kandidaten"]) == 256


# Fehler: Erinnerungen verbrauchen die drei Plaetze vor noch nie gezeigten Punkten.
def test_ablauf_mit_uhr_neu_vor_erinnerung(c, monkeypatch):
    punkte = [c.kandidat(f"test:{i:03}", "blockiert Hans", "A", "wartende",
                        seit=(NOW - timedelta(days=5)).isoformat() if i < 121 else None)
              for i in range(256)]
    quelle(c, monkeypatch, punkte)
    gesehen = set()
    erstbestand_fertig = None
    for lauf in range(240):  # E5a: 240 Stunden mit fester Uhr, kein Warten.
        monkeypatch.setattr(c, "jetzt", lambda: NOW + timedelta(hours=lauf))
        alle = c.lage(alle=True)["kandidaten"]
        erstmalige = [i for i, p in enumerate(alle) if p["schluessel"] not in gesehen]
        erinnerungen = [i for i, p in enumerate(alle) if p["schluessel"] in gesehen]
        if erstmalige and erinnerungen:
            assert max(erstmalige) < min(erinnerungen), f"Lauf {lauf + 1}: Erinnerung verdraengt Neues"
        gezeigt = c.lage()["kandidaten"]
        for p in gezeigt:
            gesehen.add(p["schluessel"])
            vermerken(c, p)  # Echter CLI-Weg und echtes SQLite in tmp_path.
        if len(gesehen) == 256 and erstbestand_fertig is None:
            erstbestand_fertig = lauf + 1
        if lauf == 85:
            assert len(gesehen) == 256
    assert erstbestand_fertig is not None and erstbestand_fertig <= 86
    assert any(z["stufe"] > 0 for z in a.chef_gemeldet_lesen().values())


def e5c_punkte(c, wiederholer=False):
    """E5c-Messverhaeltnis: 19 Stoerungen (6 datiert), 225 Rest (90 datiert)."""
    zeiten = ("2026-12-11T04:06:41Z", "2026-12-11T10:06:44Z",
              "2026-12-12T18:03:36Z", "2026-12-13T03:02:55Z",
              "2026-12-13T07:02:56Z", "2026-12-13T08:32:58Z")
    # #5003: "behoben" steht jetzt bewusst hinter aller offenen Arbeit (eigener Rang, eigene Tests
    # unten); diese Messattrappe prueft die Rangfolge offener Stoerungen und nimmt daher
    # Ersatzklassen gleicher Anzahl (Wiederholer: bedingungslos bleibt als Feld bestehen).
    stoerungen = [c.kandidat(f"fall:{i}", "Hauptordner-Rückstand" if i == 4 else "wiederkehrender Fehler",
                            "A", "wartende", seit=seit, bedingungslos=wiederholer and i == 4)
                  for i, seit in enumerate(zeiten)]
    for klasse, anzahl in (("Ausfall", 7), ("Hauptordner-Rückstand", 2), ("wiederkehrender Fehler", 4)):
        stoerungen.extend(c.kandidat(f"{klasse}:{i}", klasse, "A", "wartende")
                          for i in range(anzahl))
    rest = [c.kandidat(f"rest:{i:03}", "blockiert Hans" if i < 40 else "fällige Entscheidung",
                       "A", "wartende", seit="2026-12-08T00:00:00Z" if i < 90 else None)
            for i in range(225)]
    assert len(stoerungen) == 19 and sum(p["seit"] is not None for p in stoerungen) == 6
    assert len(rest) == 225 and sum(p["seit"] is not None for p in rest) == 90
    return stoerungen + rest


def e5c_laeufe(c, monkeypatch, wiederholer, laeufe):
    punkte = e5c_punkte(c, wiederholer)
    quelle(c, monkeypatch, punkte)
    gesehen, protokoll = set(), []
    for lauf in range(1, laeufe + 1):
        monkeypatch.setattr(c, "jetzt", lambda: datetime(2026, 12, 13, 12, tzinfo=timezone.utc)
                            + timedelta(hours=lauf - 1))
        alle = c.lage(alle=True)["kandidaten"]
        if wiederholer:
            # Bedingungslos heisst nach filtern vorhanden, nicht schon in Lauf 1 gezeigt:
            # die drei aelteren Stoerungen belegen dort die sichtbaren Plaetze.
            assert any(p["schluessel"] == punkte[4]["schluessel"] and not p["erinnerung"] for p in alle)
        neu = [i for i, p in enumerate(alle) if p["schluessel"] not in gesehen]
        erinnerungen = [i for i, p in enumerate(alle) if p["erinnerung"]]
        assert not neu or not erinnerungen or max(neu) < min(erinnerungen), f"Lauf {lauf}"
        gezeigt = c.lage()["kandidaten"]
        for p in gezeigt:
            vermerken(c, p)  # Echter main/vermerken-Weg, SQLite nur in tmp_path.
            gesehen.add(p["schluessel"])
        protokoll.append((gesehen.copy(), gezeigt))
    return punkte, protokoll


# Naechster Bestandstest: test_ablauf_mit_uhr_neu_vor_erinnerung (nur Rest).
# Fehler: frische Stoerungen warten hinter 90 datierten Rest-Punkten.
def test_alle_stoerungen_nach_sieben_laeufen_ohne_wiederholer(c, monkeypatch):
    punkte, protokoll = e5c_laeufe(c, monkeypatch, False, 7)
    assert {p["schluessel"] for p in punkte[:19]} <= protokoll[-1][0]


# Naechster Bestandstest: test_ablauf_mit_uhr_neu_vor_erinnerung (kein Wiederholer).
# Fehler: ein bedingungsloser Stoerungspunkt verdraengt weitere Stoerungen zu lange.
def test_alle_stoerungen_nach_neun_laeufen_mit_wiederholer(c, monkeypatch):
    punkte, protokoll = e5c_laeufe(c, monkeypatch, True, 9)
    assert punkte[4]["seit"] == "2026-12-13T07:02:56Z" and punkte[4]["bedingungslos"]
    assert all(any(p["schluessel"] == punkte[4]["schluessel"] for p in gezeigt)
               for _, gezeigt in protokoll[1:])  # Ab Lauf 2 bereits gezeigt, trotzdem wieder da.
    assert {p["schluessel"] for p in punkte[:19]} <= protokoll[-1][0]


# Naechster Bestandstest: test_ablauf_mit_uhr_neu_vor_erinnerung (nur Rest).
# Fehler: Gruppen-Vorrang laesst Stoerungs-Erinnerungen vor ungesehenen Rest.
@pytest.mark.parametrize("wiederholer,grenze,erste_erinnerung", [(False, 82, 82), (True, 121, 122)])
def test_erste_durchsicht_und_erinnerungswelle_mit_und_ohne_wiederholer(
        c, monkeypatch, wiederholer, grenze, erste_erinnerung):
    # 450 stündliche Laeufe: E5c-Testliste; feste Uhr statt echter Wartezeit.
    punkte, protokoll = e5c_laeufe(c, monkeypatch, wiederholer, 450)
    fertig = next(i for i, (gesehen, _) in enumerate(protokoll, 1) if len(gesehen) == 244)
    stoerungen = {p["schluessel"] for p in punkte[:19]}
    erinnerungslaeufe = [i for i, (_, gezeigt) in enumerate(protokoll, 1)
                        if any(p["erinnerung"] and p["schluessel"] in stoerungen for p in gezeigt)]
    assert fertig <= grenze
    assert erinnerungslaeufe and erinnerungslaeufe[0] == erste_erinnerung
    assert erinnerungslaeufe[0] >= fertig
    assert len(erinnerungslaeufe) > 1  # Nicht nur erste Durchsicht, auch Wiederkehr.


def e5c_erinnerungen(c, monkeypatch):
    ausfall = c.kandidat("ausfall", "Ausfall", "A", "wartende")
    rest = c.kandidat("alt", "blockiert Hans", "A", "wartende", seit="2026-12-07T00:00:00Z")
    quelle(c, monkeypatch, [ausfall, rest])
    for p in (ausfall, rest):
        vermerken(c, p)
    monkeypatch.setattr(c, "jetzt", lambda: NOW + timedelta(hours=24))
    return ausfall, rest


# Naechster Bestandstest: test_ablauf_mit_uhr_neu_vor_erinnerung (keine Stoerungen).
# Fehler: neu vor Erinnerung muss auch ueber die Stoerungs-Grenze gelten.
def test_neu_vor_erinnerung_bleibt_ueber_alle_raenge(c, monkeypatch):
    ausfall, rest = e5c_erinnerungen(c, monkeypatch)
    neu = c.kandidat("neu", "blockiert Hans", "A", "wartende")
    quelle(c, monkeypatch, [ausfall, rest, neu])
    assert c.lage()["kandidaten"][0]["schluessel"] == "neu"
    neuer_ausfall = c.kandidat("frisch", "Ausfall", "A", "wartende")
    quelle(c, monkeypatch, [ausfall, rest, neu, neuer_ausfall])
    keys = [p["schluessel"] for p in c.lage(alle=True)["kandidaten"]]
    assert keys.index("frisch") < keys.index("ausfall")
    assert max(keys.index("frisch"), keys.index("neu")) < min(keys.index("ausfall"), keys.index("alt"))


# Naechster Bestandstest: test_seit_gemischt_sortiert_ueber_lage_und_precheck (nur Rest).
# Fehler: Ausfall ohne seit steht hinter zehn alten Wartenden.
def test_stoerung_vor_rueckstau(c, monkeypatch):
    ausfall = c.kandidat("ausfall", "Ausfall", "A", "wartende")
    alt = [c.kandidat(f"alt:{i}", "blockiert Hans", "A", "wartende",
                      seit=(NOW - timedelta(days=5)).isoformat()) for i in range(10)]
    quelle(c, monkeypatch, alt + [ausfall])
    assert c.lage()["kandidaten"][0]["schluessel"] == "ausfall"


# Naechster Bestandstest: test_ablauf_mit_uhr_neu_vor_erinnerung (nur Rest).
# Fehler: verworfener Gruppen-Schluessel zieht Stoerungs-Erinnerung vor neuen Rest.
def test_stoerungs_erinnerung_hinter_neuem_rest(c, monkeypatch):
    ausfall, _ = e5c_erinnerungen(c, monkeypatch)
    neu = c.kandidat("neu", "blockiert Hans", "A", "wartende", seit="2026-12-07T00:00:00Z")
    quelle(c, monkeypatch, [ausfall, neu], set())
    assert [p["schluessel"] for p in c.lage()["kandidaten"]] == ["neu", "ausfall"]
    assert c.lage()["kandidaten"][1]["erinnerung"]


# Naechster Bestandstest: test_stufen_24_72_168 (ein einzelner Rest-Punkt).
# Fehler: alte Rest-Erinnerung verdraengt Stoerungs-Erinnerung ohne seit.
def test_stoerungs_erinnerung_vor_rest_erinnerung(c, monkeypatch):
    e5c_erinnerungen(c, monkeypatch)
    kandidaten = c.lage()["kandidaten"]
    assert all(p["erinnerung"] for p in kandidaten)
    assert [p["schluessel"] for p in kandidaten] == ["ausfall", "alt"]


# Naechster Bestandstest: test_kandidatenzahl_gegen_attrappe_unter_schwelle (feste Quellen).
# Fehler: neue/umbenannte Klasse landet unbemerkt im Rest; auch IfExp-Zweige lesen.
def test_stoerungsklassen_vollstaendig(c):
    import ast
    import inspect
    import textwrap

    klassen = set()
    for funktion in (c.aus_quelle, c.rueckstand_lesen, c.lesefehler, c.filtern):
        baum = ast.parse(textwrap.dedent(inspect.getsource(funktion)))
        for aufruf in ast.walk(baum):
            if (isinstance(aufruf, ast.Call) and isinstance(aufruf.func, ast.Name)
                    and aufruf.func.id in {"add", "kandidat"}):
                assert len(aufruf.args) >= 2, ast.dump(aufruf)
                klasse = aufruf.args[1]
                if isinstance(klasse, ast.Name):
                    # add reicht seinen Klassen-Parameter weiter; dessen Literale lesen wir
                    # an allen add-Aufrufen oben, keine dynamisch unbekannte Klasse zulassen.
                    assert funktion is c.aus_quelle and aufruf.func.id == "kandidat" and klasse.id == "klasse"
                    continue
                werte = (klasse.body, klasse.orelse) if isinstance(klasse, ast.IfExp) else (klasse,)
                assert all(isinstance(w, ast.Constant) and isinstance(w.value, str) for w in werte)
                klassen.update(w.value for w in werte)
    rest = {"blockiert Hans", "hängt seit Tagen", "fällige Entscheidung", "Quelle nicht eingerichtet"}
    erwartet = {"Ausfall", "behoben", "wiederkehrender Fehler", "Quelle nicht lesbar",
                "Hauptordner-Rückstand", "Hauptordner weicht ab"}
    assert c.STOERUNG_KLASSEN == frozenset(erwartet)
    assert klassen == c.STOERUNG_KLASSEN | rest


# Fehler: Halt-Alter fehlt; naive int-Umstellung wirft beim Sortieren mit ISO-Text.
def test_seit_gemischt_sortiert_ueber_lage_und_precheck(c, monkeypatch, capsys):
    h = halte_daten([halt(1), halt(2, alter=None)])
    w = {"eintraege": [{"nr": 3, "frage": "Frage", "stand_notiz": "A",
                         "zuletzt_aktiv": (NOW - timedelta(days=2)).isoformat()}]}
    r = {"eintraege": [{"quelle": "bauplan", "id": "review", "ausloeser": "Review"}]}
    def lesen():
        return (c.aus_quelle("halte", h, c.jetzt()) + c.aus_quelle("wartende", w, c.jetzt())
                + c.aus_quelle("wiedervorlagen", r, c.jetzt()), {"halte", "wartende", "wiedervorlagen"})
    monkeypatch.setattr(c, "sammeln", lesen)
    d = c.lage(alle=True)["kandidaten"]
    assert [p["schluessel"] for p in d] == [
        "halt:handgriff:1:https://example.invalid/1", "ticket:3",
        "halt:handgriff:2:https://example.invalid/2", "review:bauplan:review"]
    assert d[0]["seit"] == "2026-12-07T00:00:00Z"
    monkeypatch.setattr(c, "jetzt", lambda: NOW + timedelta(hours=2))
    assert c.lage(alle=True)["kandidaten"][0]["seit"] == d[0]["seit"]
    assert c.precheck() == 0
    assert json.loads(capsys.readouterr().out)["kandidaten"] == d


def test_zeigen_json_vertrag(c, monkeypatch, capsys):
    import json
    p = c.kandidat("test:7", "blockiert Hans", "A", "wartende")
    monkeypatch.setattr(c, "sammeln", lambda: ([p], {"wartende"}))
    assert c.main(["zeigen", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert {"schluessel", "klasse", "stand", "seit", "quelle", "detail_befehl"} <= d["kandidaten"][0].keys()


def test_vermerken_additiv_ohne_schemasprung(tmp_path, monkeypatch):
    monkeypatch.setattr(a.ablage_zustand, "pfad", lambda name: str(tmp_path / name))
    a.chef_vermerken("test:7", "blockiert Hans", "A", "gemeldet", "wartende", zeit=NOW)
    assert a.chef_gemeldet_lesen()["test:7"]["stand"] == "A"
    with a._verbindung() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == a.SCHEMA


@pytest.mark.parametrize("neu,exitcode", [(True,0), (False,1), ("fehler",0)])
def test_precheck_exit_je_lage(c, monkeypatch, neu, exitcode):
    p = c.kandidat("test:7", "blockiert Hans", "A", "wartende")
    if neu == "fehler":
        p = c.lesefehler("wartende", "fehler", "Exit 1")
    monkeypatch.setattr(c, "sammeln", lambda: ([p] if neu else [], set() if neu == "fehler" else {"wartende"}))
    assert c.main(["precheck"]) == exitcode


def punkt(c, stand="A"):
    return c.kandidat("test:7", "blockiert Hans", stand, "wartende", nr=7)


def quelle(c, monkeypatch, punkte, gelesen=None):
    monkeypatch.setattr(c, "sammeln", lambda: (punkte, {"wartende"} if gelesen is None else gelesen))


def vermerken(c, p, urteil="gemeldet"):
    assert c.main(["vermerken", p["schluessel"], "--stand", p["stand"], "--urteil", urteil]) == 0


def test_vermerken_mit_stand_pruefwert(c, monkeypatch, capsys):
    import hashlib
    import json
    lang = json.dumps(["austritt:3561:171135634", "x" * 40000, ""])  # laenger als die Windows-Grenze
    p = c.kandidat("fall:schlange:" + lang[:30], "blockiert Hans", lang, "wartende", nr=7)
    quelle(c, monkeypatch, [p])
    assert c.main(["zeigen", "--json"]) == 0
    k = json.loads(capsys.readouterr().out)["kandidaten"][0]
    assert k["stand_pruefwert"] == hashlib.sha256(lang.encode("utf-8")).hexdigest()[:16]
    assert c.main(["vermerken", p["schluessel"], "--stand-pruefwert", k["stand_pruefwert"], "--urteil", "gemeldet"]) == 0
    assert a.chef_gemeldet_lesen()[p["schluessel"]]["stand"] == lang  # gespeichert wird der volle Stand
    assert not c.lage()["kandidaten"]


def test_vermerken_pruefwert_falsch_lehnt_ab(c, monkeypatch, capsys):
    p = punkt(c)
    quelle(c, monkeypatch, [p])
    assert c.main(["vermerken", p["schluessel"], "--stand-pruefwert", "0" * 16, "--urteil", "gemeldet"]) == 2
    assert "nicht gezeigt" in capsys.readouterr().out
    assert p["schluessel"] not in a.chef_gemeldet_lesen()


def test_zeigen_liefert_stand_pruefwert(c, monkeypatch, capsys):
    import json
    p = punkt(c)
    quelle(c, monkeypatch, [p])
    assert c.main(["zeigen", "--json"]) == 0
    k = json.loads(capsys.readouterr().out)["kandidaten"][0]
    assert len(k["stand_pruefwert"]) == c.STAND_PRUEFWERT_LAENGE


def test_bekannter_lesefehler_bleibt_fail_open_ohne_neue_meldung(c, monkeypatch):
    p = c.lesefehler("wartende", "fehler", "Exit 1")
    quelle(c, monkeypatch, [p], set())
    vermerken(c, p)
    assert not c.lage()["kandidaten"]  # Meldestand verhindert Wiederholung.
    assert c.main(["precheck"]) == 0  # Ein Quellenausfall beweist niemals „nichts Neues“.


def test_gleicher_stand_ist_still(c, monkeypatch):
    p = punkt(c); quelle(c, monkeypatch, [p]); vermerken(c, p)
    assert not c.lage()["kandidaten"]


def test_geaenderter_stand_wieder_kandidat(c, monkeypatch):
    p = punkt(c); quelle(c, monkeypatch, [p]); vermerken(c, p)
    quelle(c, monkeypatch, [punkt(c, "B")])
    assert c.lage()["kandidaten"][0]["stand"] == "B"


def test_stufen_24_72_168(c, monkeypatch):
    p = punkt(c); quelle(c, monkeypatch, [p]); vermerken(c, p)
    for stufe, stunden in enumerate((24, 72, 168, 168), 1):
        uhr = datetime.fromisoformat(a.chef_gemeldet_lesen()[p["schluessel"]]["zuletzt_utc"])
        monkeypatch.setattr(c, "jetzt", lambda: uhr + timedelta(hours=stunden, seconds=-1))
        assert not c.lage()["kandidaten"]
        monkeypatch.setattr(c, "jetzt", lambda: uhr + timedelta(hours=stunden))
        assert c.lage()["kandidaten"]
        vermerken(c, p)
        assert a.chef_gemeldet_lesen()[p["schluessel"]]["stufe"] == stufe


def test_erledigt_einmal_behoben(c, monkeypatch):
    p = punkt(c); quelle(c, monkeypatch, [p]); vermerken(c, p)
    quelle(c, monkeypatch, [])
    b = c.lage()["kandidaten"][0]
    assert b["klasse"] == "behoben"
    vermerken(c, b, "erledigt")
    assert not c.lage()["kandidaten"]


def test_wiederkehr_nach_erledigt_ist_neu(c, monkeypatch):
    p = punkt(c); quelle(c, monkeypatch, [p]); vermerken(c, p, "erledigt")
    assert c.lage()["kandidaten"]


def test_lesefehler_meldet_nicht_behoben(c, monkeypatch):
    p = punkt(c); quelle(c, monkeypatch, [p]); vermerken(c, p)
    vorher = a.chef_gemeldet_lesen()
    quelle(c, monkeypatch, [c.lesefehler("wartende", "fehler", "Exit 1")], set())
    assert all(p["klasse"] != "behoben" for p in c.lage()["kandidaten"])
    assert vorher == a.chef_gemeldet_lesen()


def test_still_bleibt_still_bis_stand_aendert(c, monkeypatch):
    p = punkt(c); quelle(c, monkeypatch, [p]); vermerken(c, p, "still")
    monkeypatch.setattr(c, "jetzt", lambda: NOW + timedelta(days=30))
    assert not c.lage()["kandidaten"]
    quelle(c, monkeypatch, [punkt(c, "B")])
    assert c.lage()["kandidaten"]


def test_erstlauf_nur_gezeigtes_vermerkt_rest_bleibt_neu(c, monkeypatch):
    punkte = [dict(punkt(c), schluessel=f"ticket:{i}", nr=i) for i in range(37)]
    quelle(c, monkeypatch, punkte)
    lage = c.lage()
    assert len(lage["kandidaten"]) == 3 and lage["weitere"] == 34
    for p in lage["kandidaten"]:
        vermerken(c, p)
    assert len(a.chef_gemeldet_lesen()) == 3
    assert len(c.lage(alle=True)["kandidaten"]) == 34


def test_lokale_git_lesungen_teilen_sammelfrist(c, monkeypatch):
    # Audit R1/B4: sechs lokale Einzel-Timeouts dürfen Orcas Tor nicht überziehen.
    import worker_automationen
    clock = [0.0]
    limits = []
    monkeypatch.setattr(c.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(worker_automationen, "wecker_hauptordner", lambda: ".")
    def run(argv, **kwargs):
        timeout = kwargs["timeout"]
        limits.append(timeout)
        clock[0] += min(timeout, c.GH_ZEITLIMIT)
        if timeout < c.GH_ZEITLIMIT:
            raise subprocess.TimeoutExpired(argv, timeout)
        return subprocess.CompletedProcess(argv, 0, stdout="abc", stderr="")
    monkeypatch.setattr(c.subprocess, "run", run)
    monkeypatch.setattr(c, "quellen_laufen", lambda **kw: {})
    p, gelesen = c._sammeln()
    assert clock[0] <= c.LESE_FRIST_S
    assert limits == [60, 60, 30]
    assert p[0]["klasse"] == "Quelle nicht lesbar"
    assert p[0]["stand"] == "rueckstand:zu-langsam"
    assert "rueckstand" not in gelesen
    monkeypatch.setattr(c, "sammeln", lambda: (p, gelesen))
    assert c.main(["precheck"]) == 0


def test_lesefehler_ist_kandidat(c, monkeypatch):
    monkeypatch.setattr(c, "quellen_befehle", lambda: {"wartende": [sys.executable, "-c", "raise SystemExit(1)"]})
    monkeypatch.setattr(c, "rueckstand_lesen", lambda **kw: [])
    p, gelesen = c._sammeln()
    assert p[0]["klasse"] == "Quelle nicht lesbar" and "Exit 1" in p[0]["detail"]
    assert "wartende" not in gelesen


def herz(alter_s):
    return {"dauer": {"status": "online", "alter_s": alter_s, "pid": 4711, "letzter_kommentar_id": None},
            "empfang": None,
            "protokoll": {"vorhanden": False}}


def test_halte_gleiche_frage_unterschiedliche_belege_bleiben_eindeutig(c):
    # Live-Smoke: zwei Protokoll-Zeilen desselben Tickets trugen dieselbe Frage.
    d = {"nicht_lesbar": [], "handgriffe": [], "protokolle": [
        {**halt(7), "frage": "Bauen?", "url": "https://example.invalid/7#comment-1"},
        {**halt(7), "frage": "Bauen?", "url": "https://example.invalid/7#comment-2"}]}
    p = c.aus_quelle("halte", d, NOW)
    assert len({e["schluessel"] for e in p}) == 2
    alt = p[0]["schluessel"]
    d["protokolle"][0]["frage"] = "Anderer Stand?"
    neu = c.aus_quelle("halte", d, NOW)[0]
    assert neu["schluessel"] == alt and neu["stand"] != p[0]["stand"]


def test_mutation_mehrere_ziele_bilden_einen_befund(c):
    d = {"ziele": [{"eintraege": [{"status": s}]} for s in ("unlesbar", "job_ausgefallen")]}
    p = c.aus_quelle("mutation_trend", d, NOW)
    assert len(p) == 1 and p[0]["schluessel"] == "ausfall:mutation_trend"
    assert "unlesbar" in p[0]["stand"] and "job_ausgefallen" in p[0]["stand"]


def test_fluechtige_felder_nicht_im_stand(c):
    d = herz(61)
    d["dauer"]["status"] = "veraltet"
    p = c.aus_quelle("herzschlag", d, NOW)[0]
    d["dauer"]["alter_s"] = 100
    q = c.aus_quelle("herzschlag", d, NOW)[0]
    assert p["stand"] == q["stand"] == "gestoert"
    assert json.loads(p["detail"])["alter_s"] != json.loads(q["detail"])["alter_s"]


@pytest.mark.parametrize("routine,messfeld", [("runner", "letzte_messung_utc"), ("schlange", "gemessen_utc")])
def test_fall_messzeit_aendert_nicht_meldestand(c, monkeypatch, routine, messfeld):
    # Audit R1: echte Tafel-Fallform; nur Messzeit darf keinen neuen Meldezyklus starten.
    d = tafel()
    f = {"kennung": "probe", "nr": 7, "grund": "rot", messfeld: NOW.isoformat()}
    d["faelle"] = [{"routine": routine, "text": f, "seit": NOW.isoformat()}]
    def lesen():
        return c.aus_quelle("tafel", d, NOW), {"tafel"}
    monkeypatch.setattr(c, "sammeln", lesen)
    assert c.main(["precheck"]) == 0
    p = c.lage()["kandidaten"][0]
    vermerken(c, p)
    f[messfeld] = (NOW + timedelta(minutes=30)).isoformat()
    q = lesen()[0][0]
    assert q["stand"] == p["stand"]
    assert json.loads(q["detail"])[messfeld] == f[messfeld]
    assert c.main(["precheck"]) == 1
    assert not c.lage()["kandidaten"]
    monkeypatch.setattr(c, "jetzt", lambda: NOW + timedelta(hours=24))
    assert c.main(["precheck"]) == 0
    erinnerung = c.lage()["kandidaten"][0]
    assert erinnerung["stand"] == p["stand"]
    vermerken(c, erinnerung)
    assert a.chef_gemeldet_lesen()[p["schluessel"]]["stufe"] == 1
    f["grund"] = "anderer Fehler"
    assert c.main(["precheck"]) == 0
    assert c.lage()["kandidaten"][0]["stand"] != p["stand"]


@pytest.mark.parametrize("status", ["online", "veraltet", "fehlt", "unlesbar"])
def test_herzschlag_dauer_ausfall_ist_kandidat(c, status):
    # Neu gegenueber Stau: auch ohne wartende Workflows ist der Dauer-Ausfall sichtbar.
    d = herz(0)
    d["dauer"] = {"status": status, "alter_s": 61 if status == "veraltet" else None,
                  "pid": None, "letzter_kommentar_id": None}
    punkte = c.aus_quelle("herzschlag", d, NOW)
    if status == "online":
        assert punkte == []
    else:
        assert len(punkte) == 1
        p = punkte[0]
        assert p["schluessel"] == "ausfall:herzschlag:dauer"
        assert p["klasse"] == "Ausfall" and p["stand"] == "gestoert"
        assert json.loads(p["detail"]) == d["dauer"]


@pytest.mark.parametrize("status", ["online", "veraltet", "fehlt", "unlesbar"])
def test_w112b_chef_ohne_runner_dauer_bestimmt_rot(c, status):
    daten = herz(0)
    daten.pop("runner", None)
    daten["dauer"]["status"] = status
    punkte = c.aus_quelle("herzschlag", daten, NOW)
    assert {p["schluessel"] for p in punkte} == (
        set() if status == "online" else {"ausfall:herzschlag:dauer"})


def test_herzschlag_ohne_stau_und_ohne_keyerror(c):
    # W11.1 Neu (3): Dauer-Test hatte weder Empfang ohne Altzaehler noch Runner-Ausfall.
    d = {"dauer": {"status": "online"}, "empfang": {
        "nicht_pruefbar": {"anzahl": 0, "grund": None},
        "nicht_zugestellt": {"anzahl": 0}, "nicht_zugestellt_im_postfach": [],
        "nicht_im_postfach": 0}}
    assert c.aus_quelle("herzschlag", d, NOW) == []
    d["dauer"]["status"] = "veraltet"
    punkte = c.aus_quelle("herzschlag", d, NOW)
    assert {p["schluessel"] for p in punkte} == {
        "ausfall:herzschlag:dauer"}
    d["empfang"]["nicht_im_postfach"] = 1
    assert {p["schluessel"] for p in c.aus_quelle("herzschlag", d, NOW)} == {
        "ausfall:herzschlag:dauer", "ausfall:herzschlag:empfang"}


def test_herzschlag_alter_stau_schluessel_wird_behoben(c, monkeypatch):
    # W11.1 Restrisiko (3): nur gespeicherter Altzustand, kein Stau-Leser mehr.
    p = c.kandidat("ausfall:herzschlag:stau", "Ausfall", "gestoert", "herzschlag")
    quelle(c, monkeypatch, [p], {"herzschlag"})
    vermerken(c, p)
    quelle(c, monkeypatch, c.aus_quelle("herzschlag", herz(0), NOW), {"herzschlag"})
    result = c.lage()["kandidaten"]
    assert len(result) == 1
    assert result[0]["schluessel"] == p["schluessel"]
    assert result[0]["klasse"] == "behoben"


def tafel():
    return {"handlung": [], "faelle": [], "fruehere_fehler": {}, "ausgeblieben": [],
            "verspaetet_offen": [], "verspaetet_offen_termine": []}


def test_tafel_fehler_ist_kandidat(c, monkeypatch):
    d = tafel()
    # Bestands-Formatstrings worker_tafel.lage:274/325, keine erfundene Zeilenform.
    for art, zeile in (("fehler", "%s · FEHLER · %s" % ("probe", "Grund")),
                       ("kein_ergebnis", "%s · gestartet, kein Ergebnis · Start %s · seit %d min ohne Ablage-Zeile (Lauf-Frist %d min)" % ("probe", "12:00", 15, 60))):
        d["handlung"] = [{"art": art, "text": zeile}]
        p = c.aus_quelle("tafel", d, NOW)[0]
        assert p["schluessel"] == f"ausfall:tafel:probe:{art}" and p["stand"] == art
        d["handlung"][0]["text"] = zeile.replace("Grund", "Anderer Grund").replace("15 min", "56 min")
        assert c.aus_quelle("tafel", d, NOW)[0]["stand"] == p["stand"]
        quelle(c, monkeypatch, [p], {"tafel"}); vermerken(c, p, "erledigt")
        assert c.lage()["kandidaten"]


def test_ausgeblieben_und_verspaetet_sind_kandidaten(c):
    d = tafel(); d["ausgeblieben"] = ["probe · kein Lauf · fällig 12.12. 10:00"]
    d["verspaetet_offen"] = ["andere · verspätet"]
    d["verspaetet_offen_termine"] = [{"routine": "andere", "faellig": "2026-12-12T10:00:00+00:00"}]
    p = c.aus_quelle("tafel", d, NOW)
    assert {x["schluessel"] for x in p} == {"ausfall:ausgeblieben:probe", "ausfall:verspaetet:andere"}
    assert {x["stand"] for x in p} == {"12.12. 10:00", "2026-12-12T10:00:00+00:00"}


def beendeter_fall(routine):
    d = tafel(); d["faelle"] = [{"routine": routine, "text": {"kennung": "probe", "beendet": "2026-12-12T10:00:00+00:00"}, "seit": "2026-12-11T00:00:00+00:00"}]
    return c_punkt(d)


def c_punkt(d):
    import chef_lage
    return chef_lage.aus_quelle("tafel", d, NOW)[0]


# #5003: erstes Mal wird gemeldet (Zweck aus #4085), Vermerk still/erledigt wirkt danach.
@pytest.mark.parametrize("routine", ["runner", "schlange"])
def test_runner_beendeter_fall_ist_behoben_und_erstmals_kandidat(c, monkeypatch, routine):
    p = beendeter_fall(routine)
    assert p["klasse"] == "behoben"
    quelle(c, monkeypatch, [p], {"tafel"})
    assert c.main(["precheck"]) == 0


# Fehler: ein beendeter Tafel-Fall kehrt trotz Vermerk bei jedem Lauf zurueck (#5003).
@pytest.mark.parametrize("routine", ["runner", "schlange"])
@pytest.mark.parametrize("urteil", ["still", "erledigt"])
def test_behoben_tafel_fall_einmal_dann_still(c, monkeypatch, routine, urteil):
    p = beendeter_fall(routine)
    quelle(c, monkeypatch, [p], {"tafel"})  # vermerken prueft, dass der Punkt gezeigt wurde
    assert [x["schluessel"] for x in c.filtern([p], {"tafel"}, {})] == [p["schluessel"]]  # erstes Mal
    vermerken(c, p, urteil)
    assert c.filtern([p], {"tafel"}, a.chef_gemeldet_lesen()) == []


# Fehler: behobene Faelle stehen vor offener Arbeit und verdraengen sie aus den 3 Plaetzen (#5003).
def test_behoben_hinter_offener_arbeit(c, monkeypatch):
    alt = (NOW - timedelta(days=9)).isoformat()
    behoben = [c.kandidat(f"fall:b{i}", "behoben", "A", "tafel", seit=alt) for i in range(3)]
    offen = [c.kandidat("w:1", "blockiert Hans", "A", "wartende", seit=None),
             c.kandidat("w:2", "fällige Entscheidung", "A", "wartende", seit=None),
             c.kandidat("a:1", "Ausfall", "A", "tafel", seit=None)]
    quelle(c, monkeypatch, behoben + offen, {"tafel", "wartende"})
    zeigt = c.lage()["kandidaten"]
    assert {p["schluessel"] for p in zeigt} == {p["schluessel"] for p in offen}
    alle = c.lage(alle=True)["kandidaten"]
    assert [p["klasse"] for p in alle[-3:]] == ["behoben"] * 3


# Fehler: still-Vermerk eines behobenen Falls wirkt nicht (bedingungslos), auch nach Wochen nicht (#5003).
def test_behoben_still_vermerk_wirkt(c, monkeypatch):
    p = beendeter_fall("runner")
    quelle(c, monkeypatch, [p], {"tafel"})
    vermerken(c, p, "still")
    monkeypatch.setattr(c, "jetzt", lambda: NOW + timedelta(days=30))
    assert not c.lage()["kandidaten"]
    neu = dict(p, stand=p["stand"] + "x")  # anderer Stand = neuer Befund
    quelle(c, monkeypatch, [neu], {"tafel"})
    assert [x["schluessel"] for x in c.lage()["kandidaten"]] == [p["schluessel"]]


# Fehler: Vermerk "gemeldet" -> behobener Fall kam nach 24 h als Erinnerung erneut (#5003, Pruefung Runde 1).
def test_behoben_gemeldet_keine_erinnerung(c, monkeypatch):
    p = beendeter_fall("runner")
    quelle(c, monkeypatch, [p], {"tafel"})
    vermerken(c, p, "gemeldet")
    monkeypatch.setattr(c, "jetzt", lambda: NOW + timedelta(days=30))
    assert c.filtern([p], {"tafel"}, a.chef_gemeldet_lesen()) == []


def test_langfuse_ohne_zugang_ist_einmal_kandidat(c, monkeypatch):
    import cockpit_quellen
    for name in ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    p = c.aus_quelle("langfuse", cockpit_quellen.langfuse(), NOW)
    assert len(p) == 1 and p[0]["stand"] == "nicht-eingerichtet"
    quelle(c, monkeypatch, p, {"langfuse"})
    assert c.main(["precheck"]) == 0
    vermerken(c, p[0])
    assert c.main(["precheck"]) == 1


def kommentare(anzahl):
    return {"comments": [{"createdAt": "2026-12-12T10:00:00Z", "body":
        "Übergabe von lastwaechter (#3458) an ticket-4101 (Rechner Hans02): 1 schwere Prozesse\n"
        + f"python, Art pytest, Skript pytest, {i+1}.00 Kerne, Dauer {100+i}.0 s, Herkunft test"} for i in range(anzahl)]}


def test_lastwaechter_wiederholung_drueckt_einmal(c, monkeypatch):
    p = c.aus_quelle("lastwaechter", kommentare(4), NOW)
    assert len(p) == 1 and p[0]["schluessel"] == "lastwaechter:Hans02:python:pytest:pytest"
    assert p[0]["stand"] == "wiederholt"
    quelle(c, monkeypatch, p, {"lastwaechter"}); assert c.main(["precheck"]) == 0
    vermerken(c, p[0])
    quelle(c, monkeypatch, c.aus_quelle("lastwaechter", kommentare(5), NOW), {"lastwaechter"})
    assert c.main(["precheck"]) == 1


def test_lastwaechter_einmaliger_fund_ist_kein_kandidat(c):
    assert c.aus_quelle("lastwaechter", kommentare(1), NOW) == []


def test_lastwaechter_lesefehler_ist_kandidat_quelle_nicht_lesbar(c, monkeypatch):
    d = kommentare(1); d["comments"][0]["body"] = d["comments"][0]["body"].split("\n")[0] + "\nunlesbar"
    monkeypatch.setattr(c, "quellen_laufen", lambda **kw: {"lastwaechter": d})
    monkeypatch.setattr(c, "rueckstand_lesen", lambda **kw: [])
    p, gelesen = c._sammeln()
    assert p[0]["klasse"] == "Quelle nicht lesbar" and "lastwaechter" not in gelesen


def test_lastwaechter_kommentar_roundtrip(c, monkeypatch):
    import lastwaechter
    monkeypatch.setattr(lastwaechter, "rechner", lambda: "Probe")
    text = lastwaechter.kommentar(4101, [{"programm": "python", "art": "pytest", "skript": "pytest", "kerne": 4, "dauer": 100, "herkunft": "test"}])
    d = {"comments": [{"createdAt": NOW.isoformat(), "body": text} for _ in range(2)]}
    assert c.aus_quelle("lastwaechter", d, NOW)[0]["schluessel"] == "lastwaechter:Probe:python:pytest:pytest"


def test_lastwaechter_schluessel_mit_vorfahren_suffix(c):
    """GL-43 V7/W7: Altform und beide Suffixe zaehlen gemeinsam.

    Naechster: test_lastwaechter_kommentar_roundtrip prueft nur eine Form.
    Faengt Schluessel-/Regex-Bruch, nicht den tatsaechlichen Starter.
    """
    alt = kommentare(1)["comments"][0]
    for suffix in (", Vorfahren bash>claude>orca",
                   ", Vorfahren bash>claude>orca, Gesamtlast 91.2 %, Testdateien 4"):
        neu = dict(alt, body=alt["body"] + suffix)
        for paar in ([alt, alt], [neu, neu], [alt, neu]):
            fund = c.aus_quelle("lastwaechter", {"comments": paar}, NOW)
            assert len(fund) == 1
            assert fund[0]["schluessel"] == "lastwaechter:Hans02:python:pytest:pytest"
            assert fund[0]["stand"] == "wiederholt"


def test_lastwaechter_ziele_gleich_chef_lage(c):
    import lastwaechter
    assert c.LASTWAECHTER_ZIELE == lastwaechter.ZIELE


@pytest.fixture
def gitlage(c, tmp_path, monkeypatch):
    import worker_automationen
    haupt = tmp_path / "haupt"; haupt.mkdir()
    def git(*args):
        return subprocess.run(["git", "-C", str(haupt), *args], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=30, check=True, **verborgen_kwargs()).stdout.strip()
    git("init", "-b", "main")
    git("-c", "user.name=Probe", "-c", "user.email=probe@example.invalid", "commit", "--allow-empty", "-m", "alt")
    alt = git("rev-parse", "HEAD")
    git("-c", "user.name=Probe", "-c", "user.email=probe@example.invalid", "commit", "--allow-empty", "-m", "neu", "--date=2026-12-12T10:25:00Z")
    neu = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/main", neu)
    git("reset", "--hard", alt)
    # Committer-Datum ist die Rückstandszeit; echtes git statt gefakter Berechnung.
    monkeypatch.setattr(c, "jetzt", lambda: datetime.now(timezone.utc) + timedelta(minutes=95))
    monkeypatch.setattr(worker_automationen, "wecker_hauptordner", lambda: str(haupt))
    fetch = haupt / ".git/FETCH_HEAD"; fetch.touch()
    monkeypatch.setattr(c, "quellen_laufen", lambda **kw: {})
    monkeypatch.setattr(c, "sammeln", c._sammeln)
    def ergebnis(art, grund="getrackte Änderungen"):
        a.chef_nachzug_reservieren("probe", zeit=c.jetzt(), vor=c.jetzt())
        a.chef_nachzug_ende("probe", art, grund, zeit=c.jetzt())
    from types import SimpleNamespace
    return SimpleNamespace(haupt=haupt, git=git, ergebnis=ergebnis)


def test_rueckstand_ist_kandidat_statt_abbruch(c, gitlage, monkeypatch):
    git = gitlage.git
    gitlage.ergebnis("abgelehnt")
    assert any(p["klasse"] == "Hauptordner-Rückstand" for p in c.rueckstand_lesen())
    monkeypatch.setattr(c, "jetzt", lambda: datetime.now(timezone.utc) + timedelta(minutes=30))
    assert not c.rueckstand_lesen()  # Unterhalb 60 min auch mit Ablehnung still.
    git("-c", "user.name=Probe", "-c", "user.email=probe@example.invalid", "commit", "--allow-empty", "-m", "abweichend")
    assert any(p["klasse"] == "Hauptordner weicht ab" for p in c.rueckstand_lesen())


@pytest.mark.parametrize("art", ["ok", None, "sperre"])
def test_tor_spult_vor_statt_zu_melden(c, gitlage, monkeypatch, art):
    if art:
        gitlage.ergebnis(art)
    starts = []; monkeypatch.setattr(c, "nachzug_starten", lambda: starts.append(True))
    assert c.main(["precheck"]) == 1
    assert starts == [True]


@pytest.mark.parametrize("grund", ["getrackte Änderungen", "nicht auf main", "fetch origin main gescheitert", "nicht vorspulbar", "Ausnahme"])
def test_tor_meldet_nur_bei_abgelehntem_vorspulen(c, gitlage, grund):
    gitlage.ergebnis("abgelehnt", grund)
    punkte = c.rueckstand_lesen()
    p = next(p for p in punkte if p["schluessel"] == "hauptordner")
    assert p["detail"] == grund and grund not in p["stand"]
    assert c.main(["precheck"]) == 0


def test_fetch_scheitert_weckt_mit_quelle_nicht_lesbar(c, gitlage, monkeypatch):
    import os
    haupt = gitlage.haupt
    git = gitlage.git
    git("update-ref", "refs/remotes/origin/main", git("rev-parse", "HEAD"))
    gitlage.ergebnis("abgelehnt", "fetch origin main gescheitert")
    alt = (c.jetzt() - timedelta(hours=4)).timestamp()
    os.utime(haupt / ".git/FETCH_HEAD", (alt, alt))
    assert any(p["stand"] == "Abgleich mit GitHub:abgleich-alt" for p in c.rueckstand_lesen())
    assert c.main(["precheck"]) == 0
    (haupt / ".git/FETCH_HEAD").touch()
    assert not c.rueckstand_lesen()


def test_zeigen_zieht_nicht_nach(c, gitlage, monkeypatch, capsys):
    gitlage.ergebnis("abgelehnt")
    def verboten(*args, **kwargs):
        pytest.fail("zeigen schreibt oder startet Nachzug")
    monkeypatch.setattr(c, "nachzug_starten", verboten)
    monkeypatch.setattr(a, "chef_vermerken", verboten)
    vorher = a.chef_nachzug_lesen()
    assert c.main(["zeigen", "--json"]) == 0
    assert any(p["schluessel"] == "hauptordner" for p in json.loads(capsys.readouterr().out)["kandidaten"])
    assert a.chef_nachzug_lesen() == vorher


def test_precheck_dann_zeigen_gleiche_kandidaten(c, gitlage, capsys):
    gitlage.ergebnis("abgelehnt")
    assert c.main(["precheck"]) == 0
    vorher = json.loads(capsys.readouterr().out)["kandidaten"]
    assert c.main(["zeigen", "--json"]) == 0
    nachher = json.loads(capsys.readouterr().out)["kandidaten"]
    assert {(p["schluessel"], p["stand"]) for p in vorher} == {(p["schluessel"], p["stand"]) for p in nachher}


def test_weckbefund_bleibt_sichtbar_wenn_nachzug_dazwischen_endet(c, gitlage):
    gitlage.ergebnis("abgelehnt")
    assert c.main(["precheck"]) == 0
    gitlage.git("merge", "--ff-only", "origin/main"); gitlage.ergebnis("ok")
    p = c.lage()["kandidaten"][0]
    assert p["schluessel"] == "hauptordner"
    vermerken(c, p, "erledigt")
    assert not c.lage()["kandidaten"]
    assert c.main(["precheck"]) == 1
    assert not a.chef_weckbefund_lesen()


def test_alter_nachzug_loescht_neue_marke_nicht(c):
    assert a.chef_nachzug_reservieren("A", zeit=NOW, vor=NOW-timedelta(minutes=30))
    neu = NOW + timedelta(minutes=31)
    assert a.chef_nachzug_reservieren("B", zeit=neu, vor=neu-timedelta(minutes=30))
    assert not a.chef_nachzug_ende("A", "ok", "alt", zeit=neu)
    assert a.chef_nachzug_lesen()["lauf_id"] == "B"
    assert a.chef_nachzug_ende("B", "ok", "neu", zeit=neu)
    assert a.chef_nachzug_lesen()["lauf_id"] is None


@pytest.mark.parametrize("startweg", ["git", "leser", "nachzug_start", "nachzug_kern"])
def test_programmstarts_ohne_fenster_mit_eigener_gruppe(c, monkeypatch, startweg):
    # Nachbesserung R2: echte Startpfade treiben, nur die OS-Prozessgrenze ersetzen.
    import os
    import cockpit_quellen
    from types import SimpleNamespace
    starts = []
    def start(*args, **kwargs):
        starts.append(kwargs)
        return SimpleNamespace(returncode=0, poll=lambda: 0, wait=lambda **kw: 0,
                               check_returncode=lambda: None)
    monkeypatch.setattr(c.subprocess, "run", start)
    monkeypatch.setattr(c.subprocess, "Popen", start)
    monkeypatch.setattr(cockpit_quellen, "_pid_lebt", lambda pid: False)
    if startweg == "git":
        c._git("probe", "rev-parse", "HEAD")
    elif startweg == "leser":
        c.quellen_laufen({"probe": ["chef-test-leser"]})
    elif startweg == "nachzug_start":
        assert c._start_original()
    else:
        assert a.chef_nachzug_reservieren("A", zeit=NOW, vor=NOW)
        assert c.nachziehen("A", 123) == 0
    assert len(starts) == 1
    kw = starts[0]
    if os.name == "nt":
        assert kw["creationflags"] & 0x08000000  # CREATE_NO_WINDOW ist wirksam.
        assert not kw["creationflags"] & 0x18  # Weder DETACHED_PROCESS noch NEW_CONSOLE.
        assert kw["creationflags"] & 0x200  # Eigene Gruppe bleibt fuer kill_baum erhalten.
    else:
        assert kw.get("creationflags", 0) == 0
        assert kw["start_new_session"] is True
    if startweg == "nachzug_start":
        # Keine geerbten Rohre/Terminal-Griffe binden den Nachzug an das Tor.
        assert all(kw[k] == subprocess.DEVNULL for k in ("stdin", "stdout", "stderr"))


def test_nachziehen_ein_prozess_zugleich(c, monkeypatch):
    import chef_lage
    starts = []
    monkeypatch.setattr(c, "nachzug_starten", chef_lage._start_original)
    monkeypatch.setattr(c.subprocess, "Popen", lambda *args, **kwargs: starts.append(args))
    assert c.nachzug_starten()
    erste = a.chef_nachzug_lesen()["lauf_id"]
    assert not c.nachzug_starten() and len(starts) == 1
    monkeypatch.setattr(c, "jetzt", lambda: NOW + timedelta(minutes=31))
    assert c.nachzug_starten() and len(starts) == 2
    assert a.chef_nachzug_lesen()["lauf_id"] != erste


def test_nachziehen_schreibt_ergebnis_je_status(c, monkeypatch):
    import welle_merge
    import worker_automationen
    from types import SimpleNamespace
    monkeypatch.setattr(worker_automationen, "wecker_hauptordner", lambda: "Probe")
    monkeypatch.setattr(c, "_git", lambda *args: SimpleNamespace(stdout="abc"))
    for status, erwartet in (("LANDED", "ok"), ("NACHZUG_OFFEN", "abgelehnt"), ("INDETERMINATE", "abweichend"), ("ausnahme", "abgelehnt"), ("sperre", "sperre")):
        assert a.chef_nachzug_reservieren("A", zeit=NOW, vor=NOW)
        def nachzug(*args, **kwargs):
            if status == "ausnahme":
                raise OSError("Probe")
            if status == "sperre":
                with pytest.raises(TimeoutError):
                    kwargs["sperre"]()
                return SimpleNamespace(status="NACHZUG_OFFEN", message="belegt")
            return SimpleNamespace(status=status, message="Probe")
        if status == "sperre":
            class Schloss:
                def __enter__(self):
                    raise TimeoutError("belegt")
            # Vor dem Aufruf ersetzen: nachziehen_kern importiert die Klasse bei Eintritt.
            monkeypatch.setattr(welle_merge, "MainTxnLock", lambda *args, **kwargs: Schloss())
        monkeypatch.setattr(welle_merge, "_pr_nachzug_unter_g", nachzug)
        assert c.nachziehen_kern("A") == 0
        z = a.chef_nachzug_lesen()
        assert z["art"] == erwartet and z["laeuft_seit_utc"] is None


@pytest.mark.parametrize("tor_bleibt", [False, True])
def test_nachziehen_wartet_auf_torende(c, monkeypatch, tor_bleibt):
    # V1-Ausnahme: echtes Tor-Ende, Kind-Erzeugung bleibt die Systemgrenzen-Attrappe.
    import cockpit_quellen
    import threading
    parent = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                              stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              **verborgen_kwargs())
    gesehen = threading.Event()
    gesehen_ende = []
    monkeypatch.setattr(c, "jetzt", lambda: datetime.now(timezone.utc))
    if tor_bleibt:
        monkeypatch.setattr(c, "TOR_ENDE_S", 0)
    pid_lebt_original = cockpit_quellen._pid_lebt
    def lebt(pid):
        wert = pid_lebt_original(pid)
        if wert:
            gesehen.set()
        else:
            # H2/V7: Der andere Thread kann noch in Popen.wait() sein, obwohl
            # GetExitCodeProcess bereits das Ende meldet. Am gehaltenen Griff
            # synchronisieren statt ein sofort aktualisiertes returncode zu erwarten.
            assert parent.wait(timeout=30) == 0
            gesehen_ende.append(datetime.now(timezone.utc))
        return wert
    def ende():
        assert gesehen.wait(timeout=30)
        parent.stdin.close()
        parent.wait(timeout=30)
    helfer = threading.Thread(target=ende)
    if not tor_bleibt:
        helfer.start()
    monkeypatch.setattr(cockpit_quellen, "_pid_lebt", lebt)
    monkeypatch.setattr(c, "POLL_S", 0.01)  # Test-Zeitnaht, keine verlängerte Frist.
    starts = []
    class Kind:
        returncode = 0
        def wait(self, timeout):
            assert parent.poll() is None if tor_bleibt else parent.poll() == 0
        def poll(self):
            return 0
    def start(*args, **kwargs):
        starts.append(args[0])
        return Kind()
    monkeypatch.setattr(c.subprocess, "Popen", start)
    assert a.chef_nachzug_reservieren("A", zeit=NOW, vor=NOW)
    try:
        assert c.nachziehen("A", parent.pid) == 0
        assert starts
        if tor_bleibt:
            assert starts[0][-1] == "Torende nicht abgewartet; "
            assert "Torende nicht abgewartet" in a.chef_nachzug_lesen()["grund"]
        else:
            assert parent.poll() == 0 and gesehen_ende
            assert c.datum(a.chef_nachzug_lesen()["start_utc"]) >= min(gesehen_ende)
    finally:
        if parent.poll() is None:
            parent.kill()
        parent.wait(timeout=30)
        if not tor_bleibt:
            helfer.join(timeout=30)
            assert not helfer.is_alive()


@pytest.fixture
def prozessbaum(tmp_path):
    from tests._prozess import griffe_bis_testende, halte, LEBT
    from tests._warten import warte_bis
    import adapter_puls
    from subprocess import Popen as popen_baum
    from types import SimpleNamespace
    bereit = tmp_path / "enkel.json"
    prozesse, griffe = [], []
    # Der Enkel erbt absichtlich Ausgabekanaele und bleibt bis zum Baum-Abbruch am Leben.
    code = ("import subprocess,sys,time,json; from pathlib import Path; from scripts.start_hilfe import verborgen_kwargs; "
            "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)'],stdin=subprocess.DEVNULL,**verborgen_kwargs()); "
            "Path(sys.argv[1]).write_text(json.dumps(p.pid)); time.sleep(120)")
    with griffe_bis_testende():
        def starten(argv, **kwargs):
            flags = kwargs.pop("creationflags", 0)
            p = popen_baum([sys.executable, "-c", code, str(bereit)], **kwargs,
                         creationflags=flags_verborgen(flags))
            prozesse.append(p)
            warte_bis(lambda: bereit.exists(), deckel_s=30, meldung="Enkel nicht bereit")
            # Ready-Datei kann vor dem vollständigen Schreiben sichtbar sein: erst JSON abwarten.
            def pid_lesen():
                try:
                    return json.loads(bereit.read_text())
                except ValueError:
                    return None
            pid = warte_bis(pid_lesen, deckel_s=30, meldung="Enkel-Kennung fehlt")
            griffe.extend([halte(p.pid), halte(pid)])
            assert all(g.zustand() == LEBT for g in griffe), [g.meldung() for g in griffe]
            return p
        try:
            yield SimpleNamespace(starten=starten, griffe=griffe)
        finally:
            for p in prozesse:
                if p.poll() is None:
                    adapter_puls.kill_baum(p)
                p.wait(timeout=10)


def test_haengender_nachzug_wird_beendet_und_gemeldet(c, gitlage, monkeypatch, prozessbaum):
    # V1-Ausnahme: echter Kind-/Enkel-Abbruch ist das Prüfziel, nicht eine Kill-Attrappe.
    from tests._prozess import TOT
    from tests._warten import warte_bis
    import cockpit_quellen
    griffe = prozessbaum.griffe
    monkeypatch.setattr(cockpit_quellen, "_pid_lebt", lambda pid: False)
    from subprocess import Popen as popen_nachzug
    def popen(argv, **kwargs):
        if "nachziehen-kern" in argv:
            return prozessbaum.starten(argv, **kwargs)
        flags = kwargs.pop("creationflags", 0)
        return popen_nachzug(argv, **kwargs, creationflags=flags_verborgen(flags))
    monkeypatch.setattr(c.subprocess, "Popen", popen)
    monkeypatch.setattr(c, "NACHZUG_FRIST_S", 0.1)
    assert a.chef_nachzug_reservieren("A", zeit=c.jetzt(), vor=c.jetzt())
    assert c.nachziehen("A", 123) == 0
    z = a.chef_nachzug_lesen()
    assert z["art"] == "haengt" and z["lauf_id"] is None
    warte_bis(lambda: all(g.zustand() == TOT for g in griffe), deckel_s=10,
              meldung="Kind oder Enkel lebt nach Baum-Abbruch")
    assert c.main(["precheck"]) == 0
    assert any(p["stand"] == "Hintergrund-Nachzug:haengt" for p in c.lage()["kandidaten"])


def test_langsamer_leser_wird_quelle_nicht_lesbar(c, monkeypatch, prozessbaum):
    # V1-Ausnahme: reale Prozesse mit vererbten Kanaelen, Frist an der vorhandenen Naht verkleinert.
    from tests._prozess import TOT
    from tests._warten import warte_bis
    griffe = prozessbaum.griffe
    from subprocess import Popen as popen_leser
    def popen(argv, **kwargs):
        if argv == ["chef-test-leser"]:
            return prozessbaum.starten(argv, **kwargs)
        flags = kwargs.pop("creationflags", 0)
        return popen_leser(argv, **kwargs, creationflags=flags_verborgen(flags))
    monkeypatch.setattr(c.subprocess, "Popen", popen)
    beginn = time.monotonic()
    d = c.quellen_laufen({"probe": ["chef-test-leser"]}, frist_s=0.1)
    assert d["probe"]["stand"] == "probe:zu-langsam"
    assert time.monotonic() - beginn < 15
    warte_bis(lambda: all(g.zustand() == TOT for g in griffe), deckel_s=10,
              meldung="Leser-Enkel lebt nach Baum-Abbruch")


@pytest.mark.skipif(os.name != "nt", reason="Nur Windows: unter Linux blockiert ein offener Griff das Löschen nicht, der Fehler kann dort nicht auftreten")
def test_belegte_leser_datei_meldet_statt_abzubrechen(c, monkeypatch, tmp_path, capsys):
    # Attrappen-Prozess, echter Halter: ein zweiter Griff auf 0.err wie bei einem Nachzügler (#5804).
    halter = []

    def oeffnen(datei, *args, **kwargs):
        griff = open(datei, *args, **kwargs)
        if Path(datei).name == "0.err":
            halter.append(open(datei, "rb"))
        return griff

    def popen(argv, stdout, **kwargs):
        stdout.write(b"[]")
        return SimpleNamespace(returncode=0, poll=lambda: 0)

    monkeypatch.setattr(c, "open", oeffnen, raising=False)
    monkeypatch.setattr(c.subprocess, "Popen", popen)
    monkeypatch.setattr(c.tempfile, "tempdir", str(tmp_path))
    try:
        assert c.quellen_laufen({"probe": ["chef-test-leser"]}) == {"probe": []}
        rest, = tmp_path.glob("chef-leser-*")
        meldung = capsys.readouterr().err
        assert "Ordner blieb liegen" in meldung and rest.name in meldung
    finally:
        for griff in halter:
            griff.close()
        for ordner in tmp_path.glob("chef-leser-*"):
            shutil.rmtree(ordner)


def test_sperre_nach_abbruch_frei(c, tmp_path):
    # V1-Ausnahme: nur ein echter Prozess-Abbruch prüft Freigabe des Betriebssystem-Locks.
    import adapter_puls
    import welle_merge
    from tests._warten import warte_bis
    subprocess.run(["git", "init", str(tmp_path / "repo")], stdin=subprocess.DEVNULL,
                   capture_output=True, check=True, timeout=30, **verborgen_kwargs())
    repo = str(tmp_path / "repo"); bereit = tmp_path / "bereit"
    code = "import sys,time; sys.path.insert(0,sys.argv[1]); from welle_merge import MainTxnLock; from pathlib import Path; lock=MainTxnLock(sys.argv[2]).__enter__(); Path(sys.argv[3]).touch(); time.sleep(120)"
    proc = subprocess.Popen([sys.executable, "-c", code, str(Path(welle_merge.__file__).parent), repo, str(bereit)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=flags_verborgen(c.PROZESS_GRUPPE), start_new_session=c.os.name != "nt")
    try:
        warte_bis(lambda: bereit.exists(), deckel_s=30, meldung="Kind hat Sperre nicht erworben")
        with pytest.raises(TimeoutError):
            with welle_merge.MainTxnLock(repo, timeout=0):
                pass
        adapter_puls.kill_baum(proc)
        proc.wait(timeout=10)
        with welle_merge.MainTxnLock(repo, timeout=10):
            pass
    finally:
        if proc.poll() is None:
            adapter_puls.kill_baum(proc)
        proc.wait(timeout=10)


# Naechster: test_haengender_nachzug_wird_beendet_und_gemeldet; dort ist die Frist verkleinert und die Ortszahl egal.
# Rueckverfolgung: Audit 8cf5b710f1f3 | Frist je Ort, Gesamtfrist = Frist mal Zahl der verschiedenen Orte
@pytest.mark.parametrize("orte, frist", [(["a"], 600), (["a", "b"], 1200)])
def test_nachzug_frist_gilt_je_ort(c, monkeypatch, orte, frist):
    import cockpit_quellen
    import worker_automationen
    fristen = []

    class Kind:
        def wait(self, timeout):
            fristen.append(timeout)
            raise subprocess.TimeoutExpired("kind", timeout)

        def poll(self):
            return 1

    monkeypatch.setattr(cockpit_quellen, "_pid_lebt", lambda pid: False)
    monkeypatch.setattr(worker_automationen, "_precheck_orte", lambda: orte)
    monkeypatch.setattr(c.subprocess, "Popen", lambda *a, **kw: Kind())
    monkeypatch.setattr(c.adapter_puls, "kill_baum",
                        lambda p: SimpleNamespace(bestaetigt=True, baum=True, grund=""))
    assert a.chef_nachzug_reservieren("A", zeit=c.jetzt(), vor=c.jetzt())
    assert c.nachziehen("A", 123) == 0
    assert fristen == [frist]
    assert a.chef_nachzug_lesen()["grund"] == "Nachzug nach %d s beendet" % frist


# Naechster: test_tor_meldet_nur_bei_abgelehntem_vorspulen; dort gibt es nur einen Ort.
# Rueckverfolgung: Code-Durchsicht 21523ae91548, Fund 4 | attach the reason only to the place it names
def test_rueckstand_grund_nur_am_verursachenden_ort(c, gitlage, monkeypatch):
    import worker_automationen
    erster, zweiter = str(gitlage.haupt), str(gitlage.haupt) + "/."     # derselbe Baum, zwei Orte
    monkeypatch.setattr(worker_automationen, "_precheck_orte", lambda: [erster, zweiter])

    def details():
        return {p["schluessel"]: p["detail"] for p in c.rueckstand_lesen()
                if p["schluessel"] in ("werkzeugort", "hauptordner")}

    gitlage.ergebnis("abgelehnt", "Torende nicht abgewartet; Ort %s: schmutzig; Rest" % erster)
    assert details() == {"werkzeugort": "Ort %s: Torende nicht abgewartet; schmutzig; Rest" % erster,
                         "hauptordner": "Ort %s: nicht versucht" % zweiter}
    gitlage.ergebnis("abgelehnt", "Ort %s: vorgespult; Ort %s: nicht auf main" % (erster, zweiter))
    assert details() == {"werkzeugort": "Ort %s: vorgespult" % erster,
                         "hauptordner": "Ort %s: nicht auf main" % zweiter}
