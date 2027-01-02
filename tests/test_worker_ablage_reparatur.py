"""Eigene Tests zu E2 (#5115): was tests/test_5115_beispiele.py nicht abdeckt.

Alles in einer Wegwerf-Ablage (conftest setzt KS_ABLAGE_ORDNER auf tmp_path); nie die echte Ablage.
"""
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

import ablage_zustand  # noqa: E402
import worker_ablage  # noqa: E402
import worker_ablage_reparatur as rep  # noqa: E402

LECK = "2026-12-01T09:00:00+00:00"


@pytest.fixture(autouse=True)
def _wegwerf_werkstatt(tmp_path, monkeypatch):
    # ks-bau enthaelt kein Worker-Papier: nur die benoetigten Zeitplan-Daten,
    # echter zeitplan_pfad()/JSON-Leseweg statt Zugriff auf die echte Werkstatt.
    werkstatt = tmp_path / "werkstatt"
    daten = werkstatt / "docs/worker/zeitplan.json"
    daten.parent.mkdir(parents=True)
    # 240 min: bisheriger Zeitplan-Wert (kalter-stern/docs/worker/zeitplan.json:5),
    # keine neue/erhoehte Wartezeit; bestimmt nur das Alter vorhandener Marken.
    daten.write_text(json.dumps({"zeitzone": "Europe/Berlin", "lauf_frist_min": 240, "routinen": [
        {"routine": name} for name in ("newsfeed", "pakete", "langfuse-sicherung", "go-nachpruefung")
    ]}), encoding="utf-8")
    monkeypatch.setenv("REPO_ROOT", str(werkstatt))


def _zeile(id, body, datum="2026-12-10", routine="andere"):
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("INSERT INTO laeufe(id,routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body) "
                   "VALUES(?,?,?,?,?,'bericht',0,'ohne',0,?)", (id, routine, datum, LECK, LECK, body))


def _marke(routine, kennung, stunde):
    worker_ablage.start_schreiben(routine, kennung=kennung,
                                  gestartet=datetime(2026, 12, 10, stunde, 0, tzinfo=timezone.utc))


def _lauf(argv):
    zeilen = []
    rc = rep.main(argv, ausgabe=zeilen.append)
    return rc, "\n".join(zeilen)


