"""BOT-T4 Beispiele 8/9: echte Wegwerf-Ablage, feste lokale Uhr.

Abhängigkeiten: worker_tafel.lage/main, worker_ablage.lauf_schreiben und
ablage_zustand.pfad (einzige ersetzte Systemgrenze). Produktionsänderungen: leer.
V5: Lastprobe folgt vor der Landung; dieser Test-Schreiber-Lauf ist bewusst rot.
"""
from datetime import datetime
import json
from zoneinfo import ZoneInfo

import pytest
import worker_ablage as wa
import worker_tafel as wt


ZONE = ZoneInfo("Europe/Berlin")
JETZT = datetime(2026, 11, 16, 8, tzinfo=ZONE)
REST_RISIKO = (
    "Rest-Risiko: Ist der Chat geschlossen, feuert nichts; "
    "die Lage wird erst beim Öffnen sichtbar."
)


@pytest.fixture(autouse=True)
def wegwerf_ablage(tmp_path, monkeypatch):
    # Auch ohne die Repo-conftest ist jeder SQLite-Zugriff umgelenkt.
    monkeypatch.setattr(wa.ablage_zustand, "pfad", lambda name: tmp_path / name)


@pytest.fixture
def plan():
    return {
        "chats": {"system": {"ticket": 123}, "newsfeed": {"ticket": 124}},
        "zeitzone": "Europe/Berlin",
        "toleranz_min": 120,
        "lauf_frist_min": 240,
        "erneuern": "0 8 * * 1,3,5",
        "routinen": [
            {"routine": name, "gruppe": "system", "cron": "0 5 * * *",
             "befehl": "python starter.py " + name, "lang": False,
             "seit": "2026-11-15", "aktiv": True}
            for name in ("deadcode", "pakete")
        ],
    }


def schreibe(routine, zeit, *, art="bericht", text="Text", faelle=()):
    return wa.lauf_schreiben(
        routine, art, text, faelle, bool(faelle) or art == "fehler",
        gestartet=zeit, beendet=zeit, exit_code=int(art == "fehler"),
    )


def datei(tmp_path, plan):
    ziel = tmp_path / "zeitplan.json"
    ziel.write_text(json.dumps(plan), encoding="utf-8")
    return ziel


@pytest.mark.parametrize("weg", ["funktion", "cli"])
def test_beispiel_8_kurz_zaehlt_fremde_faelle(plan, tmp_path, capsys, weg):
    """Ersetzt test_beispiel_8_kurz_zaehlt_faelle (#3028): fremde Routinen behalten die Zählzeile, Fall-Zeilen nur für runner/schlange."""
    faelle = [{"kennung": "fall-%03d" % n, "text": "Bitte ansehen %03d" % n}
              for n in range(210)]
    schreibe("deadcode", "2026-11-16T05:00:00Z", faelle=faelle)
    # 08:00 lokal ist nach Soll 05:00 plus 120 Minuten Toleranz.
    assert len(wa.lage_lesen()["faelle"]) == 210
    ausfall = "pakete · noch nie gelaufen · fällig 2026-11-16 05:00"
    assert "AUSGEBLIEBEN\n" + ausfall in wt.lage(plan, jetzt=JETZT)
    if weg == "funktion":
        text = wt.lage(plan, jetzt=JETZT, kurz=True)
    else:
        assert wt.main(["lage", "--kurz"], zeitplan=datei(tmp_path, plan), jetzt=JETZT) == 0
        text = capsys.readouterr().out.rstrip("\n")
    assert text.splitlines() == [
        "HANDLUNGSBEDARF",
        "deadcode · 210 offene Fälle · Liste: worker_tafel.py lage",
        "AUSGEBLIEBEN", ausfall, REST_RISIKO,
    ]


def test_beispiel_9_frueherer_fehler_nach_bericht(plan):
    schreibe("pakete", "2026-11-16T05:00:00Z", art="fehler", text="Paketquelle nicht erreichbar")
    schreibe("pakete", "2026-11-16T06:00:00Z")
    zeilen = wt.lage(plan, jetzt=JETZT, kurz=True).splitlines()
    assert zeilen.count(
        "pakete · FRÜHERER FEHLER · Lauf 2026-11-16 06:00 · Paketquelle nicht erreichbar"
        " · jüngster Lauf: bericht 2026-11-16 07:00"
    ) == 1
    assert not any(z.startswith("pakete · FEHLER ·") for z in zeilen)
    assert not any(z.startswith("pakete · letzter Lauf ") for z in zeilen)
    assert REST_RISIKO in zeilen


