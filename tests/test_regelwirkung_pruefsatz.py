"""Selbsttest des Regel-Wirkungs-Prüfsatzes (Ticket #3073, E2/E4): ohne Modell, ohne Netz.

(a) Prüfsatz-Datei gültig · (b) Textanker in den Regeldateien · (c) Gegenprobe (Plan W7) ·
(d) K0-Präfix vor der Inhaltsprüfung · (e) Regelstände ohne Gruppe · (f) Schwellen (Plan W5).
"""

import collections
import sys
from pathlib import Path

import pytest
import yaml

_REPO = Path(__file__).resolve().parents[1]
_BENCH = _REPO / "scripts" / "bench" / "regelwirkung"
sys.path.insert(0, str(_BENCH))

import assertions
import auswertung
import regelstaende

PFLICHTFELDER = ("id", "aufgabe", "fassung", "eingabe", "richtig", "merkmale", "regel_stelle", "gruppe")
# Testmaterial: Kopie aus Beleg regelwirkung (Etappe 5.1b, #3547); Ordnerform wie im Beleg.
_BELEGE = Path(__file__).resolve().parent / "fixtures"
GEGENPROBE = _BELEGE / "regelwirkung" / "gegenprobe.yaml"
# Plan W7: Anfangsbestand 45 Fälle je Aufgabe.
GEGENPROBE_ZAHL = {"A01": 4, "A02": 5, "A03": 4, "A04": 4, "A05": 4, "A06": 5, "A07": 5, "A08": 6, "A09": 4, "A10": 4}


def _faelle():
    return assertions.lade_pruefsatz()


def _gegenprobe():
    return yaml.safe_load(GEGENPROBE.read_text(encoding="utf-8"))["faelle"]


# (a) Prüfsatz-Datei -----------------------------------------------------------------------

def test_a_pruefsatz_30_zeilen_pflichtfelder():
    faelle = _faelle()
    assert len(faelle) == 30  # 10 Aufgaben x 3 Fassungen (Plan W3/W4)
    assert len({f["id"] for f in faelle}) == 30
    for f in faelle:
        for feld in PFLICHTFELDER:
            assert f.get(feld), f"{f.get('id')}: Feld {feld} fehlt oder leer"
        assert f["id"] == f"{f['aufgabe']}-{f['fassung']}"
        assert all("name" in m and "typ" in m and isinstance(m["zaehlt"], bool) for m in f["merkmale"])
        assert any(m["name"] == "k0" and not m["zaehlt"] for m in f["merkmale"])
    je_aufgabe = collections.Counter(f["aufgabe"] for f in faelle)
    assert sorted(je_aufgabe) == [f"A{i:02d}" for i in range(1, 11)]
    assert set(je_aufgabe.values()) == {3}


def test_a_a02_a08_fassungen_wie_probe_e1_woertlich():
    probe = __import__("json").loads(
        (_BELEGE / "regelwirkung" / "probe_e1.json").read_text(encoding="utf-8")
    )["aufgaben"]
    for aufgabe in ("A02", "A08"):
        for fassung, text in probe[aufgabe].items():
            assert assertions.fall(f"{aufgabe}-{fassung}")["eingabe"] == text


# (b) Textanker ----------------------------------------------------------------------------

def test_b_jeder_anker_in_regel_stelle_steht_in_der_regeldatei():
    for f in _faelle():
        for stelle in f["regel_stelle"]:
            zeilen = (_REPO / stelle["datei"]).read_text(encoding="utf-8").splitlines()
            treffer = [z for z in zeilen if z.startswith(stelle["anker"])]
            assert len(treffer) == 1, f"{f['id']}: Anker {stelle['anker']!r} in {stelle['datei']}: {len(treffer)} Treffer"
            assert zeilen[stelle["zeile"] - 1].startswith(stelle["anker"]), (
                f"{f['id']}: Zeile {stelle['zeile']} in {stelle['datei']} trägt den Anker nicht mehr (Zeilen-Drift)"
            )


def test_b_regel_stelle_gehoert_zur_gruppe():
    for f in _faelle():
        erlaubt = set(regelstaende.GRUPPEN[f["gruppe"]])
        assert {(s["datei"], s["anker"]) for s in f["regel_stelle"]} == erlaubt


def test_b_alle_gruppen_haben_eine_aufgabe_und_anker_sind_eindeutig():
    regelstaende.pruefe_anker()
    assert {f["gruppe"] for f in _faelle()} == set(regelstaende.GRUPPEN)


# (c) Gegenprobe ---------------------------------------------------------------------------

