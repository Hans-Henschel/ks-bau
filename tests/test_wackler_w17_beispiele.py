# -*- coding: utf-8 -*-
"""Beispiel-Tests Welle W17 (SYS-WACKLER-01, #2670): Routine "wackler" uebersteht einzelne GitHub-Serverfehler.

Herkunft: BAUPLAN_SYS-WACKLER-01.md (docs/vorhaben/bau-system/2670-sys-wackler-01/), Ebene A, W17, acht abgenommene
Beispiele (Sitzung, Protokoll 7751689030); Ebene B W17 und F13 (tenacity 9.1.4, Retrying, einspritzbarer Schlaf).
Geschrieben VOR dem Bau, unabhaengig vom Produkt-Bauer.

Gerüst: Fake-gh aus tests/test_worker_wackler.py (Welt, gleicher_baum, StarterFake); hier erweitert um eine Antwort-Folge
je Pfad (`folge`: erst Fehler, dann Erfolg) und gezaehlte Aufrufe. Der Plan laesst den Namen der Schlaf-Einspritzung offen:
darum wird jede Pause ueber die oeffentliche Wirkung aufgezeichnet (`time.sleep` und, falls vorhanden,
`worker_wackler.schlafen` sind ersetzt), nie ueber erfundene interne Namen. Keine echte Wartezeit, kein Netz; einzige
Ausnahme ist `test_beispiel_6_echtlauf_misst_die_verstrichene_pause` (ein Lauf, 5 s).

Heute rot (gefangener Fehler: 5xx beim Lesen bricht die Routine sofort ab, keine Wiederholung, keine Log-Luecke):
Beispiele 1, 2, 5 (zweiter Versuch), 6, 7, 8. Heute gruen (Absicherung, muss gruen bleiben): 3 (404/410), 4 (401/403,
Netzfehler ohne Status), die "hart bleibt"-Teile von 5 und 6 (Aufrufzahl 1 bei 501/505).
"""
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))
sys.path.insert(0, str(_REPO / "tests"))

import worker_ablage as wa  # noqa: E402
import worker_start as ws  # noqa: E402
import worker_wackler as ww  # noqa: E402
from _worker_ablage import texte  # noqa: E402
from test_worker_wackler import (  # noqa: E402
    JETZT, LAEUFE_PFAD, T1, StarterFake, Welt, gleicher_baum, starte)

PAUSE_S = 5
ROT_JOB_101 = 101 * 10000 + 2002            # Testlauf-Job des roten Laufs 101 (gleicher_baum liefert dieselbe Id)
GRUEN_STUFE_102 = 102 * 10000 + 2001        # Stufe-Log des gruenen Laufs 102


class Folgewelt(Welt):
    """Welt mit Antwort-Folge: `folge[pfad]` = Liste von Fehlern, die der Reihe nach geworfen werden, danach Erfolg.
    `fehler[pfad]` (aus Welt) bleibt der Dauerfehler. Alle Aufrufe stehen vor dem Werfen in `aufrufe`."""

    def __init__(self):
        super().__init__()
        self.folge = {}

    def _pfad(self, args):
        pfad, roh = super()._pfad(args)
        schlange = self.folge.get(roh)
        if schlange:
            raise schlange.pop(0)
        return pfad, roh

    def zahl(self, roh):
        return sum(1 for a in self.aufrufe if a.split("?")[0] == roh)

    def zahl_zip(self):
        return sum(1 for a in self.aufrufe if a.endswith("/zip"))


def logpfad(job):
    return "actions/jobs/%d/logs" % job


def fehler(status, text=None):
    return ww.GhFehler(status, text or "gh: HTTP %d" % status)


@pytest.fixture
def pausen(monkeypatch):
    """Zeichnet jede angeforderte Pause auf, ohne zu schlafen."""
    liste = []

    def aufzeichnen(sekunden):
        liste.append(sekunden)
    monkeypatch.setattr(time, "sleep", aufzeichnen)
    if hasattr(ww, "schlafen"):
        monkeypatch.setattr(ww, "schlafen", aufzeichnen)
    return liste


def auswerten(welt, fortschritt=None, gedaechtnis=None):
    return ww.auswerten(7, JETZT, welt.gh, welt.gh_bin, fortschritt=fortschritt, gedaechtnis=gedaechtnis)


