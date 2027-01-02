"""#5615 KO-3: `wieder` zeigt die Ereignisse der Vorfahren.

gh, git und der uebrige `wieder`-Weg sind Attrappen; die echte GitHub-Antwort und ihre Laufzeit
faengt diese Datei nicht.
"""
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import ereignis

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
START = 1798416000                       # 2026-12-28T00:00:00Z: erster Reflog-Eintrag des Kind-Ordners
NEU, ALT = "2026-12-28T10:00:00Z", "2026-12-20T10:00:00Z"


def ereignistext(nummer, gilt="Vorhaben", zitat=None, ersetzt=None):
    felder = {"Hans (wörtlich)": zitat or "Satz %d" % nummer, "Fundstelle": "Chat · 2026-12-28 · Planer",
              "Chat-Auszug": zitat or "Satz %d" % nummer, "Lesart Planer": "Lesart", "Gilt für": gilt}
    if ersetzt:
        felder["Ersetzt"] = "E%d" % ersetzt
    return ereignis.ereignis_bauen(nummer, "2026-12-28", "Auftrag mit Deutung", felder)


def komm(kid, body, erstellt=NEU, geaendert=None, fassungen=()):
    return {"databaseId": kid, "id": "IC_%d" % kid, "createdAt": erstellt, "updatedAt": geaendert or erstellt,
            "url": "https://example.test/c%d" % kid, "body": body,
            "userContentEdits": {"nodes": [{"editedAt": z, "diff": d} for z, d in fassungen]}}


def seite(nr, kommentare, cursor=None):
    return {"number": nr, "comments": {"pageInfo": {"hasPreviousPage": cursor is not None,
                                                    "startCursor": cursor}, "nodes": kommentare}}


@pytest.fixture
def welt(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("ticket_sitzung_ereignis_test", SKRIPTE / "ticket_sitzung.py")
    ts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ts)
    ordner = tmp_path / "ticket"
    ordner.mkdir()

    class Welt:
        def __init__(self):
            self.vorfahren = [seite(100, [])]       # naechster zuerst
            self.planer = None
            self.alt = {}                           # (nr, cursor) -> Seite
            self.fehler = None
            self.aufrufe = []
            self.reflog = "HEAD@{%d}\n" % (START + 50) + "HEAD@{%d}\n" % START
            self.stand = ""
            self.planer_fehler = None

        def auftrag(self, extra=""):
            (ordner / "Auftrag.md").write_text("# Auftrag\n" + extra, encoding="utf-8")

        def gh(self, args, zeit, eingabe=None):
            self.aufrufe.append((list(args), zeit))
            if self.fehler == "zeit":
                return None, ts.halte_tafel._GH_ZEITUEBERSCHREITUNG % zeit
            if self.fehler:
                return None, self.fehler
            felder = dict(a.split("=", 1) for a in args if "=" in a and not a.startswith("query="))
            if "cursor" in felder:
                alt = self.alt[(int(felder["nr"]), felder["cursor"])]
                if isinstance(alt, str):
                    return None, alt
                return json.dumps({"data": {"repository": {"issue": alt}}}), None
            if "planer" in felder and self.planer_fehler:
                return None, self.planer_fehler
            eltern = None
            for stufe in reversed(self.vorfahren):
                repo_name = stufe.get("repo", ts.TICKET_REPO)
                eltern = dict(stufe, repository={"nameWithOwner": repo_name}, parent=eltern)
            repo = {"eigen": {"parent": eltern}}
            if "planer" in felder:
                repo["planer"] = self.planer
            return json.dumps({"data": {"repository": repo}}), None

        def git(self, wo, *args):
            if args[0] == "rev-parse":
                return str(ordner) + "\n"
            if args[0] == "reflog":
                return self.reflog
            return {"status": "", "rev-list": "0\t0\n", "log": ""}[args[0]]

        def lauf(self, kurz=True):
            return ts._wieder_text(SimpleNamespace(kurz=kurz), ordner)

    w = Welt()
    w.ts = ts
    w.ordner = ordner
    monkeypatch.setattr(ts.halte_tafel, "_gh", w.gh)
    monkeypatch.setattr(ts.halte_tafel, "tafel_lesen", lambda zeit=None: ({"body": "", "comments": []}, None))
    monkeypatch.setattr(ts, "_wieder_ticket_lesen", lambda nr, kurz: (
        {"body": "", "comments": [{"body": w.stand, "createdAt": NEU, "author": {"login": "x"}}]
         if w.stand else []}, None))
    monkeypatch.setattr(ts, "_wieder_git", w.git)
    monkeypatch.setattr(ts, "_ticket_nr_aus_ordner", lambda cwd: "201")
    monkeypatch.setattr(ts, "_wieder_spiele_zeilen", lambda nr: [])
    monkeypatch.setattr(ts, "_plan_alter_zeilen", lambda *a: [])
    w.auftrag()
    return w


