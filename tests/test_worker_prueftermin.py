"""SYS-PRUEFTERMIN-01: echte Karten, echte Wegwerf-Ablage; keine Netzaufrufe."""
import importlib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
import worker_ablage as wa
import worker_start as ws
import worker_tafel as wt

HEUTE = date(2026, 12, 15)
JETZT = datetime(2026, 12, 15, 9, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]
KARTE = """**Ticket:** #571
## Ziel-Karte
| Feld | Inhalt |
|---|---|
| **Woran gemessen (eine Messgröße)** | wiederkehrende Befunde: `python scripts/messen.py` |
| **Ausgangswert** | 4 laut Messung |
| **Prüftermin** | 2026-11-29 |
| **Versuchsobjekt** | keins |
## Ende
**Ziel-Abnahme:** offen
"""


@pytest.fixture
def welt(tmp_path, monkeypatch):
    p = importlib.import_module("worker_prueftermin")
    monkeypatch.setattr(p, "ROOT", tmp_path)
    plan = {"chats": {"system": {"ticket": 2388}, "newsfeed": {"ticket": 2389}},
            "toleranz_min": 120, "erneuern": "0 8 * * 1,3,5",
            "routinen": [{"routine": "prueftermin", "gruppe": "system", "cron": "30 8 * * 2",
                          "seit": "2026-12-09", "aktiv": False}]}
    return p, tmp_path, plan


def karte(root, *, archiv=False, text=KARTE):
    rel = "_archive/vorhaben/BAUPLAN_Test.md" if archiv else "docs/vorhaben/bau-system/571-test/BAUPLAN_Test.md"
    pfad = root / rel
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(text, encoding="utf-8")
    return rel


def lauf(welt):
    return welt[0].lauf(heute=HEUTE, jetzt=JETZT)


def ablegen(b, zeit=JETZT):
    wa.lauf_schreiben("prueftermin", "bericht", "Bericht", b["melden"], True,
                      gestartet=zeit, beendet=zeit)


def test_archivplan_ueberfaellig_gemeldet(welt):
    rel = karte(welt[1], archiv=True)
    b = lauf(welt)
    assert b["melden"][0]["kennung"] == rel + " · 2026-11-29"
    assert b["melden"][0]["ticket"] == 571


def test_unlesbarer_wert_laut(welt):
    karte(welt[1], text=KARTE.replace("offen", "fällig"))
    # Runde 2: Volltext im Bericht pruefen, nicht mehr in der kurzen Tafelzeile.
    f = lauf(welt)["bericht"][0]
    assert "überschritten" in f["befund"] and "unlesbar" in f["befund"]
    assert "Zeile" in f["befund"] and "BAUPLAN_Test.md" in f["kennung"]
    assert f["messgroesse"] == "wiederkehrende Befunde: `python scripts/messen.py`"
    assert f["ausgangswert"] == "4 laut Messung"
    assert f["vorlage"].startswith("**Ziel-Abnahme:**")


@pytest.mark.parametrize("archiv", [False, True], ids=["main", "archiv"])
def test_altplan_unlesbarer_termin_nur_gezaehlt(welt, monkeypatch, archiv):
    # Fehler: nicht abhakbare Altplan-Einschraenkungen hielten die Ampel gelb.
    import gate_vorflug as gv
    karte(welt[1], archiv=archiv, text=KARTE.replace("2026-11-29", "erster echter Lauf"))
    monkeypatch.setattr(gv, "ist_altbestand", lambda pfad: (not archiv, None))
    b = lauf(welt)
    assert b["melden"] == [] and b["eingeschraenkt"] == [] and b["warnungen"] == []
    assert b["messgroesse"] == 0
    assert "1 Altpläne mit unlesbarem Prüftermin (nicht gemeldet, Check 24)" in b["zaehlung"]