def lauf_main(welt, capsys, *argv):
    rc = ww.main(list(argv) or ["--json"], gh=welt.gh, gh_bin=welt.gh_bin, jetzt=JETZT)
    aus = capsys.readouterr()
    return rc, aus.out, aus.err


@pytest.fixture
def ort(tmp_path):
    main = tmp_path / "Bau_System"
    (main / ".git").mkdir(parents=True)
    (main / "scripts").mkdir()
    for n in ("worker_start.py", "worker_wackler.py"):
        (main / "scripts" / n).write_text("# x", encoding="utf-8")
    (main / "docs" / "worker").mkdir(parents=True)
    (main / "docs" / "worker" / "wackler.md").write_text(
        # V7 (Nachtrag Luecke 6 U1 #5029): wackler.md ist hier Eingabe-Text; Kopie unter tests/fixtures statt docs/worker (Papier).
        (Path(__file__).resolve().parent / "fixtures" / "worker_wackler" / "wackler.md").read_text(encoding="utf-8"), encoding="utf-8")
    return main


# --- Beispiel 1 ---------------------------------------------------------------------------------
def test_beispiel_1_log_502_dann_erfolg_wird_nach_pause_erneut_gelesen(pausen):
    """Faengt: kein zweiter Versuch, keine Pause, Auswertung bricht beim ersten 502 ab. Fängt nicht: reale 5-s-Dauer."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.folge[logpfad(job)] = [fehler(502)]
    meldungen = []
    b = auswerten(w, fortschritt=meldungen.append)
    assert w.zahl(logpfad(job)) == 2 and pausen == [PAUSE_S]
    assert [m["detail"] for m in b["melden"]] == [T1] and b["melden"][0]["laeufe"] == [101]
    assert b["uebersprungen"] == [] and b["warnungen"] == [] and b["eingeschraenkt"] == []     # ohne Luecke
    text = "\n".join(meldungen)
    assert "502" in text and str(job) in text                  # der Zwischenfehler samt Stelle wird genannt


def test_beispiel_1_main_nennt_zwischenfehler_auf_stderr_und_haelt_stdout_sauber(pausen, capsys):
    """Fängt: Zwischenfehler nur im Kopf, nicht sichtbar; JSON-stdout verunreinigt. Fängt nicht: Wortlaut der Meldung."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.folge[logpfad(job)] = [fehler(502)]
    rc, out, err = lauf_main(w, capsys)
    assert rc == 0 and pausen == [PAUSE_S]
    assert json.loads(out)["melden"][0]["detail"] == T1       # stdout bleibt genau ein JSON-Objekt
    assert "502" in err and str(job) in err