def _alle(sql, *args):
    db = sqlite3.connect(Path(ablage_zustand.pfad("worker.sqlite")).as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        return [dict(z) for z in db.execute(sql, args)]
    finally:
        db.close()


def test_routine_erkennen_praefix_fehler_und_inhalt():
    bekannt = {"newsfeed", "langfuse-sicherung", "go-nachpruefung"}
    assert rep.routine_erkennen("newsfeed · Lauf 2026-12-01 · ok", bekannt) == "newsfeed"
    assert rep.routine_erkennen("FEHLER · newsfeed · Exit 1", bekannt) == "newsfeed"
    assert rep.routine_erkennen("Sicherung fertig: X (3 MB)", bekannt) == "langfuse-sicherung"
    assert rep.routine_erkennen("Gegencheck 3 von 4", bekannt) == "go-nachpruefung"
    assert rep.routine_erkennen("FEHLER · erfunden · Exit 1", bekannt) is None      # Fehler-Praefix: nur bekannte Routinen
    assert rep.routine_erkennen("Handeintrag", bekannt) is None


def test_routine_erkennen_echte_gegencheck_zeilen_mit_kleinem_praefix():
    """Faengt: das Inhalts-Muster erkennt den echten Zeilenanfang `[gegencheck:<cli>:<modell>…` (ids 100, 1020;
    Erzeuger: `gegencheck.py` praefix="[gegencheck:%s:%s]") nicht (kleines g). Die ids 73 und 133 beginnen NICHT so,
    sie deckt der naechste Test ab. Faengt nicht: ob die echte Ablage weitere Formen enthaelt (ungemessen; der
    Trockenlauf zeigt die Zahl); ein Praefix einer bekannten Routine geht vor."""
    bekannt = {"newsfeed", "go-nachpruefung"}
    for body in ("[gegencheck:pi:commandcode/deepseek/deepseek-v4.1-…",
                 "[gegencheck:pi:commandcode/deepseek/deepseek-v4.1-pro] Urteil GO\nText",
                 "  [gegencheck:codex:gpt-5] x"):
        assert rep.routine_erkennen(body, bekannt) == "go-nachpruefung", body
    assert rep.routine_erkennen("newsfeed · Lauf 2026-12-01 · [gegencheck:pi:x] y", bekannt) == "newsfeed"
    assert rep.routine_erkennen("Notiz zu [gegencheck:pi:x] mitten im Text", bekannt) is None


def test_routine_erkennen_echte_nachpruefung_zeilen_ids_73_133():
    """Faengt: die Body-Formen der ids 73 und 133 (beginnen nicht mit `[gegencheck:`) bleiben unerkannt. Faengt nicht:
    weitere, ungemessene Formen der echten Ablage (der Trockenlauf zeigt die Zahl)."""
    bekannt = {"newsfeed", "go-nachpruefung"}
    for body in ("Fall 54e69c729c79/0: Nachpruefer=commandcode/z-ai/glm-5.3-flash; BELEG-Zeilen=0\n"
                 "go_nachpruefung=unentscheidbar geschrieben: Pruefung 54e69c729c79, Platz 0",
                 "go_nachpruefung=unentscheidbar geschrieben: Pruefung bd327fe30889, Platz 0\n"
                 "Fall bd327fe30889/0: Nachpruefer=commandcode/z-ai/glm-5.3-flash; BELEG-Zeilen=1"):
        assert rep.routine_erkennen(body, bekannt) == "go-nachpruefung", body


def test_routine_erkennen_lauf_praefix_stillgelegte_routine_und_weiter_unbekannt():
    """Faengt: `aufraeumen · Lauf …` (ids 1, 18, 31; nicht in `bekannt`) bleibt unerkannt; Handeintrag und
    eskalation-HINWEIS werden faelschlich einer Routine zugeordnet. Faengt nicht: andere Praefix-Formen."""
    bekannt = {"newsfeed", "go-nachpruefung"}
    assert rep.routine_erkennen("aufraeumen · Lauf 2026-11-18 · vorheriger Lauf keiner · Modell x", bekannt) == "aufraeumen"
    assert rep.routine_erkennen("Handeintrag ohne Berichtstext", bekannt) is None
    assert rep.routine_erkennen("[eskalation] HINWEIS (Modell-Bericht, 3 Zeilen)", bekannt) is None


def test_ungleich_viele_marken_und_zeilen_sind_geschaetzt_und_die_letzte_marke_wird_alt():
    _zeile(1, "newsfeed · Lauf 2026-12-10 · ok")
    _marke("newsfeed", "ka", 6)
    _marke("newsfeed", "kb", 7)
    rc, text = _lauf(["--ausfuehren"])
    assert rc == 0, text
    zeile = _alle("SELECT routine, gestartet, beendet FROM laeufe WHERE id=1")[0]
    assert zeile["routine"] == "newsfeed" and zeile["beendet"] == zeile["gestartet"]
    assert _alle("SELECT quelle FROM reparatur_5115 WHERE id=1")[0]["quelle"].startswith("geschaetzt:")
    assert _alle("SELECT lauf_id, quelle FROM lauf_marke WHERE kennung='ka'")[0]["quelle"] == "zuordnung:e2:geschaetzt"
    kb = _alle("SELECT l.body, m.quelle FROM lauf_marke m JOIN laeufe l ON l.id=m.lauf_id WHERE m.kennung='kb'")[0]
    assert kb["quelle"] == "alt:e2" and kb["body"].endswith(" · zuordnung geschaetzt"), kb


def test_zweiter_ausfuehren_lauf_und_zurueck_ohne_stand_brechen_ab_ohne_aenderung():
    _zeile(1, "newsfeed · Lauf 2026-12-10 · ok")
    rc, text = _lauf(["--zurueck"])
    assert rc == rep.EXIT_ABBRUCH, text                                   # nichts zurueckzunehmen
    assert _lauf(["--ausfuehren"])[0] == 0
    kopien = sorted(Path(ablage_zustand.ordner()).glob("worker.sqlite.vor-5115-*"))
    rc, text = _lauf(["--ausfuehren"])
    assert rc == rep.EXIT_ABBRUCH, text
    assert sorted(Path(ablage_zustand.ordner()).glob("worker.sqlite.vor-5115-*")) == kopien


def test_zurueck_belaesst_zuordnungen_als_spur_mit_quelle_zurueckgenommen():
    _zeile(1, "newsfeed · Lauf 2026-12-10 · ok")
    _marke("newsfeed", "ka", 6)
    _marke("pakete", "kx", 6)                                             # ohne Zeile: bekommt die Alt-Zeile
    assert _lauf(["--ausfuehren"])[0] == 0
    zeilen_vorher = len(_alle("SELECT id FROM laeufe"))
    assert _lauf(["--zurueck"])[0] == 0
    assert len(_alle("SELECT id FROM laeufe")) == zeilen_vorher            # keine Zeile geloescht
    quellen = {z["kennung"]: z["quelle"] for z in _alle("SELECT kennung, quelle FROM lauf_marke")}
    assert quellen == {"ka": "zuordnung:e2:zurueckgenommen", "kx": "alt:e2:zurueckgenommen"}
    assert _alle("SELECT routine FROM laeufe WHERE id=1")[0]["routine"] == "andere"
    assert _lauf(["--zurueck"])[0] == rep.EXIT_ABBRUCH                    # Stand ist jetzt zurueckgenommen


# --- R5-Umbau: Wache, gehaltene Marken, Zuordnungs-Fenster ------------------------------------------------------------

def _gestoert(name, praefix):
    """Gestoerte Sperre nachgestellt: an Stelle der Sperrdatei steht ein Ordner (Oeffnen scheitert, `gestoert`)."""
    ordner = Path(ablage_zustand.ordner()) / worker_ablage.SPERREN_ORDNER
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / ("%s_%s.lock" % (praefix, name))).mkdir()