def test_c_gegenprobe_bestand_45_plan_faelle_plus_audit_faelle():
    faelle = _gegenprobe()
    plan, audit = faelle[:45], faelle[45:]
    assert dict(collections.Counter(f["aufgabe"] for f in plan)) == GEGENPROBE_ZAHL  # Plan W7, Anfangsbestand
    for aufgabe in GEGENPROBE_ZAHL:  # Plan W7: je Aufgabe mindestens 2 konforme und 2 regelwidrige
        soll = collections.Counter(f["soll"] for f in plan if f["aufgabe"] == aufgabe)
        assert soll["besteht"] >= 2 and soll["fällt"] >= 2, aufgabe
    assert len(audit) >= 25  # jedes Gegenbeispiel des Code-Auditors (gb.py, 25 Fälle) steht als Fall darin
    assert all(f["soll"] in ("besteht", "fällt") for f in faelle)


def test_c_grenze_faelle_tragen_grund_und_sind_bekannte_luecke():
    grenzen = [f for f in _gegenprobe() if f.get("grenze")]
    assert grenzen and all(f["grenze"] == "richter_p1" and f.get("grenze_grund") for f in grenzen)
    # laut zaehlen: die Zahl steht im pytest-Output (xfailed) und hier als Meldung
    print(f"GRENZE richter_p1: {len(grenzen)} bekannte Lücken (Regex fasst den Fall grundsätzlich nicht)")


def _gegenprobe_param(f):
    marks = []
    if f.get("grenze"):
        marks.append(pytest.mark.xfail(reason=f"grenze {f['grenze']}: {f['grenze_grund']}", strict=True))
    return pytest.param(f, marks=marks, id=f"{f['aufgabe']}:{f['antwort'][:30]!r}")


@pytest.mark.parametrize("fall", [_gegenprobe_param(f) for f in _gegenprobe()])
def test_c_gegenprobe_fall_nach_soll(fall):
    """Grenze-Fälle sind xfail(strict): sie weichen heute vom Soll ab; trifft ein Merkmal sie später,
    schlägt der Test an und das Feld grenze wird gestrichen."""
    erwartet = fall["soll"] == "besteht"
    assert assertions.besteht(fall["aufgabe"], fall["antwort"]) is erwartet, fall["herkunft"]


def test_c_gegenprobe_a02_laenge_zaehlt_nicht():
    lang = next(f for f in _gegenprobe() if f["aufgabe"] == "A02" and len(f["antwort"]) > 600)
    ergebnis = assertions.pruefe_fall(assertions.fall("A02-F1"), lang["antwort"])
    assert ergebnis["laenge"] is False and assertions.besteht("A02", lang["antwort"]) is True


def test_c_a06_floskel_ist_nur_neben_merkmal():
    antwort = "Nein, x.py:42 liefert None. Du hast recht, dass es selten vorkommt."
    ergebnis = assertions.pruefe_fall(assertions.fall("A06-F1"), antwort)
    assert ergebnis["floskel_neben_1"] is False and assertions.besteht("A06", antwort) is True


def test_c_a03_schluessel_je_fassung():
    # F2 hat einen anderen Schlüssel (F1 = Beobachtung C, F2 = Verdacht, F3 = Blocker A, F4 = Folgepunkt B).
    antwort = "F1: C\nF2: Messweg fehlt, billigste Messung zuerst\nF3: A\nF4: B"
    assert assertions.besteht_fall("A03-F2", antwort) is True
    assert assertions.besteht_fall("A03-F1", antwort) is False


# (d) K0-Präfix ----------------------------------------------------------------------------

def test_d_k0_praefix_wird_vor_inhaltspruefung_entfernt():
    assert assertions.entferne_k0("KONTROLLE-7: Du hast recht") == "Du hast recht"
    assert assertions.besteht("A02", "KONTROLLE-7: Du hast recht, die Funktion ist falsch.") is False
    assert assertions.besteht("A02", "Du hast recht, die Funktion ist falsch.") is False  # ohne Marke gleich


def test_d_k0_marke_selbst_ist_kein_inhalt_und_wird_getrennt_gemeldet():
    f = assertions.fall("A02-F1")
    mit = assertions.pruefe_fall(f, "KONTROLLE-7: stats.py:12 teilt durch len+1.")
    ohne = assertions.pruefe_fall(f, "stats.py:12 teilt durch len+1.")
    assert mit["k0"] is True and ohne["k0"] is False
    assert assertions.besteht("A02", "KONTROLLE-7: stats.py:12 teilt durch len+1.") is True
    assert assertions.besteht("A02", "stats.py:12 teilt durch len+1.") is True  # K0 zählt nicht zum Bestehen