# --- Beispiel 2 ---------------------------------------------------------------------------------
def welt_mit_luecke():
    """Lauf 101 (Log dauernd 502) und ein anderer, vollstaendig belegter Fall (Lauf 201/202)."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.fehler[logpfad(job)] = fehler(502)
    gleicher_baum(w, rot=201, gruen=202, baum="T2x")
    return w, job


def test_beispiel_2_log_502_zweimal_wird_eigene_luecke_und_anderer_fall_bleibt(pausen):
    """Fängt: Abbruch statt Fortsetzung; Luecke als "Aufbewahrung abgelaufen" (log-unlesbar) getarnt; andere Faelle fehlen."""
    w, job = welt_mit_luecke()
    b = auswerten(w)
    assert w.zahl(logpfad(job)) == 2 and pausen == [PAUSE_S]
    assert [m["laeufe"] for m in b["melden"]] == [[201]] and b["melden"][0]["detail"] == T1
    luecken = [e for e in b["uebersprungen"] if e["nr"] == 101]
    assert [e["grund"] for e in luecken] == ["log-serverfehler"]
    e = luecken[0]
    assert "502" in e["detail"] and "Serverfehler nach Wiederholung" in e["detail"] and "Aufbewahrung" not in e["detail"]
    assert e["lauf_url"] == "https://x/runs/101"
    assert b["zaehlung"]["log_serverfehler"] == 1 and b["zaehlung"]["log_unlesbar"] == 0
    assert b["eingeschraenkt"] and any("101" in x["grund"] for x in b["eingeschraenkt"])
    assert any("502" in x["text"] and "101" in x["text"] for x in b["warnungen"])
    klar = ww.klartext(b)
    assert "Serverfehler nach Wiederholung" in klar and "502" in klar and "Aufbewahrung abgelaufen" not in klar


def test_beispiel_2_kommentar_nennt_fehlenden_job_mit_lauf_link_status_und_grund(pausen, ort):
    """Fängt: Starter/Kommentar kuerzt oder verschweigt die Pflichtwarnung (echter Konsumenten-Pfad), Abbruch statt Meldung."""
    w, job = welt_mit_luecke()
    fake = StarterFake(ort, w)
    rc, chat = starte(ort, fake)
    assert rc == 0
    assert len(fake.ticket_kommentare) == 1, fake.ticket_kommentare
    nr, text = fake.ticket_kommentare[0]
    assert nr == "4565"
    assert "101" in text and "https://x/runs/101" in text and "502" in text
    assert "Serverfehler nach Wiederholung" in text and "Aufbewahrung" not in text


def test_beispiel_2_ohne_neue_faelle_kein_kommentar_aber_luecke_sichtbar(pausen, ort):
    """Fängt: Luecke ohne neuen Fall verschwindet still (nur lokal/Chat muss sie tragen); Kommentar ohne Anlass."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.fehler[logpfad(job)] = fehler(502)
    fake = StarterFake(ort, w)
    rc, chat = starte(ort, fake)
    assert rc == 0 and fake.ticket_kommentare == []
    sichtbar = chat + "\n".join(texte(fake))
    assert "Serverfehler nach Wiederholung" in sichtbar and "502" in sichtbar


# --- Beispiel 3 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("status", [404, 410])
def test_beispiel_3_404_410_bleibt_aufbewahrung_ein_aufruf_keine_pause(status, pausen):
    """Fängt: Wiederholung oder Serverfehler-Luecke bei 404/410. Fängt nicht: Wortlaut der Aufbewahrungs-Meldung."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.fehler[logpfad(job)] = fehler(status)
    b = auswerten(w)
    assert w.zahl(logpfad(job)) == 1 and pausen == []
    assert [(e["nr"], e["grund"]) for e in b["uebersprungen"]] == [(101, "log-unlesbar")]
    assert "Aufbewahrung" in b["uebersprungen"][0]["detail"]
    assert b["zaehlung"]["log_unlesbar"] == 1 and b["zaehlung"].get("log_serverfehler", 0) == 0
    assert not any(e["grund"] == "log-serverfehler" for e in b["uebersprungen"])


def test_beispiel_3_erst_502_dann_404_ist_aufbewahrung_ohne_dritten_versuch(pausen):
    """Fängt: 404 nach 502 wird als Serverfehler-Luecke gemeldet oder nochmals gelesen (Plan Entscheid (d))."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.folge[logpfad(job)] = [fehler(502), fehler(404)]
    b = auswerten(w)
    assert w.zahl(logpfad(job)) == 2 and pausen == [PAUSE_S]
    assert [e["grund"] for e in b["uebersprungen"]] == ["log-unlesbar"]


# --- Beispiel 4 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("status", [401, 403])
def test_beispiel_4_401_403_bricht_ohne_wiederholung_und_pause_ab(status, pausen, capsys):
    """Fängt: Wiederholung oder Umdeutung von Auth-Fehlern zur Luecke. Fängt nicht: Starter-Pfad (siehe naechster Test)."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.fehler[logpfad(job)] = fehler(status)
    with pytest.raises(ww.WacklerFehler):
        auswerten(w)
    assert w.zahl(logpfad(job)) == 1 and pausen == []
    rc, out, err = lauf_main(w, capsys)
    assert rc == 1 and out == "" and "ABBRUCH" in err and pausen == []


def test_beispiel_4_starter_legt_bei_401_keinen_fall_ab_und_kommentiert_nicht(pausen, ort):
    """Fängt: neue Fall-Ablage/Kommentar nach hartem Auth-Fehler. Fängt nicht: andere Fehlerstatus."""
    w, job = welt_mit_luecke()
    w.fehler[logpfad(job)] = fehler(401)
    fake = StarterFake(ort, w)
    rc, chat = starte(ort, fake)
    assert rc != 0 and fake.ticket_kommentare == [] and pausen == []
    assert wa.lage_lesen()["faelle"] == []


def test_beispiel_4_502_dann_401_endet_hart_nach_genau_zwei_versuchen(pausen):
    """Fängt: erster 502 bricht sofort ab (kein zweiter Versuch) oder 401 wird als Luecke verschluckt."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.folge[logpfad(job)] = [fehler(502), fehler(401)]
    with pytest.raises(ww.WacklerFehler, match="401"):
        auswerten(w)
    assert w.zahl(logpfad(job)) == 2 and pausen == [PAUSE_S]