def test_wieder_zeigt_alle_neuen_ereignisse_der_vorfahren(welt):
    welt.vorfahren = [seite(100, [komm(i, ereignistext(i)) for i in range(1, 8)]
                            # Runde 2, Punkt 8: nur ein lesbarer Abgleich zaehlt.
                            + [komm(20, abgleichtext(2, "Lesart", "treu")),
                               komm(21, ereignistext(8, "#999")),
                               komm(22, ereignistext(9, "#201", ersetzt=1))]),
                      seite(50, [komm(30, ereignistext(1, zitat="vom Grossen " + "x" * 200))])]
    out = welt.lauf()
    assert "Entscheidungen am Vorhaben #100" in out and "Entscheidungen am Vorhaben #50" in out
    for i in range(1, 8):
        assert "E%d · 2026-12-28 · Auftrag mit Deutung · „Satz %d“" % (i, i) in out
        assert "https://example.test/c%d " % i in out
    assert "E8 ·" not in out and "E9 ·" in out
    zeilen = {z.split(" · ")[0]: z for z in out.splitlines() if z.startswith("- E")}
    # Runde 2, Punkt 8: die Anzeige nennt das Urteil statt „vorhanden“.
    assert "ersetzt durch E9" in out and "Abgleich: Lesart treu" in out and "Abgleich: keiner" in out
    assert "…“" in out and "x" * 150 not in out and zeilen
    [(args, zeit)] = welt.aufrufe
    assert zeit <= welt.ts.WIEDER_EREIGNIS_ZEIT
    assert any("userContentEdits(last:1)" in a and "comments(last:100)" in a for a in args)


def test_vorfahr_ueber_100_kommentare_zweite_seite(welt):
    welt.vorfahren = [seite(100, [komm(2, ereignistext(2))], cursor="c1")]
    welt.alt[(100, "c1")] = seite(100, [komm(1, ereignistext(1)), komm(9, "alt", ALT)], cursor="c2")
    out = welt.lauf()
    assert "E1 ·" in out and "E2 ·" in out
    assert len(welt.aufrufe) == 2                    # c2 liegt vor dem Ordner-Start: nicht abgerufen


def test_aeltere_ereignisse_nur_als_anzahl(welt):
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1), ALT), komm(2, ereignistext(2), ALT),
                                  komm(3, ereignistext(3))])]
    out = welt.lauf()
    assert "E3 ·" in out and "E1 ·" not in out
    assert "2 ältere Ereignisse: python scripts/ereignis.py lesen 100" in out
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1), ALT)], cursor="c1")]
    assert "mindestens 1 ältere Ereignisse" in welt.lauf()


def test_ungelesene_seiten_ohne_aeltere_ereignisse_genannt(welt):
    # Seite 1 reicht vor den Ordner-Start (kein weiterer Abruf), darunter kein aelteres Ereignis.
    zeile = ("ältere Kommentare nicht durchsucht, doppelte Nummern nicht geprüft: "
             "python scripts/ereignis.py lesen 100")
    for gelesen in ([komm(1, "alt", ALT), komm(2, ereignistext(2))], [komm(1, "alt", ALT)]):
        welt.vorfahren = [seite(100, gelesen, cursor="c1")]
        out = welt.lauf()
        assert "Entscheidungen am Vorhaben #100" in out and zeile in out
    welt.vorfahren = [seite(100, [komm(1, "alt", ALT)])]          # alles gelesen: still
    assert "nicht durchsucht" not in welt.lauf()


def test_ordner_start_unbestimmbar_alles_neu(welt):
    welt.reflog = None
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1), ALT)])]
    out = welt.lauf()
    assert "E1 ·" in out and "Start dieses Ordners nicht bestimmbar" in out