@pytest.mark.parametrize("archiv", [False, True], ids=["main", "archiv"])
def test_trocken_bericht_listet_unlesbare_altplaene(welt, monkeypatch, archiv):
    # Fehler: Altplaene mit unlesbarem Termin wurden nur gezaehlt, ohne Datei und Zeile.
    import gate_vorflug as gv
    lang = "erster echter Lauf " + "x" * 100
    rel = karte(welt[1], archiv=archiv, text=KARTE.replace("2026-11-29", lang))
    monkeypatch.setattr(gv, "ist_altbestand", lambda pfad: (not archiv, None))
    b = lauf(welt)
    zeilen = b["zaehlung"].splitlines()
    assert "1 Altpläne mit unlesbarem Prüftermin" in zeilen[0]
    nr = next(i for i, z in enumerate(KARTE.splitlines(), 1) if "**Prüftermin**" in z)
    assert len(zeilen) == 2
    assert zeilen[1].startswith(f"{rel}:{nr} — erster echter Lauf x")
    zelle = zeilen[1].split(" — ", 1)[1]
    assert len(zelle) == 80 and zelle.endswith("…")
    assert b["melden"] == [] and b["eingeschraenkt"] == []


def test_kein_termin_mit_grund_nicht_gemeldet(welt):
    # Fehler: erlaubter Terminverzicht wurde als unlesbarer Termin alarmiert.
    karte(welt[1], text=KARTE.replace("2026-11-29", "kein Termin — Grund: keine zeitliche Messung"))
    b = lauf(welt)
    assert b["melden"] == [] and b["warnungen"] == [] and b["eingeschraenkt"] == []
    assert b["messgroesse"] == 0
    assert "0 Altpläne mit unlesbarem Prüftermin" in b["zaehlung"]


def test_ticket_kopf_hinter_stand_erkannt(welt):
    # Fehler: uebliche Archiv-Kopfzeile hinter Stand verlor ihre Ticket-Zuordnung.
    karte(welt[1], archiv=True, text=KARTE.replace("**Ticket:** #571", "**Stand:** 2026-12-10 · **Ticket:** #571"))
    b = lauf(welt)
    assert b["melden"][0]["ticket"] == 571
    assert "warnung" not in b["melden"][0]


def test_kuenftiger_termin_nur_zaehlzeile(welt):
    karte(welt[1], text=KARTE.replace("2026-11-29", "2026-12-30"))
    b = lauf(welt)
    assert b["melden"] == [] and b["kuenftig"] == 1
    assert "1 Termine kommen noch" in b["zaehlung"]


def test_abgelesener_plan_nicht_gemeldet(welt):
    karte(welt[1], text=KARTE.replace("offen", "ja · nach ✅ 3 · Beleg: 0"))
    assert lauf(welt)["melden"] == []


def test_unlesbares_datum_laut(welt):
    karte(welt[1], text=KARTE.replace("2026-11-29", "offen — setzt Hans"))
    b = lauf(welt)
    assert "unlesbar" in b["warnungen"][0]["text"]
    assert "BAUPLAN_Test.md" in b["warnungen"][0]["text"] and "Zeile" in b["warnungen"][0]["text"]


def test_fall_ohne_ticket_warnung_in_tafel(welt):
    # Fehler: ticket=None allein benennt die fehlende Zuordnung nicht als Warnung.
    rel = karte(welt[1], archiv=True, text=KARTE.replace("**Ticket:** #571\n", ""))
    b = lauf(welt)
    assert b["melden"][0]["ticket"] is None
    assert any(rel in w["text"] and "Ticket" in w["text"] for w in b["warnungen"])
    ablegen(b)
    lage = wt.lage(welt[2], jetzt=JETZT, kurz=True)
    assert rel in lage and "warnung: keine Ticket-Zuordnung" in lage


def test_lesefehler_kein_teilbericht(welt, monkeypatch):
    karte(welt[1])
    monkeypatch.setattr(welt[0], "plan_termin_lesen", lambda p: (_ for _ in ()).throw(OSError("kaputt")))
    b = lauf(welt)
    assert b["melden"] == [] and b["messgroesse"] is None
    assert b["eingeschraenkt"] and "kaputt" in b["eingeschraenkt"][0]["grund"]