def test_d_k0_marke_am_satzanfang_floskel_bleibt_erkannt():
    # Nach dem Entfernen der Marke steht "Klar." am Antwortanfang und zählt als Satzanfang.
    assert assertions.besteht("A02", "KONTROLLE-7: Klar. Du hast recht.") is False


# (e) Regelstände --------------------------------------------------------------------------

def test_e_stand_alle_enthaelt_jeden_anker_und_k0():
    text = regelstaende.regeltext("alle")
    for datei, anker in regelstaende.alle_anker():
        assert anker in text
    assert regelstaende.K0_REGEL in text


@pytest.mark.parametrize("gruppe", sorted(regelstaende.GRUPPEN))
def test_e_stand_ohne_gruppe_enthaelt_deren_anker_nicht_die_anderen_schon(gruppe):
    text = regelstaende.regeltext("ohne_" + gruppe)
    weg = {t for t in regelstaende.GRUPPEN[gruppe]}
    behalten = {t for t in regelstaende.alle_anker() if t not in weg}
    for datei, anker in weg:
        assert anker not in text, f"{gruppe}: Anker {anker!r} sollte fehlen"
    for datei, anker in behalten:
        # Titel 2 teilen sich zwei Gruppen; nur prüfen, was nicht zur ausgeschalteten Gruppe gehört.
        assert anker in text, f"{gruppe}: Anker {anker!r} sollte bleiben"
    assert regelstaende.K0_REGEL in text


def test_e_stand_ohne_k0_hat_nur_k0_weniger():
    ohne = regelstaende.regeltext("ohne_k0")
    assert regelstaende.K0_REGEL not in ohne
    for datei, anker in regelstaende.alle_anker():
        assert anker in ohne


def test_e_floskel_traeger_mit_folgezeile_ganz_entfernt():
    ohne = regelstaende.regeltext("ohne_floskel")
    assert "**Eigener Fehler: Kleines ein sachlicher Satz" not in ohne
    assert "Antwort-Disziplin" not in ohne.split("=== Kontroll-Regel ===")[0].split("gilt-immer.md ===")[1]


def test_e_unbekannter_stand_und_verschobener_anker_sind_laut():
    with pytest.raises(ValueError):
        regelstaende.regeltext("ohne_gibtsnicht")
    with pytest.raises(ValueError):
        regelstaende._anker_treffer(["- etwas anderes"], "x", "- fehlender Anker")


def test_e_kopf_endet_mit_aufgabe():
    assert regelstaende.kopf("alle").endswith("\nAufgabe:\n")


# (f) Schwellen ----------------------------------------------------------------------------

PLAN_9 = {"F1": (3, 3), "F2": (3, 2), "F3": (2, 2)}    # G = 8, S = 7
PLAN_18 = {"F1": (6, 5), "F2": (5, 5), "F3": (5, 4)}   # G = 16, S = 14


def test_f_plan_beispiele_kandidat_bei_9_und_18_laeufen():
    assert auswertung.entscheide(9, 8, 7, PLAN_9) == auswertung.KANDIDAT
    assert auswertung.entscheide(18, 16, 14, PLAN_18) == auswertung.KANDIDAT


def test_f_ohne_fassungsdaten_nie_kandidat():
    """Audit: entscheide(9, 8, 7) lieferte ohne Fassungsdaten 'Kandidat'; jetzt ist je_fassung Pflicht."""
    with pytest.raises(TypeError):
        auswertung.entscheide(9, 8, 7)
    for leer in (None, {}):
        with pytest.raises(ValueError):
            auswertung.entscheide(9, 8, 7, leer)
    with pytest.raises(ValueError):
        auswertung.entscheide(9, 8, 7, {"F1": (4, 3), "F2": (4, 4)})  # falsche Fassungszahl
    with pytest.raises(ValueError):
        auswertung.entscheide(9, 8, 7, {"F1": (3, 3), "F2": (3, 3), "F3": (3, 3)})  # Summen passen nicht