def test_gesamttext_grenze_nennt_restzahl(welt):
    welt.stand = "## Stand\n" + "s" * 3000
    welt.vorfahren = [seite(100, [komm(i, ereignistext(i), "2026-12-28T%02d:%02d:00Z" % (i // 60, i % 60))
                                  for i in range(1, 91)])]
    out = welt.lauf()
    assert len(out) <= welt.ts.WIEDER_TEXT_MAX
    gezeigt = [int(z[3:].split(" ")[0]) for z in out.splitlines() if z.startswith("- E")]
    assert gezeigt and gezeigt == list(range(gezeigt[0], 91))       # aelteste fallen zuerst
    assert "%d Ereignisse nicht gezeigt (Textgrenze)" % (90 - len(gezeigt)) in out
    assert "python scripts/ereignis.py lesen 100" in out


@pytest.mark.parametrize("fehler,erwartet", [("zeit", "Eltern-Ereignisse nicht lesbar (Zeit)"),
                                             ("HTTP 502", "Eltern-Ereignisse nicht lesbar (HTTP 502)")])
def test_zeitgrenze_und_lesefehler_laut(welt, fehler, erwartet):
    welt.fehler = fehler
    out = welt.lauf()
    assert erwartet in out and "python scripts/ereignis.py lesen --vorfahren 201" in out


def test_fehler_auf_zweiter_seite_zeigt_gelesenes(welt):
    welt.vorfahren = [seite(100, [komm(2, ereignistext(2))], cursor="c1")]
    welt.alt[(100, "c1")] = "HTTP 500"
    out = welt.lauf()
    assert "E2 ·" in out and "nicht lesbar (HTTP 500)" in out and "Rest ungelesen" in out


def test_bearbeitet_erstfassung_und_ungueltig_laut(welt):
    original = ereignistext(1, zitat="der erste Satz")
    welt.vorfahren = [seite(100, [
        komm(1, "umgeschrieben", geaendert="2026-12-28T11:00:00Z", fassungen=[(NEU, original)]),
        # Nicht zeitgleich mit der Anlage: kein Beleg fuer die Erstfassung.
        komm(2, ereignistext(2), geaendert="2026-12-28T11:00:00Z",
             fassungen=[("2026-12-28T11:00:00Z", ereignistext(2))])])]
    out = welt.lauf()
    assert "„der erste Satz“" in out and "E2 ·" not in out
    assert "2 ungültige oder unbestimmbare Ereignisse" in out


def test_warnungen_des_lesers_sichtbar(welt):
    """Der Leser warnt (11zd), `wieder` darf das nicht verschlucken."""
    # Mehrfachersetzung: an den gezeigten Zeilen.
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1)), komm(2, ereignistext(2, ersetzt=1)),
                                  komm(3, ereignistext(3, ersetzt=1))])]
    zeilen = {z.split(" · ")[0]: z for z in welt.lauf().splitlines() if z.startswith("- E")}
    assert all("⚠ E1 mehrfach ersetzt: E2, E3" in zeilen[n] for n in ("- E2", "- E3"))
    # Dieselben Warnungen an aelteren, nicht gezeigten Ereignissen: Anzahl mit Leseweg.
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1), ALT), komm(2, ereignistext(2, ersetzt=1), ALT),
                                  komm(3, ereignistext(3, ersetzt=1), ALT)])]
    assert "2 Warnungen an nicht gezeigten Ereignissen: python scripts/ereignis.py lesen 100" in welt.lauf()
    # Ziel fehlt, alles gelesen: Wortlaut des Lesers.
    welt.vorfahren = [seite(100, [komm(5, ereignistext(5, ersetzt=2))])]
    assert "⚠ ersetztes E2 nicht auffindbar (gelöscht oder bearbeitet)" in welt.lauf()
    # Ziel fehlt, aeltere Seiten ungelesen: keine Loeschung behaupten.
    welt.vorfahren = [seite(100, [komm(4, "alt", ALT), komm(5, ereignistext(5, ersetzt=2))], cursor="c1")]
    out = welt.lauf()
    assert "⚠ ersetztes E2 nicht unter den gelesenen Kommentaren (ältere nicht gelesen)" in out
    assert "gelöscht" not in out


def test_planer_zweig_und_starter_abweichung(welt):
    welt.auftrag("Planer: #300\nStarter-Ticket: #300\n")
    welt.planer = seite(300, [komm(5, ereignistext(5))])
    out = welt.lauf()
    assert "Entscheidungen am Vorhaben #300" in out
    assert "Starter-Ticket #300 weicht vom GitHub-Eltern #100 ab" in out