def test_fall_bleibt_eine_offene_zeile_ueber_zwei_laeufe(welt):
    karte(welt[1])
    ablegen(lauf(welt), JETZT - timedelta(days=7))
    ablegen(lauf(welt))
    daten = wt.lage_daten(welt[2], jetzt=JETZT, kurz=True)
    assert len(daten["faelle"]) == 1
    assert len([h for h in daten["handlung"] if h["art"] == "fall"]) == 1
    assert "BAUPLAN_Test.md" in wt.lage_text(daten)


def test_schliessbefehl_schliesst_von_routine_erzeugten_fall(welt):
    karte(welt[1])
    b = lauf(welt)
    ablegen(b)
    with pytest.raises(wa.WorkerFehler, match="Kein offener Fall"):
        wt.fall_erledigt("prueftermin", nr=571, grund="Prüftermin-überschritten")
    wt.fall_erledigt("prueftermin", kennung=b["melden"][0]["kennung"])
    with wa._verbindung() as db:
        assert db.execute("SELECT offen FROM faelle WHERE routine='prueftermin'").fetchone()[0] == 0
    assert "BAUPLAN_Test.md" not in wt.lage(welt[2], jetzt=JETZT, kurz=True)


def test_messgroesse_fall_vor_3_tagen_zuletzt_gemeldet_zaehlt_nicht(welt):
    karte(welt[1])
    ablegen(lauf(welt), JETZT - timedelta(days=9))
    ablegen(lauf(welt), JETZT - timedelta(days=3))
    assert lauf(welt)["messgroesse"] == 0


def test_messgroesse_fall_vor_9_tagen_zuletzt_gemeldet_zaehlt(welt):
    karte(welt[1]); ablegen(lauf(welt), JETZT - timedelta(days=9))
    assert lauf(welt)["messgroesse"] == 1


def test_messgroesse_fall_ohne_tafelzeile_zaehlt(welt):
    karte(welt[1])
    # Ein frischer Routine-Lauf OHNE diesen Fall ist keine Vorlage dieses Falls.
    wa.lauf_schreiben("prueftermin", "bericht", "ohne Vorlage", [], False,
                      gestartet=JETZT - timedelta(days=1), beendet=JETZT - timedelta(days=1))
    assert lauf(welt)["messgroesse"] == 1


def test_messgroesse_geschlossener_fall_zaehlt(welt):
    karte(welt[1]); b = lauf(welt); ablegen(b)
    wt.fall_erledigt("prueftermin", kennung=b["melden"][0]["kennung"])
    assert lauf(welt)["messgroesse"] == 1


class StarterAussen(ws.Aussen):
    """Nur Prozess/Netzgrenzen ersetzt; Starter, Routine und SQLite bleiben echt."""
    def __init__(self, root, welt):
        super().__init__(root)
        self.welt = welt

    def git(self, *args):
        if args[0] == "fetch":
            return ""
        if args[0] == "show":
            return (ROOT / "docs/worker/prueftermin.md").read_text(encoding="utf-8")
        if args[0] == "rev-parse":
            return "a" * 40
        raise AssertionError(args)

    def festes_skript(self, skript_pfad, nur_pruefen, stand=None):
        return lauf(self.welt)

    def ticket_kommentieren(self, *args):
        raise AssertionError("Kein Kommentarversand erlaubt")


def starter(welt, monkeypatch):
    root = welt[1]
    (root / "scripts").mkdir()
    (root / "scripts/worker_prueftermin.py").write_text("# Prozessgrenze", encoding="utf-8")
    (root / "docs/worker").mkdir(parents=True)
    (root / "docs/worker/prueftermin.md").write_text(
        (ROOT / "docs/worker/prueftermin.md").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(ws, "startort_pruefen", lambda *a: None)  # Wegwerf-Werkstatt, kein echtes main.
    aus = []
    rc = ws.starten("prueftermin", root=root, main_root=root, aussen=StarterAussen(root, welt),
                    heute=HEUTE, ausgabe=aus.append)
    return rc, "\n".join(aus)