def _stand_der_ablage():
    quelle = Path(ablage_zustand.pfad("worker.sqlite"))
    return quelle.read_bytes(), sorted(p.name for p in quelle.parent.glob("worker.sqlite.vor-5115-*"))


def test_trockenlauf_meldet_gestoerte_routinen_sperre_als_hinweis_ohne_abbruch_und_ohne_aenderung():
    """Faengt: der Trockenlauf verschweigt, dass `--ausfuehren` wegen einer aktiven oder gestoerten Routinen-Sperre
    abbraeche, oder bricht selbst ab. Faengt nicht: das Abbrechen von `--ausfuehren` (Beispiel 5b, Test darunter)."""
    _zeile(1, "newsfeed · Lauf 2026-12-10 · ok")
    _gestoert("newsfeed", "ks_worker_lauf")
    vorher = _stand_der_ablage()
    rc, text = _lauf([])
    assert rc == 0, text
    assert "Hinweis: Lauf newsfeed aktiv, später erneut" in text, text
    assert _stand_der_ablage() == vorher


def test_gestoerte_routinen_sperre_bricht_ausfuehren_und_zurueck_laut_ab_nichts_geaendert(capsys):
    """Faengt: eine GESTOERTE (nicht gehaltene) Routinen-Sperre laesst die Altlauf-Wache durch (ein Rueckfall-Lauf waere
    nicht auszuschliessen). Faengt nicht: eine von einem Prozess gehaltene Sperre (Beispiel 5b, echter Halter)."""
    _zeile(1, "newsfeed · Lauf 2026-12-10 · ok")
    _gestoert("newsfeed", "ks_worker_lauf")
    vorher = _stand_der_ablage()
    rc, text = _lauf(["--ausfuehren"])
    assert rc == rep.EXIT_ABBRUCH, text
    assert "Lauf newsfeed aktiv, später erneut" in capsys.readouterr().err
    assert _stand_der_ablage() == vorher
    assert _lauf(["--zurueck"])[0] == rep.EXIT_ABBRUCH
    assert _stand_der_ablage() == vorher


def test_marke_mit_gestoerter_markensperre_bekommt_keine_alt_zeile():
    """Faengt: eine alte Marke, deren Markensperre sich nicht proben laesst, bekommt die Alt-Zeile (ein lebender Lauf
    waere nicht auszuschliessen). Faengt nicht: die Marke mit gehaltener Sperre (Beispiel 5b/19)."""
    _zeile(1, "newsfeed · Lauf 2026-12-10 · ok")
    _marke("pakete", "kgest", 6)
    _gestoert("kgest", "ks_worker_marke")
    rc, text = _lauf(["--ausfuehren"])
    assert rc == 0, text
    assert _alle("SELECT * FROM lauf_marke WHERE kennung='kgest'") == []
    assert _alle("SELECT id FROM laeufe WHERE body LIKE '%Marke kgest%'") == []


def test_zuordnungs_fenster_endet_fuenf_sekunden_nach_gestartet():
    """Faengt: das Fenster fuer die Zuordnung sauberer Bestandszeilen endet bei `gestartet` (Marke knapp danach bleibt frei)
    oder reicht ueber `gestartet + 5 s` hinaus. Faengt nicht: die Zuordnung ueber 67 min zurueck (Beispiel 21)."""
    from datetime import timedelta
    t1, t2 = datetime(2026, 12, 10, 3, tzinfo=timezone.utc), datetime(2026, 12, 10, 4, tzinfo=timezone.utc)
    for i, t in ((2000, t1), (2001, t2)):
        with worker_ablage._verbindung(schreiben=True) as db:
            db.execute("INSERT INTO laeufe(id,routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body) "
                       "VALUES(?,?,?,?,?,'bericht',0,'ohne',0,'pakete · Lauf')",
                       (i, "pakete", "2026-12-10", worker_ablage.utc_text(t), worker_ablage.utc_text(t)))
    worker_ablage.start_schreiben("pakete", kennung="knah", gestartet=t1 + timedelta(seconds=4, milliseconds=900))
    worker_ablage.start_schreiben("pakete", kennung="kfern", gestartet=t2 + timedelta(seconds=5, milliseconds=100))
    with worker_ablage._verbindung() as db:
        p = rep.plan_berechnen(db, rep._zeitplan(), 240)
    zugeordnet = {z["kennung"]: (z["lauf_id"], z["quelle"]) for z in p["zuordnungen"]}
    assert zugeordnet == {"knah": (2000, "zuordnung:e2:spanne")}, zugeordnet
    assert [a["kennung"] for a in p["alt"]] == ["kfern"]