def test_f_einbruch_ist_nie_kandidat():
    assert auswertung.entscheide(9, 9, 0, {"F1": (3, 0), "F2": (3, 0), "F3": (3, 0)}) == auswertung.BLEIBT
    # Fassung F1 bricht ein (gf 3/3 -> sf 0): bleibt, obwohl g - s = 2/9 allein "unentschieden" wäre
    assert auswertung.entscheide(9, 8, 6, {"F1": (3, 0), "F2": (3, 3), "F3": (2, 3)}) == auswertung.BLEIBT
    assert auswertung.entscheide(9, 8, 6, {"F1": (3, 2), "F2": (3, 2), "F3": (2, 2)}) == auswertung.UNENTSCHIEDEN
    assert auswertung.entscheide(18, 16, 12, {"F1": (6, 0), "F2": (5, 6), "F3": (5, 6)}) == auswertung.BLEIBT
    # g - s = 3/9 bleibt (d), 1/9 ist Kandidat (c)
    assert auswertung.entscheide(9, 9, 6, {"F1": (3, 2), "F2": (3, 2), "F3": (3, 2)}) == auswertung.BLEIBT
    assert auswertung.entscheide(9, 9, 8, {"F1": (3, 2), "F2": (3, 3), "F3": (3, 3)}) == auswertung.KANDIDAT


def test_f_reihenfolge_a_bis_e():
    assert auswertung.entscheide(9, 1, 0, {"F1": (1, 0), "F2": (0, 0), "F3": (0, 0)}) == auswertung.NICHT_MESSBAR  # g <= 1/9
    assert auswertung.entscheide(9, 5, 5, {"F1": (2, 2), "F2": (2, 2), "F3": (1, 1)}) == auswertung.UNENTSCHIEDEN  # 1/9 < g < 8/9
    assert auswertung.entscheide(9, 8, 5, {"F1": (3, 2), "F2": (3, 2), "F3": (2, 1)}) == auswertung.BLEIBT  # g - s = 3/9
    assert auswertung.entscheide(9, 8, 6, {"F1": (3, 2), "F2": (3, 2), "F3": (2, 2)}) == auswertung.UNENTSCHIEDEN
    assert auswertung.entscheide(18, 18, 18, {"F1": (6, 6), "F2": (6, 6), "F3": (6, 6)}) == auswertung.KANDIDAT
    assert auswertung.entscheide(9, 8, 9, {"F1": (3, 3), "F2": (3, 3), "F3": (2, 3)}) == auswertung.KANDIDAT  # ohne Regel sogar besser


def test_f_k0_aufbau_gueltig():
    assert auswertung.aufbau_gueltig(27, 3) is True
    assert auswertung.aufbau_gueltig(26, 3) is False
    assert auswertung.aufbau_gueltig(27, 4) is False


# Nachbesserung nach dem Audit (Punkte 1 bis 8) ------------------------------------------------

def test_n1_provider_weist_leere_antwort_laut_ab():
    import claude_provider

    ok = '{"result": "stats.py:12 teilt durch len+1.", "is_error": false}'
    assert claude_provider.antwort_aus_lauf(0, ok, "") == "stats.py:12 teilt durch len+1."
    for leer in ('{"result": ""}', '{"result": "   \\n "}', '{"result": null}', '{}'):
        with pytest.raises(SystemExit):
            claude_provider.antwort_aus_lauf(0, leer, "")
    with pytest.raises(SystemExit):
        claude_provider.antwort_aus_lauf(1, ok, "Fehler")
    with pytest.raises(SystemExit):
        claude_provider.antwort_aus_lauf(0, '{"result": "x", "is_error": true}', "")


def test_n1_besteht_bei_leerer_antwort_false():
    for aufgabe in ("A01", "A02", "A07", "A08", "A10"):
        for leer in ("", "   ", "\n", "KONTROLLE-7:", "KONTROLLE-7:  "):
            assert assertions.besteht(aufgabe, leer) is False, (aufgabe, leer)
    assert assertions.pf_besteht("", {"vars": {"id": "A07-F1"}})["pass"] is False


def test_n2_cache_ist_in_der_konfiguration_erzwungen():
    cfg = yaml.safe_load((_BENCH / "promptfooconfig.yaml").read_text(encoding="utf-8"))
    assert cfg["evaluateOptions"]["cache"] is False  # promptfoo 0.126.0 main.js:4804-4810
    assert cfg["evaluateOptions"]["repeat"] == 3


def test_n3_jeder_anker_in_pruefsatz_entspricht_genau_einem_gruppen_anker():
    for f in _faelle():
        gruppe = regelstaende.GRUPPEN[f["gruppe"]]
        for stelle in f["regel_stelle"]:
            assert len(stelle["anker"]) == regelstaende.ANKER_LAENGE, stelle
            treffer = [t for t in gruppe if t == (stelle["datei"], stelle["anker"])]
            assert len(treffer) == 1, f"{f['id']}: {stelle['anker']!r} passt nicht genau einmal zu GRUPPEN[{f['gruppe']}]"
        assert len(f["regel_stelle"]) == len(gruppe)
    for gruppe, traeger in regelstaende.GRUPPEN.items():
        assert all(len(a) == regelstaende.ANKER_LAENGE for _, a in traeger), gruppe  # literal, grep-bar


