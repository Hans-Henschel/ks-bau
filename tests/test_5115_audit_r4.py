"""#5115 E2/E4 — Tests zu den Audit-Funden Runde 4 (was tests/test_5115_beispiele.py nicht abdeckt).

Je Test steht oben, was er faengt und was nicht. Alles in einer Wegwerf-Ablage (conftest setzt KS_ABLAGE_ORDNER).
"""
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import tor_metrik  # noqa: E402
import worker_ablage  # noqa: E402
import worker_start  # noqa: E402
import worker_tafel  # noqa: E402

Z = timezone.utc


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    ordner = tmp_path / "ablage_zustand"
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(ordner))
    return ordner


def _zeilen(ablage, sql, *args):
    db = sqlite3.connect((ablage / "worker.sqlite").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        return [dict(z) for z in db.execute(sql, args)]
    finally:
        db.close()


def test_bericht_mit_schliessen_und_kennung_ordnet_dem_richtigen_schluessel_zu(ablage):
    """Faengt: die Schleifenvariable von `schliessen` ueberschreibt den Parameter `kennung`; `lauf_marke` bekommt den
    Schluessel des geschlossenen Falls statt der Start-Kennung (der Lauf wuerde spaeter als 'kind tot' gemeldet).
    Faengt nicht: das Schliessen selbst (Tests der Welle #3028)."""
    worker_ablage.start_schreiben("schlange", kennung="K1", gestartet=datetime(2026, 12, 1, 10, tzinfo=Z))
    lauf = worker_ablage.lauf_schreiben("schlange", "bericht", "ok", [], False, kennung="K1",
                                        schliessen=["fall-a", "fall-b"])
    marken = {z["kennung"]: (z["lauf_id"], z["quelle"]) for z in _zeilen(ablage, "SELECT * FROM lauf_marke")}
    assert marken == {"K1": (lauf, "ergebnis")}, marken


def test_spaetes_hand_ergebnis_ersetzt_den_vom_nachtrag_gesetzten_ausfall(ablage):
    """Faengt: `offene_hand_kennung()` findet die Hand-Marke nicht mehr, sobald der Nachtrag sie auf `ausfall_ungeprueft`
    gesetzt hat; das Ergebnis haengt dann ohne Kennung und ersetzt den Ausfall nicht. Verwechslungen: ein
    `ausfall_ungeprueft` ohne Hand-Zustand ('nachweis gestoert') und die Hand-Marke einer anderen Routine zaehlen nicht.
    Faengt nicht: den Aufruf in worker_tafel.py (Zeile 433), der nur die Kennung weiterreicht."""
    alt = datetime(2026, 12, 1, 10, tzinfo=Z)
    worker_ablage.start_schreiben("pakete", kennung="Kalt", gestartet=alt, quelle="hand")
    worker_ablage.ausfall_schreiben("Kalt", "pakete", "hand-marke, ergebnis ausgeblieben", "ausfall_ungeprueft")
    worker_ablage.start_schreiben("pakete", kennung="Kgest", gestartet=alt + timedelta(hours=1))
    worker_ablage.marke_offen_vermerken("Kgest", "ohne_sperre")
    worker_ablage.ausfall_schreiben("Kgest", "pakete", "nachweis gestoert, ergebnis ausgeblieben", "ausfall_ungeprueft")
    worker_ablage.start_schreiben("andere", kennung="Kfremd", gestartet=alt + timedelta(hours=2), quelle="hand")
    worker_ablage.ausfall_schreiben("Kfremd", "andere", "hand-marke, ergebnis ausgeblieben", "ausfall_ungeprueft")
    # Plan E4 (c) seit R5: eine nachgetragene Hand-Marke gilt nur bis 24 h nach ihrem `gestartet`; `jetzt` liegt darin
    # (das Fenster selbst prueft Beispiel 15, 23/25 h).
    jetzt = alt + timedelta(hours=3)
    assert worker_ablage.offene_hand_kennung("pakete", jetzt) == "Kalt"
    ausfall = worker_ablage.lauf_id_zu_kennung("Kalt")
    ergebnis = worker_ablage.lauf_schreiben("pakete", "bericht", "ok", [], False, kennung="Kalt")
    marke = _zeilen(ablage, "SELECT lauf_id, quelle, ersetzt_lauf_id FROM lauf_marke WHERE kennung='Kalt'")[0]
    assert marke == {"lauf_id": ergebnis, "quelle": "ergebnis", "ersetzt_lauf_id": ausfall}
    assert worker_ablage.offene_hand_kennung("pakete", jetzt) is None             # ersetzt: nicht erneut gefunden


def test_nachgetragener_ausfall_eines_aelteren_starts_laesst_den_neueren_nicht_beendet_aussehen(ablage):
    """Faengt: der Ausfall von K1 traegt `beendet`=jetzt; Tafel und `_routine_laeuft_laut_tafel` sehen den laufenden
    NEUEREN Start K2 derselben Routine als beendet. Faengt nicht: einen Ausfall NACH K2 (dann ist K2 der Aeltere)."""
    k1 = datetime(2026, 11, 16, 5, 0, tzinfo=Z)
    k2 = datetime(2026, 11, 16, 6, 0, tzinfo=Z)
    worker_ablage.start_schreiben("pr-tag", kennung="K1", gestartet=k1)
    worker_ablage.start_schreiben("pr-tag", kennung="K2", gestartet=k2)
    assert worker_ablage.ausfall_schreiben("K1", "pr-tag", "kind tot", "ausfall") is not None
    plan = {"chats": {"system": {"ticket": None}}, "toleranz_min": 120, "lauf_frist_min": 240,
            "erneuern": "0 8 * * 1,3,5",
            "routinen": [{"routine": "pr-tag", "gruppe": "system", "cron": "0 5 * * *", "befehl": "x",
                          "lang": False, "seit": "2026-11-16", "aktiv": True}]}
    text = worker_tafel.lage(plan, gruppe="system", jetzt=datetime(2026, 11, 16, 8, tzinfo=ZoneInfo("Europe/Berlin")))
    assert "pr-tag · läuft · Start" in text, text
    laeuft, _ = worker_start._routine_laeuft_laut_tafel("pr-tag", jetzt=k2 + timedelta(hours=1))
    assert laeuft is True


def test_rueckfall_kind_zaehlt_die_eigene_marke_nicht_als_fremden_lauf(ablage, monkeypatch):
    """Faengt: im Rueckfall-Modus (Routinen-Sperre gestoert) lehnt das abgekoppelte Kind sich wegen der vom Eltern-Weg
    geschriebenen eigenen Marke selbst ab. Gegenprobe: eine FREMDE junge Marke derselben Routine lehnt weiter ab.
    Faengt nicht: die Altlauf-Wache und die Markensperren-Probe von E2 (Beispiele 5a/5b)."""
    jetzt = datetime.now(Z)
    worker_ablage.start_schreiben("runner", kennung="Keigen", gestartet=jetzt - timedelta(minutes=1))
    monkeypatch.setattr(worker_start, "_lauf_sperre", lambda routine: (None, tor_metrik.SPERRE_GESTOERT))
    monkeypatch.setenv(worker_start.KENNUNG_ENV, "Keigen")
    monkeypatch.setenv(worker_start.MARKE_STEHT_ENV, "1")
    ausgabe = []
    gelaufen = []
    rc = worker_start._echt_start("runner", lambda: gelaufen.append(1) or 0, ausgabe=lambda *a, **k: ausgabe.append(a),
                                  mit_einlass=False)
    assert rc == 0 and gelaufen == [1], ausgabe
    # fremde Marke einer anderen Kennung: Rueckfall lehnt weiter ab
    worker_ablage.start_schreiben("runner", kennung="Kfremd", gestartet=jetzt - timedelta(minutes=2))
    assert worker_start._routine_laeuft_laut_tafel("runner", eigene_kennung="Keigen")[0] is True
    assert worker_start._routine_laeuft_laut_tafel("runner", eigene_kennung="Kfremd")[0] is True   # Keigen zaehlt dann


def test_abgelehnter_doppelstart_verdraengt_keinen_echten_lauf_in_der_lage(ablage):
    """Faengt: ein Eintrag mit Quelle `abgelehnt` (juengeres `gestartet`) wird in `lage_lesen()` als jüngster Lauf der
    Routine gewaehlt und verdraengt den echten Lauf. Faengt nicht: `fruehere_fehler()` (dort bleibt der Eintrag, wie
    vorher, als Fehlerzeile sichtbar)."""
    echt = worker_ablage.lauf_schreiben("pakete", "bericht", "ok", [], False,
                                        gestartet=datetime(2026, 12, 20, 10, tzinfo=Z))
    worker_ablage.start_schreiben("pakete", kennung="Kab", gestartet=datetime(2026, 12, 20, 11, tzinfo=Z))
    ab = worker_ablage.ausfall_schreiben("Kab", "pakete", "abgelehnt: routine belegt", "abgelehnt")
    assert ab is not None and ab != echt
    assert [l["id"] for l in worker_ablage.lage_lesen()["laeufe"]] == [echt]


def test_lage_und_fruehere_fehler_waehlen_je_routine_den_juengsten_nicht_ueberholten_lauf(ablage):
    """Faengt: die umgebaute Fenster-Abfrage weicht von der Auswahl 'juengstes gestartet, bei Gleichstand hoechste id,
    ohne ueberholte/abgelehnte' ab (Gleichstand, mehrere Routinen). Faengt nicht: die Laufzeit (kein Zeit-Tor)."""
    t = datetime(2026, 12, 20, 10, tzinfo=Z)
    a1 = worker_ablage.lauf_schreiben("r1", "fehler", "alt", [], False, gestartet=t)
    a2 = worker_ablage.lauf_schreiben("r1", "bericht", "neu", [], False, gestartet=t + timedelta(hours=1))
    b1 = worker_ablage.lauf_schreiben("r2", "bericht", "x", [], False, gestartet=t)
    b2 = worker_ablage.lauf_schreiben("r2", "fehler", "y", [], False, gestartet=t)          # Gleichstand: hoechste id
    assert [l["id"] for l in worker_ablage.lage_lesen()["laeufe"]] == [a2, b2]
    fehler = worker_ablage.fruehere_fehler(t - timedelta(days=1))
    assert [(f["routine"], f["body"]) for f in fehler] == [("r1", "alt")]
    assert b1 and a1