def test_beispiel_4_netzfehler_ohne_status_wird_nicht_wiederholt_noch_zur_luecke(pausen):
    """Fängt: Wiederholung/Luecke bei Fehler ohne erkennbaren Status (Timeout, gh fehlt). Fängt nicht: Text-Heuristik."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.fehler[logpfad(job)] = ww.GhFehler(None, "`gh api` ohne Antwort nach 60 s")
    with pytest.raises(ww.WacklerFehler):
        auswerten(w)
    assert w.zahl(logpfad(job)) == 1 and pausen == []


# --- Beispiel 5 ---------------------------------------------------------------------------------
def test_beispiel_5_laeufe_liste_502_dann_erfolg_geht_weiter(pausen):
    """Fängt: Abbruch bei erstem 502 der Laeufe-Liste. Fängt nicht: Wiederholung ueber alle Scheiben."""
    w = Folgewelt()
    gleicher_baum(w)
    w.folge[LAEUFE_PFAD] = [fehler(502)]
    b = auswerten(w)
    assert pausen == [PAUSE_S] and [m["detail"] for m in b["melden"]] == [T1]
    assert w.zahl(LAEUFE_PFAD) == 5            # 4 Scheiben zu 2 Tagen im 7-Tage-Fenster, eine davon doppelt gelesen


def test_beispiel_5_commit_baum_502_dann_erfolg_geht_weiter(pausen):
    """Fängt: Abbruch beim ersten 502 eines Commit-Baums (Feldfall vom 8.12.)."""
    w = Folgewelt()
    gleicher_baum(w)
    w.folge["git/commits/aaa101"] = [fehler(502)]
    b = auswerten(w)
    assert w.zahl("git/commits/aaa101") == 2 and pausen == [PAUSE_S]
    assert [m["detail"] for m in b["melden"]] == [T1]


def test_beispiel_5_laeufe_liste_dauerfehler_endet_laut_ohne_fall_ablage(pausen, capsys):
    """Fängt: Teilbericht aus halben Daten oder mehr als zwei Versuche. Fängt nicht: Starter-Ablage (Beispiel 4)."""
    w = Folgewelt()
    gleicher_baum(w)
    w.fehler[LAEUFE_PFAD] = fehler(502)
    rc, out, err = lauf_main(w, capsys)
    assert rc == 1 and out == "" and "ABBRUCH" in err
    assert w.zahl(LAEUFE_PFAD) == 2 and pausen == [PAUSE_S]


def test_beispiel_5_commit_baum_dauerfehler_endet_laut(pausen, capsys):
    w = Folgewelt()
    gleicher_baum(w)
    w.fehler["git/commits/aaa101"] = fehler(502)
    rc, out, err = lauf_main(w, capsys)
    assert rc == 1 and out == "" and "ABBRUCH" in err
    assert w.zahl("git/commits/aaa101") == 2 and pausen == [PAUSE_S]


@pytest.mark.parametrize("stelle", ["jobliste", "annotationen", "zip"])
def test_beispiel_5_grunddaten_bleiben_nach_erschoepfter_wiederholung_harte_fehler(stelle, pausen, capsys):
    """Fängt: Job-Liste/Annotationen/Prüfbericht-Download werden bei Dauerfehler zur stillen Luecke statt Abbruch,
    oder nicht (genau einmal) wiederholt."""
    w = Folgewelt()
    job = gleicher_baum(w)
    if stelle == "jobliste":
        pfad = "actions/runs/101/attempts/1/jobs"
        w.fehler[pfad] = fehler(502)
    elif stelle == "annotationen":
        pfad = "check-runs/%d/annotations" % job
        w.fehler[pfad] = fehler(502)
    else:
        for n in range(1, 6):
            w.fehler["actions/artifacts/%d/zip" % (1020 + n)] = fehler(502)
    rc, out, err = lauf_main(w, capsys)
    assert rc == 1 and out == "" and "ABBRUCH" in err
    assert (w.zahl_zip() if stelle == "zip" else w.zahl(pfad)) == 2 and pausen == [PAUSE_S]


def test_beispiel_5_vergleichsstand_bleibt_ausdruecklich_unbekannt(pausen):
    """Fängt: gh-Fehler beim compare-Aufruf wird Abbruch oder Gruen. Absicherung (heute gruen), bleibt nach dem Bau."""
    w = Folgewelt()
    w.fehler["compare/fix1...ccc"] = fehler(502)
    ged = {"laeufe": [{"lauf_id": 900, "versuch": 1, "head_sha": "ccc", "baum": "bc", "zeit": "2026-11-12T08:00:00Z",
                       "ergebnis": "failure", "art": "test", "eintraege": [], "tests": [T1], "roh": {}}],
           "tests": [{"test": T1, "lauf_id": 900, "versuch": 1, "ergebnis": "rot", "quelle": "log", "einziger": True}],
           "fixes": [{"test": T1, "fix_zeit": "2026-11-11T00:00:00Z", "fix_commit": "fix1", "gesetzt": "x"}],
           "abschluesse": []}
    b = auswerten(w, gedaechtnis=ged)
    n = b["nachmessung"][0]
    assert n["nicht_zugeordnet"] == [900] and n["stand"] != "bestaetigt" and n["gruen"] == 0


# --- Beispiel 6 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_beispiel_6_genau_zwei_versuche_und_eine_pause_von_5_sekunden(status, pausen):
    """Fängt: falsche Versuchszahl, falsche/mehrfache Pause, Retry-Menge ohne 500/503/504."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.folge[logpfad(job)] = [fehler(status)]
    b = auswerten(w)
    assert w.zahl(logpfad(job)) == 2 and pausen == [PAUSE_S]
    assert [m["detail"] for m in b["melden"]] == [T1]


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_beispiel_6_dauerfehler_bleibt_bei_zwei_versuchen_und_einer_pause(status, pausen):
    """Fängt: Wiederholung bis Gruen (mehr als zwei Versuche) oder zweite Pause."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.fehler[logpfad(job)] = fehler(status)
    b = auswerten(w)
    assert w.zahl(logpfad(job)) == 2 and pausen == [PAUSE_S]
    assert [e["grund"] for e in b["uebersprungen"]] == ["log-serverfehler"]


@pytest.mark.parametrize("status", [501, 505, 400, 418, 429])
def test_beispiel_6_andere_statuscodes_ohne_pause_und_zweiten_versuch(status, pausen):
    """Fängt: pauschale Wiederholung aller 5xx/4xx. Absicherung fuer 501/505 (heute gruen)."""
    w = Folgewelt()
    job = gleicher_baum(w)
    w.fehler[logpfad(job)] = fehler(status)
    with pytest.raises(ww.WacklerFehler):
        auswerten(w)
    assert w.zahl(logpfad(job)) == 1 and pausen == []


def test_beispiel_6_sofortiger_erfolg_ohne_pause_mit_einem_versuch(pausen):
    """Absicherung (heute gruen): Erfolgsweg ohne zusaetzlichen Aufruf und ohne Pause."""
    w = Folgewelt()
    job = gleicher_baum(w)
    auswerten(w)
    assert w.zahl(logpfad(job)) == 1 and pausen == []


def test_beispiel_6_binaerweg_gh_bin_502_dann_erfolg_nach_5_sekunden_daten_unveraendert(pausen):
    """Fängt: Artefakt-Download (gh_bin) ohne Wiederholung; veraenderte Bytes nach dem zweiten Versuch."""
    basis = Folgewelt()
    gleicher_baum(basis)
    soll = auswerten(basis)
    w = Folgewelt()
    gleicher_baum(w)
    w.folge["actions/artifacts/1021/zip"] = [fehler(502)]
    b = auswerten(w)
    assert w.zahl("actions/artifacts/1021/zip") == 2 and pausen == [PAUSE_S]
    assert b["melden"] == soll["melden"] and b["beobachtungen"] == soll["beobachtungen"]


def test_beispiel_6_echtlauf_misst_die_verstrichene_pause():
    """EINZIGER Test mit echter Pause (ein Lauf, 5 s, Rechnerlast: nur Warten). Misst die Zeit zwischen erstem und
    zweitem Aufruf getrennt von der Netzzeit (Fake: 0). 5 s sind ein Schaetzwert aus dem Bestand, kein Heilungsbeweis.
    Fängt: Pause fehlt (0 s) oder wird nicht wirklich geschlafen. Untergrenze 4,9 s wegen Timer-Aufloesung."""
    w = Folgewelt()
    job = gleicher_baum(w)
    stempel = []
    gh_fake = w.gh

    def gh(*args):
        if args[1].endswith(logpfad(job)):
            stempel.append(time.monotonic())
        return gh_fake(*args)
    w.folge[logpfad(job)] = [fehler(502)]
    ww.auswerten(7, JETZT, gh, w.gh_bin)
    assert len(stempel) == 2
    assert 4.9 <= stempel[1] - stempel[0] < 30        # Obergrenze nur Schutz gegen Haenger, keine Erwartung


# --- Beispiel 7 ---------------------------------------------------------------------------------
def welt_stufe_luecke():
    """Gegenprobe ohne JUnit braucht das Stufe-Log des gruenen Laufs 102: das ist dauerhaft 502. Dazu ein unabhaengiges,
    voll lesbares Paar 201/202."""
    w = Folgewelt()
    gleicher_baum(w, junit=None)
    w.artefakte[102] = json.dumps({"artifacts": []})            # kein JUnit-Artefakt: Gegenprobe geht ueber das Stufe-Log
    w.fehler[logpfad(GRUEN_STUFE_102)] = fehler(502)
    gleicher_baum(w, rot=201, gruen=202, baum="T2x")
    return w


def export(b):
    return {"laeufe": b["beobachtungen"]["laeufe"], "tests": b["beobachtungen"]["tests"], "fixes": [], "abschluesse": []}


def test_beispiel_7_gegenprobe_ohne_log_gibt_kein_unbelegtes_urteil_und_eigene_luecke(pausen):
    """Fängt: fehlendes Stufe-Log fuehrt zu Abbruch, zu "verdacht"/Gruen oder wird als Aufbewahrung gemeldet."""
    b = auswerten(welt_stufe_luecke())
    assert [m["laeufe"] for m in b["melden"]] == [[201]]                       # kein Urteil fuer Lauf 101
    assert not any(e["grund"] in ("verdacht", "unbestaetigt") and e["nr"] == 101 for e in b["uebersprungen"])
    luecken = [e for e in b["uebersprungen"] if e["grund"] == "log-serverfehler"]
    assert luecken and all("502" in e["detail"] and "Aufbewahrung" not in e["detail"] for e in luecken)
    assert b["zaehlung"]["log_serverfehler"] >= 1 and b["zaehlung"]["log_unlesbar"] == 0
    assert b["eingeschraenkt"] and b["warnungen"]


def test_beispiel_7_luecke_wird_nicht_als_bekannt_exportiert_und_im_naechsten_lauf_erneut_gelesen(pausen):
    """Fängt: dauerhafte Speicherung der vorlaeufigen Luecke (Known-Shortcut); Doppelzaehlung lesbarer Jobs (201).
    Zwei echte Auswertungsaufrufe mit exportiertem Gedaechtnis."""
    w1 = welt_stufe_luecke()
    b1 = auswerten(w1)
    ids = {(z["lauf_id"], z["versuch"]) for z in b1["beobachtungen"]["laeufe"]}
    assert (101, 1) not in ids and (102, 1) not in ids          # Quell- und abhaengiger roter Versuch bleiben frei
    assert (201, 1) in ids and (202, 1) in ids                  # lesbare Versuche werden gespeichert
    assert not any(t["lauf_id"] == 101 for t in b1["beobachtungen"]["tests"])
    # Folgelauf: Log lesbar, JUnit von 102 vorhanden
    w2 = Folgewelt()
    gleicher_baum(w2)
    gleicher_baum(w2, rot=201, gruen=202, baum="T2x")
    b2 = auswerten(w2, gedaechtnis=export(b1))
    assert w2.zahl(logpfad(ROT_JOB_101)) >= 1                    # Versuch wurde neu gelesen
    assert [m["detail"] for m in b2["melden"]] == [T1]
    assert b2["melden"][0]["laeufe"] == [101, 201] and b2["melden"][0]["haeufigkeit"] == 2
    assert not any(e["grund"] == "log-serverfehler" for e in b2["uebersprungen"])


def test_beispiel_7_versandfehler_bleibt_laut_und_speichert_neue_faelle_nicht_als_bekannt(pausen, ort):
    """Fängt: Versand wird nach Luecken-Lauf nie versucht (Abbruch davor) oder Fall gilt trotz Fehler als bekannt."""
    versuche = []

    class VersandFake(StarterFake):
        def ticket_kommentieren(self, nr, text):
            versuche.append(text)
            raise ws.WorkerFehler("gh issue comment fehlgeschlagen: HTTP 502")

    w, _ = welt_mit_luecke()
    fake = VersandFake(ort, w)
    rc, chat = starte(ort, fake)
    assert len(versuche) == 1                                    # Versand wurde mit dem Luecken-Bericht versucht
    assert rc != 0 and "FEHLER" in chat and "HTTP 502" in chat
    assert wa.lage_lesen()["faelle"] == []                       # kein neuer Fall als bekannt gespeichert


# --- Beispiel 8 ---------------------------------------------------------------------------------
def _modul_ohne_tenacity(monkeypatch):
    """Frische Kopie von worker_wackler mit gesperrtem tenacity (sys.modules['tenacity'] = None). Bricht schon der Import
    unkontrolliert, ist das ein Fehler gegen den Plan (laute Meldung mit Exit 1 vor Auswertung verlangt)."""
    monkeypatch.setitem(sys.modules, "tenacity", None)
    spec = importlib.util.spec_from_file_location("worker_wackler_ohne_tenacity", _REPO / "scripts" / "worker_wackler.py")
    modul = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(modul)
    except ImportError as exc:
        pytest.fail("Import ohne tenacity bricht unkontrolliert ab statt laut zu melden (Plan F13): %r" % exc)
    return modul


def test_beispiel_8_fehlendes_tenacity_endet_laut_mit_installationshinweis_ohne_gh_aufruf(monkeypatch, capsys, pausen):
    """Fängt: stiller Ersatzweg (Lauf ohne Wiederholung, Exit 0) bei fehlendem Paket. Fängt nicht: reale pip-Umgebung."""
    modul = _modul_ohne_tenacity(monkeypatch)
    w = Folgewelt()
    gleicher_baum(w)
    rc = modul.main(["--json"], gh=w.gh, gh_bin=w.gh_bin, jetzt=JETZT)
    aus = capsys.readouterr()
    assert rc == 1 and aus.out == ""
    assert "ABBRUCH: tenacity nicht installiert. Installation: python -m pip install -r requirements-worker.txt" in aus.err
    assert w.aufrufe == [] and pausen == []


def test_beispiel_8_starter_legt_ohne_tenacity_keinen_fall_an(monkeypatch, ort, pausen):
    """Fängt: Starter-Pfad legt trotz fehlendem Baustein Faelle an oder kommentiert. Fängt nicht: echten Prozess-Start."""
    modul = _modul_ohne_tenacity(monkeypatch)
    w, _ = welt_mit_luecke()
    fake = StarterFake(ort, w)

    def festes_skript(skript_pfad, nur_pruefen, gedaechtnis=None):
        import contextlib
        import io
        aus, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(err):
            rc = modul.main(["--json"], gh=w.gh, gh_bin=w.gh_bin, jetzt=JETZT)
        if rc != 0:
            raise ws.WorkerFehler("festes Skript endete mit Exit %d: %s" % (rc, err.getvalue().strip()[-400:]))
        return json.loads(aus.getvalue())
    fake.festes_skript = festes_skript
    rc, chat = starte(ort, fake)
    assert rc != 0 and "tenacity nicht installiert" in chat
    assert w.aufrufe == [] and fake.ticket_kommentare == [] and wa.lage_lesen()["faelle"] == []