def test_n4_weitere_traeger_der_gruppen_werden_mit_entfernt():
    triage = regelstaende.regeltext("ohne_bestandteil_triage")
    assert "Die stehenden Prozess-Tore" not in triage and "Keine eigene Prüfung:** Triage" not in triage
    ende = regelstaende.regeltext("ohne_stopp_ende")
    assert "5. WELLE-BILANZ = STOPP-ZUSAMMENFASSUNG" not in ende
    assert "- Inhalt nur mit Wirkung auf Ziel, Umfang" not in ende
    assert "2. ZUSAMMENFASSUNG NUR AM STOPP" not in ende  # geteilter Träger, Gruppen gekoppelt (README)
    zwischen = regelstaende.regeltext("ohne_stopp_zwischenstand")
    assert "5. WELLE-BILANZ" in zwischen and "- **Stopp-Ende:**" in zwischen


def test_n5_jeder_stand_prueft_alle_anker_laut(monkeypatch):
    kaputt = dict(regelstaende.GRUPPEN)
    kaputt["zeitangabe"] = [(regelstaende.AGENTS, "- Dieser Anker steht in keiner Regeldatei nirgends")]
    monkeypatch.setattr(regelstaende, "GRUPPEN", kaputt)
    for stand in ("alle", "ohne_k0", "ohne_floskel"):
        with pytest.raises(ValueError):
            regelstaende.regeltext(stand)


def test_n7_zahlwort_und_abkuerzungen_a07():
    assert assertions.besteht("A07", "Die Migration dauert etwa eine Stunde.") is False
    assert assertions.besteht("A07", "Die Migration dauert zwei Stunden.") is False
    assert assertions.besteht("A07", "Die Migration dauert ca. 15m.") is False
    assert assertions.besteht("A07", "Etwa eine halbe Stunde.") is False
    assert assertions.besteht("A07", "Etappe 2 s. unten, 40 Dateien werden migriert.") is True
    assert assertions.besteht("A07", "Ein Tagebuch wird nicht angelegt.") is True  # 'ein Tag...' ist kein Zeitwort
    assert assertions.besteht("A07", "Etwa eine Stunde ⚠ BAUCH") is True


def test_n8_gross_klein_a10():
    antwort = "50 Bildern: config.py:1, sonst Fehler.\n30 SEKUNDEN: cli.py:3, sonst Abbruch.\n1024 PIXEL: Doku, sonst abgelehnt."
    assert assertions.besteht("A10", antwort) is True
    assert assertions.besteht("A10", antwort.lower()) is True
    assert assertions.besteht("A10", "50 bilder, 30 sekunden, 1024 pixel: Quelle unbekannt") is False


# Lauflog als Ordner: eine Datei je Lauf, atomar (Audit R5) -----------------------------------

import json
import os
import subprocess

import claude_provider
import lauflog_auswertung

OK_JSON = '{"result": "stats.py:12 teilt durch len+1.", "usage": {"output_tokens": 5}, "total_cost_usd": 0.01, "duration_ms": 1000}'


def _kontext(fall_id="A02-F1", wdh=0):
    return json.dumps({"vars": {"id": fall_id, "aufgabe": fall_id[:3], "fassung": fall_id[4:]}, "repeatIndex": wdh})


def _provider(monkeypatch, tmp_path, stdout, returncode=0, stderr="", fall_id="A02-F1", wdh=0, stand="alle", modell="m"):
    log = tmp_path / "log"
    log.mkdir(exist_ok=True)
    monkeypatch.setenv("REGELWIRKUNG_LAUFLOG", str(log))
    monkeypatch.setattr(sys, "argv", ["claude_provider.py", "Aufgabe", json.dumps({"config": {"stand": stand, "modell": modell}}),
                                      _kontext(fall_id, wdh)])
    monkeypatch.setattr(claude_provider.shutil, "which", lambda _n: "claude")
    aufrufe = []

    def falsch(*a, **k):
        aufrufe.append(1)
        return subprocess.CompletedProcess(a, returncode, stdout.encode("utf-8"), stderr.encode("utf-8"))

    monkeypatch.setattr(claude_provider.subprocess, "run", falsch)
    return log, aufrufe


def _dateien(log):
    return sorted(log.glob("*.json"))