def test_beispiel_9_fehler_dann_fehler(plan):
    schreibe("pakete", "2026-11-16T05:00:00Z", art="fehler", text="Paketquelle nicht erreichbar")
    schreibe("pakete", "2026-11-16T06:00:00Z", art="fehler", text="Paketquelle weiterhin nicht erreichbar")
    zeilen = wt.lage(plan, jetzt=JETZT, kurz=True).splitlines()
    assert zeilen.count(
        "pakete · FRÜHERER FEHLER · Lauf 2026-11-16 06:00 · Paketquelle nicht erreichbar"
        " · jüngster Lauf: fehler 2026-11-16 07:00"
    ) == 1
    assert zeilen.count("pakete · FEHLER · Paketquelle weiterhin nicht erreichbar") == 1
    assert sum("FRÜHERER FEHLER" in z for z in zeilen) == 1
    assert "pakete · FEHLER · Paketquelle nicht erreichbar" not in zeilen


def test_beispiel_9_ausserhalb_fenster(plan, tmp_path, capsys):
    # Früherer Fehler ist genau 25 Stunden alt: außerhalb der Vorgabe 24.
    schreibe("pakete", "2026-11-15T06:00:00Z", art="fehler", text="Paketquelle nicht erreichbar")
    schreibe("pakete", "2026-11-16T06:00:00Z")
    text = wt.lage(plan, jetzt=JETZT, kurz=True)
    assert "FRÜHERER FEHLER" not in text
    assert "Paketquelle nicht erreichbar" not in text
    assert REST_RISIKO in text.splitlines()
    ziel = datei(tmp_path, plan)
    assert wt.main(["lage", "--kurz", "--fenster-h", "24"], zeitplan=ziel, jetzt=JETZT) == 0
    assert capsys.readouterr().out == text + "\n"
    # Größeres Fenster muss denselben gespeicherten Fehler sichtbar machen.
    erwartet = (
        "pakete · FRÜHERER FEHLER · Lauf 2026-11-15 07:00 · Paketquelle nicht erreichbar"
        " · jüngster Lauf: bericht 2026-11-16 07:00"
    )
    erweitert = wt.lage(plan, jetzt=JETZT, kurz=True, fenster_h=48)
    assert erwartet in erweitert.splitlines()
    assert wt.main(["lage", "--kurz", "--fenster-h", "48"], zeitplan=ziel, jetzt=JETZT) == 0
    assert capsys.readouterr().out == erweitert + "\n"


def test_beispiel_9_ohne_kurz_unveraendert(plan, tmp_path, capsys):
    schreibe("deadcode", "2026-11-16T05:00:00Z", faelle=[
        {"kennung": "fall-001", "text": "Bitte ansehen 001"},
        {"kennung": "fall-002", "text": "Bitte ansehen 002"},
    ])
    schreibe("pakete", "2026-11-16T05:00:00Z", art="fehler", text="Paketquelle nicht erreichbar")
    schreibe("pakete", "2026-11-16T06:00:00Z")
    erwartet = "\n".join([
        "HANDLUNGSBEDARF",
        "deadcode · kennung: fall-001 · text: Bitte ansehen 001 · seit 2026-11-16 06:00",
        "deadcode · kennung: fall-002 · text: Bitte ansehen 002 · seit 2026-11-16 06:00",
        "Fall bearbeitet? Schließen mit `python scripts/worker_tafel.py fall-erledigt ROUTINE --kennung K` "
        "oder `--nr N --grund G [--detail D]` (Werte aus der Fall-Zeile oben).",
        "deadcode · letzter Lauf 2026-11-16 06:00 · bericht · Exit 0",
        "pakete · letzter Lauf 2026-11-16 07:00 · bericht · Exit 0",
        REST_RISIKO,
    ])
    assert wt.lage(plan, jetzt=JETZT) == erwartet
    assert wt.main(["lage"], zeitplan=datei(tmp_path, plan), jetzt=JETZT) == 0
    assert capsys.readouterr().out == erwartet + "\n"