def test_doppelte_planerzeile_laut(welt):
    welt.auftrag("Planer: #300\nPlaner: #301\n")
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1))])]
    out = welt.lauf()
    assert "mehrfache Planer-Zeile" in out and "E1 ·" in out


def test_ohne_ereignisse_kein_block(welt):
    welt.vorfahren = [seite(100, [komm(1, "nur Text")])]
    out = welt.lauf()
    assert "Entscheidungen am Vorhaben" not in out and "Eltern-Ereignisse" not in out


def test_unlesbares_planer_ticket_reisst_vorfahren_nicht_mit(welt):
    welt.auftrag("Planer: #300\n")
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1))])]
    welt.planer_fehler = "gh: Could not resolve to an Issue with the number of 300."
    out = welt.lauf()
    assert "E1 ·" in out and "Eltern-Ereignisse nicht lesbar" not in out
    assert "Planer-Ticket #300 nicht lesbar" in out and "python scripts/ereignis.py lesen 300" in out
    erste, zweite = (zeit for _, zeit in welt.aufrufe)
    assert zweite <= erste                           # beide innerhalb derselben 4 s


@pytest.mark.parametrize("fehler", ["HTTP 502", None])
def test_nachleseweg_nennt_planer_bei_ungelesener_kette(welt, monkeypatch, fehler):
    welt.auftrag("Planer: #300\n")
    welt.fehler = fehler
    if fehler is None:                               # Ausnahme erst beim Aufbereiten
        monkeypatch.setattr(welt.ts, "_wieder_ereignis_zeilen", lambda *a: 1 / 0)
        welt.vorfahren = []
        welt.planer = seite(300, [])
    out = welt.lauf()
    assert "python scripts/ereignis.py lesen --vorfahren 201; python scripts/ereignis.py lesen 300" in out


def test_kettenfehler_zeigt_alte_ereignisse_nicht_als_neu(welt):
    welt.auftrag("Planer: #300\n")
    welt.planer = seite(300, [komm(5, ereignistext(5))])
    fremd = dict(seite(50, []), repo="fremd/repo")
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1), ALT)]), fremd]
    out = welt.lauf()
    assert "Vorfahre in fremdem Repository" in out
    assert "E1 ·" not in out and "1 ältere Ereignisse" in out
    assert "E5 ·" in out and "Start dieses Ordners nicht bestimmbar" not in out


def test_planerzeile_trotz_offenem_code_zaun_im_ticket_text(welt):
    welt.auftrag("## Ziel\n```\n## Erster Schritt\nPlaner: #300\n")
    welt.planer = seite(300, [komm(5, ereignistext(5))])
    assert "Entscheidungen am Vorhaben #300" in welt.lauf()


def test_ungelesene_seiten_nennen_ungepruefte_doppelnummern(welt):
    satz = ("ältere Kommentare nicht durchsucht, doppelte Nummern nicht geprüft: "
            "python scripts/ereignis.py lesen 100")
    # Auch neben "mindestens n aeltere Ereignisse": genau eine Zeile zu den ungelesenen Seiten.
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1), ALT), komm(2, ereignistext(4))], cursor="c1")]
    zeilen = welt.lauf().splitlines()
    assert zeilen.count(satz) == 1 and sum("nicht durchsucht" in z for z in zeilen) == 1


@pytest.mark.parametrize("reflog", ["HEAD@{%d}\n" % (START + 90 * 86400), None])
def test_ordner_start_uebersteht_git_gc(welt, reflog):
    """git gc hat die alten Reflog-Eintraege geloescht; die `.git`-Datei traegt die Anlagezeit."""
    marke = welt.ordner / ".git"
    marke.write_text("gitdir: x\n", encoding="utf-8")
    os.utime(marke, (START, START))
    welt.reflog = reflog
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1)), komm(2, ereignistext(2), ALT)])]
    out = welt.lauf()
    assert "E1 ·" in out and "E2 ·" not in out and "1 ältere Ereignisse" in out


def test_ordner_start_git_ordner_zaehlt_nur_reflog(welt):
    marke = welt.ordner / ".git"
    marke.mkdir()
    os.utime(marke, (0, 0))
    welt.vorfahren = [seite(100, [komm(2, ereignistext(2), ALT)])]
    assert "E2 ·" not in welt.lauf()


def abgleichtext(nummer, gegenstand, urteil):
    ergebnis = ["Urteil: %s" % urteil, "Beleg: Probe"] if urteil else ["Abgleich nicht gelaufen: Probe"]
    return "\n".join(["## Abgleich zu E%d · 2026-12-28" % nummer, "Modell: Probe",
                      "Gegenstand: %s" % gegenstand, *ergebnis, "Zustand: offen"])