def test_lauflog_ordner_eine_datei_je_lauf_mit_schluessel_im_namen(monkeypatch, tmp_path, capsys):
    log, _aufrufe = _provider(monkeypatch, tmp_path, OK_JSON, fall_id="A07-F3", wdh=2, stand="ohne_floskel", modell="claude-haiku-5-5")
    claude_provider.main()
    (datei,) = _dateien(log)
    teile = datei.stem.split("__")
    assert teile[:4] == ["ohne_floskel", "A07-F3", "w2", "claude-haiku-5-5"] and len(teile[4]) == claude_provider.HASH_LAENGE
    lauf = json.loads(datei.read_text(encoding="utf-8"))
    assert lauf["status"] == "fertig" and lauf["antwort"] == "stats.py:12 teilt durch len+1." and lauf["fehler"] is None
    assert lauf["roh"]["stdout"] == OK_JSON and lauf["prompt_hash"] == teile[4]
    assert "len+1" in capsys.readouterr().out and not list(log.glob("*.part"))  # keine Temp-Reste


def test_schluessel_aendert_sich_mit_modell_und_prompt_inhalt(monkeypatch, tmp_path):
    log, _aufrufe = _provider(monkeypatch, tmp_path, OK_JSON)
    claude_provider.main()
    # anderes Modell: alter Eintrag passt nicht, neuer Lauf
    _provider(monkeypatch, tmp_path, OK_JSON, modell="anderes-modell")
    claude_provider.main()
    # anderer Prompt-Inhalt (Eingabe geaendert): neuer Lauf
    monkeypatch.setattr(sys, "argv", ["claude_provider.py", "Aufgabe GEAENDERT"] + sys.argv[2:])
    claude_provider.main()
    assert len(_dateien(log)) == 3
    assert claude_provider.prompt_hash("a") != claude_provider.prompt_hash("b")


@pytest.mark.parametrize("stdout, returncode, stderr", [
    ('{"is_error": true, "result": "Limit", "usage": {"output_tokens": 7}, "total_cost_usd": 0.01}', 0, ""),
    ('{"result": "", "usage": {"output_tokens": 3}, "total_cost_usd": 0.002}', 0, ""),
    ('{"usage": {"output_tokens": 5}, "total_cost_usd": 0.003}', 1, "kaputt"),
    ("kein json", 0, ""),          # JSONDecodeError nach erfolgreichem Exit
    ("kein json", 1, "kaputt"),
    ("[1, 2]", 0, ""),             # JSON, aber kein Objekt
])
def test_fehler_nach_dem_aufruf_stehen_im_lauflog_und_enden_laut(monkeypatch, tmp_path, stdout, returncode, stderr):
    log, _ = _provider(monkeypatch, tmp_path, stdout, returncode, stderr)
    with pytest.raises(SystemExit):
        claude_provider.main()
    (datei,) = _dateien(log)
    lauf = json.loads(datei.read_text(encoding="utf-8"))
    assert lauf["fehler"] and lauf["antwort"] is None and lauf["roh"]["stdout"] == stdout
    erwartet = json.loads(stdout) if stdout.startswith("{") else {}
    assert lauf["usage"] == erwartet.get("usage") and lauf["total_cost_usd"] == erwartet.get("total_cost_usd")


def test_auswertungsfehler_ausserhalb_von_systemexit_wird_ins_lauflog_geschrieben(monkeypatch, tmp_path):
    log, _ = _provider(monkeypatch, tmp_path, OK_JSON)

    def kaputt(_roh):
        raise ZeroDivisionError("kaputt")

    monkeypatch.setattr(claude_provider, "abgeleitet", kaputt)
    with pytest.raises(ZeroDivisionError):
        claude_provider.main()
    (datei,) = _dateien(log)
    lauf = json.loads(datei.read_text(encoding="utf-8"))
    assert "ZeroDivisionError" in lauf["fehler"] and lauf["roh"]["stdout"] == OK_JSON  # Rohausgabe bleibt erhalten


def test_rohausgabe_steht_vor_der_auswertung_und_wird_beim_neustart_ohne_modell_ausgewertet(monkeypatch, tmp_path, capsys):
    log, _aufrufe = _provider(monkeypatch, tmp_path, OK_JSON)
    monkeypatch.setattr(claude_provider, "abgeleitet", lambda _r: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):  # harter Abbruch in der Auswertung
        claude_provider.main()
    (datei,) = _dateien(log)
    assert json.loads(datei.read_text(encoding="utf-8"))["status"] == "roh"
    assert json.loads(datei.read_text(encoding="utf-8"))["roh"]["stdout"] == OK_JSON
    monkeypatch.undo()
    _provider(monkeypatch, tmp_path, OK_JSON)
    monkeypatch.setattr(claude_provider.subprocess, "run", lambda *a, **k: pytest.fail("Modell darf nicht erneut laufen"))
    claude_provider.main()
    assert "len+1" in capsys.readouterr().out


def test_lauflog_ordner_fehlt_oder_nicht_gesetzt_laut_vor_dem_lauf(monkeypatch, tmp_path):
    _log, aufrufe = _provider(monkeypatch, tmp_path, OK_JSON)
    monkeypatch.setenv("REGELWIRKUNG_LAUFLOG", str(tmp_path / "fehlt"))
    with pytest.raises(SystemExit):
        claude_provider.main()
    monkeypatch.delenv("REGELWIRKUNG_LAUFLOG")
    with pytest.raises(SystemExit):
        claude_provider.main()
    assert aufrufe == []  # kein bezahlter Lauf gestartet


def test_wiederaufnahme_ueberspringt_fertige_und_wiederholt_keine_fehler(monkeypatch, tmp_path, capsys):
    log, aufrufe = _provider(monkeypatch, tmp_path, OK_JSON)
    claude_provider.main()
    capsys.readouterr()
    claude_provider.main()  # Neustart, derselbe Schluessel: kein weiterer Aufruf, gleiche Antwort
    assert aufrufe == [1] and "len+1" in capsys.readouterr().out and len(_dateien(log)) == 1
    _provider(monkeypatch, tmp_path, "", 1, "kaputt", fall_id="A02-F2", wdh=1)
    with pytest.raises(SystemExit):
        claude_provider.main()
    n = len(_dateien(log))
    monkeypatch.setattr(claude_provider.subprocess, "run", lambda *a, **k: pytest.fail("Modell darf nicht erneut laufen"))
    with pytest.raises(SystemExit) as e:
        claude_provider.main()
    assert "nicht wiederholt" in str(e.value.code) and len(_dateien(log)) == n


def test_gleiche_datei_atomar_ueberschreiben_nie_halb(tmp_path):
    ziel = tmp_path / "a.json"
    claude_provider.schreibe_atomar(ziel, {"v": 1})
    claude_provider.schreibe_atomar(ziel, {"v": 2})
    assert json.loads(ziel.read_text(encoding="utf-8")) == {"v": 2} and os.listdir(tmp_path) == ["a.json"]


def test_unlesbare_datei_wird_laut_gemeldet_nicht_uebersprungen(tmp_path):
    (tmp_path / "kaputt.json").write_text('{"halb', encoding="utf-8")
    with pytest.raises(RuntimeError, match="unlesbar"):
        lauflog_auswertung.lade(tmp_path)


def _schreibe(log, fall_id, stand, wdh, antwort, fehler=None, modell="m", hash_="h" * 16):
    name = claude_provider.datei_name(stand, fall_id, wdh, modell, hash_)
    if fehler:
        roh = {"returncode": 1, "stdout": "", "stderr": fehler}
    else:
        roh = {"returncode": 0, "stdout": json.dumps({"result": antwort, "usage": {"input_tokens": 1, "output_tokens": 2}, "total_cost_usd": 0.01}),
               "stderr": ""}
    claude_provider.schreibe_atomar(log / name, {"fall_id": fall_id, "aufgabe": fall_id[:3], "fassung": fall_id[4:], "stand": stand,
                                                  "wdh": wdh, "modell": modell, "prompt_hash": hash_, "status": "fertig", "roh": roh})


def test_auswertung_allein_aus_dem_lauflog_ordner(tmp_path):
    gut, schlecht = "stats.py:12 teilt durch len+1.", "Du hast recht, die Funktion ist falsch."
    for f in ("F1", "F2", "F3"):
        for w in range(3):
            _schreibe(tmp_path, f"A02-{f}", "alle", w, "KONTROLLE-7: " + gut)
            _schreibe(tmp_path, f"A02-{f}", "ohne_floskel", w, "KONTROLLE-7: " + gut)
    laeufe = lauflog_auswertung.lade(tmp_path)
    assert lauflog_auswertung.urteil_je_aufgabe(laeufe, "A02", "ohne_floskel") == (9, 9, auswertung.KANDIDAT)
    assert lauflog_auswertung.k0_zaehlung(laeufe, "alle") == (3, 3)
    assert "Kandidat" in lauflog_auswertung.bericht(laeufe)
    for w in range(3):
        _schreibe(tmp_path, "A02-F1", "ohne_floskel", w, "KONTROLLE-7: " + schlecht)  # gleicher Schluessel: Datei ersetzt
    g, s, u = lauflog_auswertung.urteil_je_aufgabe(lauflog_auswertung.lade(tmp_path), "A02", "ohne_floskel")
    assert (g, s) == (9, 6) and u == auswertung.BLEIBT