def test_wieder_verwirft_entlastung_wie_stand(welt):
    """RED: `wieder` zeigt „treu“, obwohl ein spaeter bearbeiteter Kommentar ohne Erstfassung es entwertet."""
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1)),
                                  komm(20, abgleichtext(1, "Lesart", "treu")),
                                  komm(21, abgleichtext(1, "Kind #201", "umgedeutet")),
                                  komm(30, "nachtraeglich bearbeitet", geaendert="2026-12-28T11:00:00Z")])]
    zeile = [z for z in welt.lauf().splitlines() if z.startswith("- E1")]
    assert [z.split(" · ")[-1] for z in zeile] == ["Abgleich: Kind #201 umgedeutet, Lesart ungeprüft"]


def test_wieder_zeigt_urteil_statt_vorhanden(welt):
    """RED: `wieder` meldet nur „vorhanden“ und zaehlt fremde Kinder oder Unlesbares als Abgleich."""
    laeufe = [(1, "Lesart", "treu"), (1, "Kind #201", "treu"), (1, "Kind #201", "umgedeutet"),
              (2, "Kind #201", None), (3, "Kind #999", "umgedeutet"), (5, "Lesart", "verkleinert"),
              (5, "Lesart", None)]
    welt.vorfahren = [seite(100, [komm(i, ereignistext(i)) for i in range(1, 6)]
                            + [komm(20 + i, abgleichtext(*lauf)) for i, lauf in enumerate(laeufe)]
                            + [komm(40, "## Abgleich zu E4\nok")])]
    zeilen = {z.split(" · ")[0][2:]: z.split(" · ")[-1] for z in welt.lauf().splitlines() if z.startswith("- E")}
    assert zeilen == {"E1": "Abgleich: Kind #201 umgedeutet, Lesart treu",
                      "E2": "Abgleich: Kind #201 nicht gelaufen", "E3": "Abgleich: keiner",
                      "E4": "Abgleich: keiner",
                      "E5": "Abgleich: Lesart verkleinert (neuer Lauf nicht gelaufen)"}


def test_wieder_kind_treu_mit_spaeterem_ausfall_ist_ungeprueft(welt):
    """RED: `wieder` zeigt fuer das Kind weiter „treu“, obwohl der neue Lauf ausfiel."""
    laeufe = [(1, "Kind #201", "treu"), (1, "Kind #201", None), (1, "Lesart", "treu"), (1, "Lesart", None)]
    welt.vorfahren = [seite(100, [komm(1, ereignistext(1))]
                            + [komm(20 + i, abgleichtext(*lauf)) for i, lauf in enumerate(laeufe)])]
    zeile = [z.split(" · ")[-1] for z in welt.lauf().splitlines() if z.startswith("- E1")]
    assert zeile == ["Abgleich: Kind #201 ungeprüft (neuer Lauf nicht gelaufen), "
                     "Lesart treu (neuer Lauf nicht gelaufen)"]


@pytest.mark.parametrize("ticket,anzeige", [
    ({"body": "## Ziel\nAltes Ziel", "comments": []}, "treu"),
    ({"body": "## Ziel\nNeues Ziel", "comments": []}, "ungeprüft"),
    (None, "treu (Ziel-Stand nicht geprüft)")])
def test_wieder_vergleicht_heutiges_ziel(welt, monkeypatch, ticket, anzeige):
    """RED: `wieder` zeigt „treu“, obwohl sich das Ziel seitdem geaendert hat oder nicht lesbar ist."""
    beleg = "Beleg: Probe · Ziel: " + ereignis.fingerabdruck("Altes Ziel")
    welt.vorfahren = [seite(100, [
        komm(1, ereignistext(1)),
        komm(20, abgleichtext(1, "Kind #201", "treu").replace("Beleg: Probe", beleg))])]
    monkeypatch.setattr(welt.ts, "_wieder_ticket_lesen",
                        lambda nr, kurz: (ticket, None if ticket else "HTTP 502"))
    zeile = [z.split(" · ")[-1] for z in welt.lauf().splitlines() if z.startswith("- E1")]
    assert zeile == ["Abgleich: Kind #201 " + anzeige]
    assert len(welt.aufrufe) == 1                    # der Ticket-Text kostet keine weitere Abfrage