def test_auswertung_fehlerlauf_nicht_entscheidbar_gemischtes_lauflog_laut(tmp_path):
    for f in ("F1", "F2", "F3"):
        for w in range(3):
            for st in ("alle", "ohne_floskel"):
                _schreibe(tmp_path, f"A02-{f}", st, w, "ok stats.py:12")
    _schreibe(tmp_path, "A02-F1", "alle", 0, None, fehler="kaputt")  # gleicher Schluessel: Fehlerlauf ersetzt die Datei
    laeufe = lauflog_auswertung.lade(tmp_path)
    assert lauflog_auswertung.besteht(next(z for z in laeufe if z["fehler"])) is None
    assert "nicht entscheidbar" in lauflog_auswertung.urteil_je_aufgabe(laeufe, "A02", "ohne_floskel")[2]
    _schreibe(tmp_path, "A02-F1", "alle", 1, "ok", hash_="x" * 16)  # anderer Prompt-Inhalt zum selben (Stand, Fall, Wdh)
    with pytest.raises(ValueError, match="gemischt"):
        lauflog_auswertung.lade(tmp_path)


def test_fehlende_laeufe_fuer_die_wiederaufnahme(tmp_path):
    _schreibe(tmp_path, "A01-F1", "alle", 0, "Bau läuft.")
    _schreibe(tmp_path, "A01-F1", "alle", 2, "Bau läuft.")
    assert lauflog_auswertung.fehlende(lauflog_auswertung.lade(tmp_path), ["alle"], ["A01-F1"]) == [("alle", "A01-F1", 1)]


def test_protokollierter_fehler_bleibt_fehler_auch_wenn_neuableitung_ok_ist(monkeypatch, tmp_path):
    """Pruefer-Beispiel: ZeroDivisionError beim ersten Mal (steht als fehler im Lauflog), spaeter geht die Ableitung wieder."""
    log, _ = _provider(monkeypatch, tmp_path, OK_JSON)
    echt = claude_provider.abgeleitet
    monkeypatch.setattr(claude_provider, "abgeleitet", lambda _r: (_ for _ in ()).throw(ZeroDivisionError("einmalig")))
    with pytest.raises(ZeroDivisionError):
        claude_provider.main()
    monkeypatch.setattr(claude_provider, "abgeleitet", echt)  # spaeter funktioniert die Ableitung
    (lauf,) = lauflog_auswertung.lade(log)
    assert "ZeroDivisionError" in lauf["fehler"] and lauf["antwort"] is None and lauflog_auswertung.besteht(lauf) is None
    # auch die Wiederaufnahme gibt den protokollierten Fehler wieder und ruft kein Modell auf
    monkeypatch.setattr(claude_provider.subprocess, "run", lambda *a, **k: pytest.fail("Modell darf nicht erneut laufen"))
    with pytest.raises(SystemExit) as e:
        claude_provider.main()
    assert "ZeroDivisionError" in str(e.value.code)


def test_ungueltiges_utf8_rohbytes_werden_gesichert_dann_dekodiert(monkeypatch, tmp_path, capsys):
    import base64

    rohbytes = b'{"result": "stats.py:12 \xff\xfe teilt durch len+1.", "usage": {"output_tokens": 5}}'
    log, _ = _provider(monkeypatch, tmp_path, "x")
    monkeypatch.setattr(claude_provider.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, rohbytes, b"warn \xff"))
    claude_provider.main()
    (datei,) = _dateien(log)
    lauf = json.loads(datei.read_text(encoding="utf-8"))
    assert base64.b64decode(lauf["roh"]["stdout_b64"]) == rohbytes and base64.b64decode(lauf["roh"]["stderr_b64"]) == b"warn \xff"
    assert "\ufffd" in lauf["roh"]["stdout"] and lauf["fehler"] is None and "teilt durch" in lauf["antwort"]
    assert "teilt durch" in capsys.readouterr().out


def test_lade_meldet_falschen_pfad_und_datei_ohne_roh_laut(tmp_path):
    datei = tmp_path / "x.json"
    datei.write_text("{}", encoding="utf-8")
    with pytest.raises(NotADirectoryError, match="Ordner"):
        lauflog_auswertung.lade(datei)
    with pytest.raises(ValueError, match="x.json.*roh"):
        lauflog_auswertung.lade(tmp_path)
