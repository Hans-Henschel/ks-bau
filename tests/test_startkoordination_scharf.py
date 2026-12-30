"""GL-2d: echter Einlass mit Wegwerf-Dateien und eingespritzter CPU/Uhr.

Keine echten Messungen oder Wartezeiten. Die Uhr-Naht laesst die normale
anfragen/_zyklus/_einlassen-Kette laufen, einschliesslich OS-Dateisperre.
"""
# Rangfolge GL-2e (#2860): Helfer Rang 2 · Landen 3 · Gegencheck 4 · Bau 5 · Tests 6; ab 80 % warten Rang 2 bis 6.
import ast
import importlib.util
import inspect
import json
import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import startkoordination as sk


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_START_DIR", str(tmp_path))
    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    monkeypatch.delenv("KS_TOR_TEXTFILE_DIR", raising=False)
    monkeypatch.delenv("RUNNER_NAME", raising=False)
    monkeypatch.delenv("KS_START_VORRANG", raising=False)
    monkeypatch.setattr(sk, "SCHWELLE", 80.0)
    # Rechnerunabhaengig: die Erwartungen unten gelten fuer den Haupt-PC (24 Kerne), GL11-E2.
    monkeypatch.setattr(sk, "KERNE_GESAMT", 24)
    monkeypatch.setattr(sk, "VORGRIFF_JE_STELLE", sk.vorgriffe_je_stelle(24))
    monkeypatch.setattr(sk, "messen", lambda: 10.0)
    zeit = [1000.0]
    pausen = []

    def schlafen(sekunden):
        pausen.append(sekunden)
        zeit[0] += sekunden

    monkeypatch.setattr(sk, "time", SimpleNamespace(time=lambda: zeit[0], sleep=schlafen))
    return tmp_path, zeit, pausen


def lesen(pfad):
    return json.loads(pfad.read_text(encoding="utf-8"))


def ereignisse(verz, ereignis="einlass"):
    zeilen = [json.loads(z) for z in (verz / "ereignisse.jsonl").read_text(encoding="utf-8").splitlines()]
    return [z for z in zeilen if z.get("ereignis", "einlass") == ereignis]


def test_t1_default_liest_schwelle_zur_laufzeit(welt, monkeypatch, capsys):
    verz, _, pausen = welt
    monkeypatch.setattr(sk, "SCHWELLE", None)
    with sk.einlass("build", "beobachtung") as t:
        assert t.grund == "beobachtung"
    monkeypatch.setattr(sk, "SCHWELLE", 80.0)
    werte = iter([85.0, 70.0])
    t = sk.anfragen("build", "scharf", messer=lambda: next(werte), zyklus=0.1)
    assert t.grund == "frei" and t.cpu == 70.0
    assert pausen == [0.1]
    assert ereignisse(verz)[-1]["warte_gruende"] == {"grenze": 1}
    ausgabe = capsys.readouterr().err
    assert "wartet auf Einlass: Platz 1" in ausgabe
    assert "85.0 %" in ausgabe and "Schwelle 80.0" in ausgabe
    sk.freigeben(t)


def test_t2_sentinel_ist_keine_importgebundene_schwelle():
    default = inspect.signature(sk.anfragen).parameters["schwelle"].default
    assert default is not None and not isinstance(default, (int, float))


@pytest.mark.parametrize("stelle", sk.RANG_JE_STELLE)
def test_gl12_unbekannt_sperrt_jeden_rang_ausser_notausgang(stelle):
    args = ([1], 1, None, 80.0, 75.0, None, 1000.0, 32.4)
    e = sk.entscheiden(*args, rang=sk.RANG_JE_STELLE[stelle])
    assert not e.einlassen and e.grund == "grenze"
    e = sk.entscheiden(*args, rang=sk.RANG_JE_STELLE[stelle], vorrang="Hans")
    assert e.einlassen and e.grund == "vorrang"
    e = sk.entscheiden([1], 1, None, None, 75.0, None, 1000.0, 32.4)
    assert e.einlassen and e.grund == "beobachtung"


@pytest.mark.parametrize("schwelle,cpu,grund,marke", [
    (80.0, 10.0, "frei", True),
    (80.0, None, "frei", True),
    (None, 10.0, "beobachtung", False),
    (None, None, "messung_unbekannt", False),
])
def test_t3_marke_nur_mit_aufgeloester_schwelle(welt, monkeypatch, schwelle, cpu, grund, marke):
    verz, zeit, _ = welt
    monkeypatch.setattr(sk, "SCHWELLE", schwelle)
    ausfall = schwelle is not None and cpu is None
    werte = iter([None, 10.0]) if ausfall else None
    t = sk.anfragen("build", "marke", messer=(lambda: next(werte)) if ausfall else (lambda: cpu))
    assert t.grund == grund
    pfad = verz / "zaehler_zusatz.json"
    assert pfad.exists() is marke
    if marke:
        assert lesen(pfad) == {"letzter_einlass_scharf": zeit[0]}
    assert ereignisse(verz)[0]["warte_gruende"] == ({"grenze": 1} if ausfall else {})
    sk.freigeben(t)


def test_t3_explizites_none_bleibt_beobachtung(welt):
    verz, _, pausen = welt
    t = sk.anfragen("landen", "explizit", schwelle=None, messer=lambda: 90.0)
    assert t.grund == "beobachtung" and not pausen
    assert not (verz / "zaehler_zusatz.json").exists()
    sk.freigeben(t)


def test_t3_kind_schreibt_keine_marke(welt):
    verz, _, pausen = welt
    eltern = sk.psutil.Process().parent()
    fremd = {"nr": 1, "stelle": "build", "set": "eltern", "zustand": "eingelassen",
             "eintritt": 1.0, "pid": eltern.pid, "start": eltern.create_time()}
    (verz / "nr_000001.json").write_text(json.dumps(fremd), encoding="ascii")
    t = sk.anfragen("cli_adapter", "kind", messer=lambda: pytest.fail("Kind misst nicht"))
    assert t.grund == "kind" and t.nr is None and not pausen
    assert not (verz / "zaehler_zusatz.json").exists()
    assert not (verz / "ereignisse.jsonl").exists()


def altleser_pruefen(z):
    """Kopie der bisherigen _zaehler_pruefen-Logik, feste alte Mengen unabhaengig vom Produkt."""
    stellen = ("cli_adapter", "build", "gegencheck", "graph_pytest", "ci", "helfer", "landen")
    gruende_alt = ("beobachtung", "frei", "messung_unbekannt", "aus", "fehler")

    def ganz(x, minimum):
        return isinstance(x, int) and not isinstance(x, bool) and minimum <= x <= 2**62

    def zahl(x):
        return (not isinstance(x, bool) and isinstance(x, (int, float))
                and -10**12 <= x <= 10**12 and math.isfinite(x))

    assert isinstance(z, dict) and ganz(z.get("naechste_nr"), 1)
    assert z.get("letzter_einlass") is None or zahl(z["letzter_einlass"])
    assert isinstance(z.get("einlass_total"), dict)
    for stelle, gruende in z["einlass_total"].items():
        assert stelle in stellen and isinstance(gruende, dict)
        for grund, anzahl in gruende.items():
            assert grund in gruende_alt and ganz(anzahl, 0)


def test_t5_t10_alte_zaehlerform_und_gruende_bleiben_gueltig(welt):
    verz, _, _ = welt
    for stelle in ("build", "cli_adapter", "gegencheck", "graph_pytest", "ci", "landen"):
        with sk.einlass(stelle, "altleser"):
            altleser_pruefen(lesen(verz / "zaehler.json"))
    assert sk.GRUENDE_EINLASS == ("beobachtung", "frei", "messung_unbekannt", "aus", "fehler")
    assert set(lesen(verz / "zaehler.json")) == {"naechste_nr", "letzter_einlass", "einlass_total"}
    assert set(lesen(verz / "zaehler_zusatz.json")) == {"letzter_einlass_scharf"}


def test_t5_unbekannter_grund_wird_erhalten_und_laut_gemeldet(welt, capsys):
    verz, _, _ = welt
    z = {"naechste_nr": 1, "letzter_einlass": None, "einlass_total": {"build": {"erfunden": 1}}}
    (verz / "zaehler.json").write_text(json.dumps(z), encoding="ascii")
    with sk.einlass("build", "vorwaerts") as t:
        assert t.grund == "frei"
    assert lesen(verz / "zaehler.json")["einlass_total"]["build"] == {"erfunden": 1, "frei": 1}
    assert "unbekannter Grund 'erfunden' bleibt erhalten" in capsys.readouterr().err
    for wert in (-1, True, "x"):
        z["einlass_total"]["build"]["erfunden"] = wert
        with pytest.raises(ValueError):
            sk._zaehler_pruefen(z)


def test_t5b_zaehlt_jeden_wartezyklus_nach_grund(welt, monkeypatch):
    verz, zeit, _ = welt
    vorderer = {"nr": 1, "stelle": "gegencheck", "set": "vorn", "zustand": "wartet",
                "eintritt": zeit[0], **sk._ident()}
    vorne_pfad = verz / "nr_000001.json"
    vorne_pfad.write_text(json.dumps(vorderer), encoding="ascii")
    (verz / "zaehler_zusatz.json").write_text(json.dumps({"letzter_einlass_scharf": zeit[0]}), encoding="ascii")

    def schlafen(sekunden):
        zeit[0] += sekunden
        vorne_pfad.unlink(missing_ok=True)

    monkeypatch.setattr(sk.time, "sleep", schlafen)
    # #6172: 70 statt 50 - bei 50 % ist mit dem lastabhaengigen Zuschlag Platz; 70 haelt den Pausen-Fall.
    werte = iter([85.0, 70.0, 70.0, 70.0, 70.0])
    t = sk.anfragen("build", "hinten", messer=lambda: next(werte))
    assert t.grund == "frei"
    assert ereignisse(verz)[0]["warte_gruende"] == {
        "nicht_vorne": 1, "grenze": 1, "einschwingen": 3}
    assert t.wartezeit == 75.0
    sk.freigeben(t)


def test_t6_status_zeigt_scharfen_modus(welt):
    assert sk.status()["modus"] == "schwelle 80.0"


def test_t7_keine_startstelle_ueberschreibt_die_schwelle():
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    funde = []
    for pfad in scripts.rglob("*.py"):
        baum = ast.parse(pfad.read_text(encoding="utf-8-sig"))
        for n in ast.walk(baum):
            if not isinstance(n, ast.Call):
                continue
            name = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else None
            if name == "einlass":
                funde.append((pfad.name, n.lineno))
                assert not any(k.arg == "schwelle" for k in n.keywords), (pfad, n.lineno)
    assert {p for p, _ in funde} >= {"build.py", "cli_adapter.py", "gegencheck.py",
                                  "graph_prototype_w_graph2.py", "ticket_sitzung.py", "testlast_erfassung.py"}


def test_t8_alte_beobachtungs_einlaesse_verlaengern_nicht_das_einschwingen(welt, monkeypatch):
    verz, zeit, pausen = welt
    alt_einlaesse = []
    echt_schlafen = sk.time.sleep

    def alter_stand(sekunden):
        echt_schlafen(sekunden)
        z = lesen(verz / "zaehler.json")
        z["letzter_einlass"] = zeit[0]
        z["einlass_total"].setdefault("ci", {})["beobachtung"] = len(alt_einlaesse) + 1
        (verz / "zaehler.json").write_text(json.dumps(z), encoding="ascii")
        alt_einlaesse.append(zeit[0])

    monkeypatch.setattr(sk.time, "sleep", alter_stand)
    # #6172: 70 statt 50 - nur in der Pausen-Zone faellt auf, wenn die alte Marke doch zaehlt.
    werte = iter([85.0, 85.0, 70.0])
    t = sk.anfragen("build", "neu", messer=lambda: next(werte), zyklus=10.0)
    assert t.grund == "frei" and t.wartezeit == 20.0
    assert pausen == [10.0, 10.0] and alt_einlaesse == [1010.0, 1020.0]
    assert ereignisse(verz)[0]["warte_gruende"] == {"grenze": 2}
    sk.freigeben(t)


def test_t9_notausgang_bei_90_prozent_laut_gezaehlt_ohne_marke(welt, monkeypatch, capsys):
    verz, _, pausen = welt
    monkeypatch.setenv("KS_START_KOORDINATION", "aus")
    monkeypatch.setattr(sk, "messen", lambda: 90.0)
    t = sk.anfragen("build", "notausgang")
    assert t.grund == "aus" and t.nr is None and not pausen
    assert "Ausschalter dieses Prozesses" in capsys.readouterr().err
    assert lesen(verz / "zaehler.json")["letzter_einlass"] is None
    assert lesen(verz / "zaehler.json")["einlass_total"] == {"build": {"aus": 1}}
    assert not (verz / "zaehler_zusatz.json").exists()
    assert ereignisse(verz)[0]["warte_gruende"] == {}


@pytest.mark.parametrize("inhalt", ["[]", "null", "{}", '{"letzter_einlass_scharf": true}',
                                    '{"letzter_einlass_scharf": NaN}'])
def test_kaputte_zusatzdatei_nimmt_lauten_fehlerweg(welt, capsys, inhalt):
    verz, _, _ = welt
    (verz / "zaehler_zusatz.json").write_text(inhalt, encoding="ascii")
    t = sk.anfragen("build", "kaputt")
    assert t.grund == "fehler" and t.nr is None
    assert "zaehler_zusatz.json" in capsys.readouterr().err
    assert not list(verz.glob("nr_*.json"))
    assert ereignisse(verz)[0]["warte_gruende"] == {}


# --- Unabhaengige Pruefung (Runde 2, Plan-Abschnitt "Test-Plan" und Fall-Tabelle der Nah-Regel) ---
# Erwartungswerte stehen hier als feste Zahlen aus dem Plan, nicht aus den Produkt-Konstanten:
# Schwelle 80,0 · Einschwingen 75 s · entscheiden() bekommt den Hub 32,4 ausdruecklich als Argument.

def _marke_setzen(verz, zeit):
    (verz / "zaehler_zusatz.json").write_text(
        json.dumps({"letzter_einlass_scharf": zeit[0]}), encoding="ascii")


@pytest.mark.parametrize("cpu,abstand,erwartet", [
    (10.0, 5.0, (True, "frei")),                   # 10 % kurz nach Einlass -> frei (weit unter der Nah-Zone)
    (50.0, 5.0, (False, "einschwingen")),          # 50 % kurz nach Einlass -> einschwingen
    (50.0, 74.9, (False, "einschwingen")),         # knapp vor 75 s -> noch einschwingen
    (50.0, 75.0, (True, "frei")),                  # 50 % nach 75 s -> frei
    (79.9, 200.0, (True, "frei")),                 # knapp unter 80 % nach Einschwingzeit -> frei
    (80.0, 200.0, (False, "grenze")),      # genau 80 % -> wartet (strikt >=)
    (95.0, 200.0, (False, "grenze")),      # >= 80 % -> grenze, auch lange nach Einlass
    (95.0, 5.0, (False, "grenze")),        # grenze geht vor einschwingen
])
def test_unabh_fall_tabelle_der_nah_regel(cpu, abstand, erwartet):
    e = sk.entscheiden([1], 1, cpu, 80.0, 75.0, 1000.0, 1000.0 + abstand, 32.4)
    assert (e.einlassen, e.grund) == erwartet


def test_unabh_fall_tabelle_ohne_marke_wartet_nie_wegen_einschwingen():
    # Ohne scharfe Marke (nur alte Beobachtungseinlaesse) gibt es nichts, wogegen eingeschwungen wird.
    e = sk.entscheiden([1], 1, 79.0, 80.0, 75.0, None, 1000.0, 32.4)
    assert (e.einlassen, e.grund) == (True, "frei")


def test_unabh_strikt_fifo_hinten_wartet_auch_bei_leerer_last():
    e = sk.entscheiden([1, 2], 2, 0.0, 80.0, 75.0, None, 1000.0, 32.4)
    assert (e.einlassen, e.grund) == (False, "nicht_vorne")
    assert sk.entscheiden([1, 2], 1, 0.0, 80.0, 75.0, None, 1000.0, 32.4).einlassen


def test_unabh_ende_zu_ende_10_prozent_kurz_nach_einlass_laesst_ein_ohne_warten(welt):
    verz, zeit, pausen = welt
    _marke_setzen(verz, zeit)
    t = sk.anfragen("build", "nah-niedrig", messer=lambda: 10.0)
    assert t.grund == "frei" and not pausen and t.wartezeit == 0.0
    assert ereignisse(verz)[0]["warte_gruende"] == {}
    sk.freigeben(t)


def test_unabh_ende_zu_ende_70_prozent_kurz_nach_einlass_wartet_dann_frei(welt):
    verz, zeit, pausen = welt
    _marke_setzen(verz, zeit)
    # #6172: 70 statt 50 - bei 50 % ist mit dem lastabhaengigen Zuschlag Platz; 70 haelt den Pausen-Fall.
    t = sk.anfragen("build", "nah-mittel", messer=lambda: 70.0, zyklus=25.0)
    assert t.grund == "frei" and t.wartezeit == 75.0 and pausen == [25.0] * 3
    assert ereignisse(verz)[0]["warte_gruende"] == {"einschwingen": 3}
    sk.freigeben(t)


def test_unabh_ende_zu_ende_ueber_schwelle_wartet_bis_last_faellt(welt):
    verz, _, pausen = welt
    werte = iter([95.0, 90.0, 80.0, 75.0])  # eigener Kern zaehlt nach GL-2 mit
    t = sk.anfragen("gegencheck", "last", messer=lambda: next(werte), zyklus=1.0)
    assert t.grund == "frei" and t.cpu == 75.0 and pausen == [1.0, 1.0, 1.0]
    assert ereignisse(verz)[0]["warte_gruende"] == {"grenze": 3}
    sk.freigeben(t)


def _marke_schreiben_scheitern_lassen(monkeypatch):
    echt = sk._atomar

    def kaputt(pfad, text, *a, **kw):
        if Path(pfad).name == "zaehler_zusatz.json":
            raise OSError("Platte voll (Test)")
        return echt(pfad, text, *a, **kw)

    monkeypatch.setattr(sk, "_atomar", kaputt)
    return echt


def test_unabh_marken_schreibfehler_zaehlt_einlass_nur_einmal(welt, monkeypatch):
    """Audit Runde 1 Einwand B: Marken-Fehler = eigene Fehler-Art, kein zweiter Einlass-Grund."""
    verz, _, _ = welt
    echt = _marke_schreiben_scheitern_lassen(monkeypatch)
    t = sk.anfragen("build", "markenfehler", messer=lambda: 10.0)
    assert t.grund == "frei" and t.nr is not None          # Start laeuft, kein Fehlerweg
    assert lesen(verz / "zaehler.json")["einlass_total"] == {"build": {"frei": 1}}  # kein "fehler"
    assert len(ereignisse(verz)) == 1 and ereignisse(verz)[0]["grund"] == "frei"
    fehler = [json.loads(x) for x in (verz / "fehler.jsonl").read_text(encoding="ascii").splitlines()]
    assert [f["art"] for f in fehler] == ["zusatz"]
    assert "zusatz" in sk.FEHLER_ARTEN
    assert sk.status()["fehler_total"]["zusatz"] == 1
    assert sk.status()["fehler_total"]["sperre_ordner"] == 0
    assert not (verz / "zaehler_zusatz.json").exists()
    sk.freigeben(t)
    # Der naechste Start findet keine Marke (= noch keine scharfe) und laeuft ohne Fehler weiter.
    monkeypatch.setattr(sk, "_atomar", echt)
    t2 = sk.anfragen("build", "danach", messer=lambda: 10.0)
    assert t2.grund == "frei"
    sk.freigeben(t2)


def test_unabh_marken_schreibfehler_ist_laut(welt, monkeypatch, capsys):
    _marke_schreiben_scheitern_lassen(monkeypatch)
    t = sk.anfragen("landen", "laut", messer=lambda: 10.0)
    err = capsys.readouterr().err
    assert "FEHLER zusatz" in err and "letzter_einlass_scharf" in err
    sk.freigeben(t)


def test_unabh_t10_jeder_einlassgrund_bleibt_in_der_alten_menge(welt, monkeypatch):
    verz, zeit, _ = welt
    alte_menge = {"beobachtung", "frei", "messung_unbekannt", "aus", "fehler"}
    gesehen = set()
    for schwelle, cpu in ((None, 10.0), (80.0, 10.0), (80.0, None), (None, None)):
        # #6172: Uhr je Runde 75 s weiter - drei frische ci buchen 62,5 Punkte und loesten sonst
        # eine Pause aus; der Test meint die Gruende, nicht die Pause.
        zeit[0] += 75
        monkeypatch.setattr(sk, "SCHWELLE", schwelle)
        ausfall = schwelle is not None and cpu is None
        werte = iter([None, 10.0]) if ausfall else None
        t = sk.anfragen("ci", "t10", messer=(lambda w=werte: next(w)) if ausfall else (lambda c=cpu: c))
        assert ereignisse(verz)[-1]["warte_gruende"] == ({"grenze": 1} if ausfall else {})
        gesehen.add(t.grund)
        sk.freigeben(t)
    monkeypatch.setenv("KS_START_KOORDINATION", "aus")
    t = sk.anfragen("ci", "t10")
    gesehen.add(t.grund)
    monkeypatch.delenv("KS_START_KOORDINATION")
    monkeypatch.setattr(sk, "SCHWELLE", 80.0)
    (verz / "zaehler_zusatz.json").write_text("[]", encoding="ascii")  # kaputt -> Fehlerweg
    t = sk.anfragen("ci", "t10")
    gesehen.add(t.grund)
    assert gesehen <= alte_menge and {"frei", "beobachtung", "aus", "fehler"} <= gesehen
    for stelle_gruende in lesen(verz / "zaehler.json")["einlass_total"].values():
        assert set(stelle_gruende) <= alte_menge


def test_unabh_t7_keine_startstelle_setzt_schwelle_ueber_anfragen_oder_zuweisung():
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    for pfad in scripts.rglob("*.py"):
        if pfad.name == "startkoordination.py":
            continue
        baum = ast.parse(pfad.read_text(encoding="utf-8-sig"))
        for n in ast.walk(baum):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "anfragen" \
                    and getattr(n.func.value, "id", "") == "startkoordination":
                assert not any(k.arg == "schwelle" for k in n.keywords), (pfad.name, n.lineno)
            if isinstance(n, (ast.Assign, ast.AugAssign)):
                ziele = n.targets if isinstance(n, ast.Assign) else [n.target]
                for z in ziele:
                    assert not (isinstance(z, ast.Attribute) and z.attr == "SCHWELLE"
                                and getattr(z.value, "id", "") == "startkoordination"), (pfad.name, n.lineno)


def test_unabh_ausgelieferte_konstanten_aus_dem_plan():
    # Ohne monkeypatch: die ausgelieferten Werte (Plan "Werte").
    assert sk.SCHWELLE == 80.0
    assert sk.EINSCHWING_SEKUNDEN == 75.0
    assert sk.ZYKLUS_SEKUNDEN == 15.0
    # #6172: neue Konstante - 2,2 Kerne Streuung bei 24 Kernen (vorher Pauschalwert).
    assert sk.EINSCHWING_HUB_PROZENT == pytest.approx(220 / 24)


def test_unabh_bsp11_ci_wartet_sichtbar(welt, monkeypatch, capsys):
    """Beispiel 11: echter Aufrufweg der Stelle ci (testlast_erfassung.ausfuehren); Messer 95 dann 20."""
    from scripts import testlast_erfassung as m
    verz, _, _ = welt
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("GITHUB_HEAD_REF", "ticket/1672-x")
    monkeypatch.setenv("RUNNER_NAME", "ks-pc")
    werte = iter([95.0])
    # testlast_erfassung importiert `startkoordination` (ohne `scripts.`): dort liegt die Instanz, die laeuft.
    ci_sk = m.startkoordination
    monkeypatch.setattr(ci_sk, "SCHWELLE", 80.0)
    monkeypatch.setattr(ci_sk, "messen", lambda: next(werte, 20.0))
    monkeypatch.setattr(ci_sk, "time", sk.time)  # gleiche eingespritzte Uhr: keine echte Wartezeit
    assert m.ausfuehren(["-c", "raise SystemExit(0)"], "ks-pc", str(verz)) == 0
    err = capsys.readouterr().err
    assert "wartet auf Einlass" in err and "grenze" in err
    letzte = ereignisse(verz)[-1]
    assert letzte["stelle"] == "ci" and letzte["grund"] == "frei"
    assert letzte["warte_gruende"].get("grenze", 0) >= 1


# GL-2a/2b, Memo T1-T18. Echte Dateisperre, Uhr/CPU nur an der Systemgrenze ersetzt.
def _rang_wartender(verz, nr, stelle):
    eigen = {"nr": nr, "stelle": stelle, "set": f"rang-{nr}", "zustand": "wartet",
             "eintritt": sk.time.time(), **sk._ident(), "rang": sk._rang(stelle),
             "vorgriff": sk._vorgriff(stelle), "vorrang": ""}
    sk._atomar(sk._nr_pfad(verz, nr), json.dumps(eigen))
    return eigen


def _rang_marken(verz, rang, zeit, marke=None):
    sk._atomar(verz / "zaehler_rang.json", json.dumps({"letzter_einlass_rang": {str(rang): zeit}}))
    sk._atomar(verz / "zaehler_zusatz.json", json.dumps({
        "letzter_einlass_scharf": zeit if marke is None else marke}))


@pytest.mark.parametrize("fall", ["last_faellt", "vorgriff_verfaellt"])
def test_rang_t1_gleichzeitig_654_pause_null(welt, fall):
    verz, zeit, _ = welt
    teilnehmer = [_rang_wartender(verz, n, s) for n, s in enumerate(
        ("graph_pytest", "build", "gegencheck"), 1)]
    regeln = {"sperre": {r: 0.0 for r in range(2, 7)}}  # T1 isoliert Rang/Last, nicht Pause.

    def zyklus(eigen, cpu):
        return sk._zyklus(verz, eigen["nr"], eigen, 80.0, 75.0, lambda: cpu, {}, regeln)

    assert zyklus(teilnehmer[0], 70)[1] == "nicht_vorne"
    assert zyklus(teilnehmer[1], 70)[1] == "nicht_vorne"
    assert zyklus(teilnehmer[2], 70).grund == "frei"
    assert zyklus(teilnehmer[1], 70).grund == "frei"
    assert zyklus(teilnehmer[0], 70)[1] == "grenze"
    if fall == "last_faellt":
        assert zyklus(teilnehmer[0], 40).grund == "frei"
    else:
        zeit[0] += 74.9
        assert zyklus(teilnehmer[0], 70)[1] == "grenze"
        zeit[0] += 0.1
        assert zyklus(teilnehmer[0], 70).grund == "frei"
    assert [z["rang"] for z in ereignisse(verz)] == [4, 5, 6]


@pytest.mark.parametrize("vorher,stelle,cpu,erwartete_pause", [
    # #6172: build 70 statt 50 - bei 50 % ist mit dem lastabhaengigen Zuschlag Platz.
    (4, "build", 70, 75), (4, "build", 40, 0),
    # #6172: ci 55 statt 50 - 50 lag genau auf der Grenze (50 + 20,8 + 9,2 = 80,0), hinge an der Rundung.
    # #6172: Faelle ohne Pause auf 70 (vorher 60 und 55) - sonst liegen sie ausserhalb der Pausen-Zone
    # und waeren auch ohne Rang-Filter und Rang-Tabelle gruen.
    (6, "build", 70, 0), (5, "ci", 55, 75),
    (4, "landen", 70, 0), (4, "gegencheck", 70, 0),
    # #6172: build nach Helfer 70 statt 55 - bei 55 % ist mit dem lastabhaengigen Zuschlag Platz.
    (2, "build", 70, 75), (2, "landen", 70, 0), (2, "helfer", 70, 0),
])
def test_rang_t1s_t11_nah_regel_je_rang(welt, vorher, stelle, cpu, erwartete_pause):
    verz, zeit, _ = welt
    _rang_marken(verz, vorher, zeit[0])
    t = sk.anfragen(stelle, "pause", messer=lambda: cpu)
    assert t.grund == "frei" and t.wartezeit == erwartete_pause
    assert ereignisse(verz)[0]["warte_gruende"] == ({"einschwingen": 5} if erwartete_pause else {})


# #6172: 70 statt 50 - haelt den Fall ohne Pause in der Pausen-Zone (70 + 8,3 + 9,2 >= 80).
@pytest.mark.parametrize("cpu,wartezeit", [(70, 0), (74, 75)])
def test_rang_t2_t2b_gegencheck_nach_testlauf(welt, cpu, wartezeit):
    verz, zeit, _ = welt
    erster = sk.anfragen("graph_pytest", "erster", messer=lambda: 10)
    zeit[0] += 10
    t = sk.anfragen("gegencheck", "zweiter", messer=lambda: cpu)
    assert t.grund == "frei" and t.wartezeit == wartezeit
    assert ereignisse(verz)[-1]["vorgriff_summe_prozentpunkte"] == pytest.approx(100 / 24 if not wartezeit else 0)
    assert (sk._nr_pfad(verz, erster.nr)).exists()  # alter lebender Halter zaehlt nicht ewig.


@pytest.mark.parametrize("cpu", [80, 90])
@pytest.mark.parametrize("stelle", ["helfer", "landen", "gegencheck", "build", "cli_adapter", "ci", "graph_pytest"])
def test_rang_t3_t3b_alle_gebremsten_an_der_grenze(welt, cpu, stelle):
    verz, _, _ = welt
    eigen = _rang_wartender(verz, 1, stelle)
    assert sk._zyklus(verz, 1, eigen, 80.0, 75.0, lambda: cpu, {}) == (1, "grenze", cpu)


@pytest.mark.parametrize("stelle", ["helfer", "landen", "gegencheck", "build", "cli_adapter", "ci", "graph_pytest"])
def test_rang_t3c_rand_mit_eigenem_vorgriff(welt, stelle):
    verz, _, _ = welt
    eigen = _rang_wartender(verz, 1, stelle)
    cpu = sk.GRENZE_PROZENT - sk._vorgriff(stelle)
    assert sk._zyklus(verz, 1, eigen, 80.0, 75.0, lambda: cpu, {})[1] == "grenze"
    assert sk._zyklus(verz, 1, eigen, 80.0, 75.0, lambda: cpu - 0.1, {}).grund == "frei"


@pytest.mark.parametrize("schwelle,cpu,grund", [
    (80, 50, "frei"), (80, None, "frei"),
    (None, 99, "beobachtung"), (None, None, "messung_unbekannt"),
])
def test_rang_t4_helfer_zaehlt_mit_marke_und_vorgriff(welt, schwelle, cpu, grund):
    verz, zeit, pausen = welt
    _rang_wartender(verz, 1, "landen")
    ausfall = schwelle is not None and cpu is None
    werte = iter([None, 10.0]) if ausfall else None
    t = sk.anfragen("helfer", "hilft", schwelle=schwelle,
                    messer=(lambda: next(werte)) if ausfall else (lambda: cpu))
    assert t.grund == grund
    assert bool(pausen) is ausfall
    assert t.wartezeit == (sk.ZYKLUS_SEKUNDEN if ausfall else 0)
    assert ereignisse(verz)[0]["warte_gruende"] == ({"grenze": 1} if ausfall else {})
    assert (verz / "zaehler_zusatz.json").exists() is (schwelle is not None)
    rang = lesen(verz / "zaehler_rang.json")
    assert rang["letzter_einlass_rang"] == ({"2": zeit[0]} if schwelle is not None else {})
    assert rang["frische_einlaesse"] == [{"zeit": zeit[0], "vorgriff": pytest.approx(70 / 24)}]
    assert lesen(verz / "zaehler.json")["einlass_total"] == {"helfer": {grund: 1}}
    assert lesen(verz / "zaehler.json")["letzter_einlass"] == zeit[0]
    z = ereignisse(verz)[0]
    assert z["rang"] == 2 and z["gebucht_prozentpunkte"] == pytest.approx(70 / 24)
    assert [(w["nr"], w["platz"]) for w in sk.status()["wartend"]] == [(1, 1)]
    sk.freigeben(t)


def test_rang_t4_helfer_bei_last_vor_landen_in_der_reihe(welt):
    verz, _, pausen = welt
    landen = _rang_wartender(verz, 1, "landen")
    helfer = _rang_wartender(verz, 2, "helfer")
    assert sk._zyklus(verz, 2, helfer, 80, 75, lambda: 85, {}) == (1, "grenze", 85)
    assert [(w["stelle"], w["rang"], w["platz"]) for w in sk.status()["wartend"]] == [
        ("helfer", 2, 1), ("landen", 3, 2)]
    assert sk._zyklus(verz, 1, landen, 80, 75, lambda: 50, {})[1] == "nicht_vorne"
    assert sk._zyklus(verz, 2, helfer, 80, 75, lambda: 50, {}).grund == "frei"
    assert sk._zyklus(verz, 1, landen, 80, 75, lambda: 50, {}).grund == "frei"
    assert [z["stelle"] for z in ereignisse(verz)] == ["helfer", "landen"] and not pausen


def test_alt_nummer_mit_buchung_bleibt_lesbar(welt):
    verz, _, _ = welt
    alt = _rang_wartender(verz, 1, "build")
    alt.update(zustand="eingelassen", buchung="burst")
    sk._atomar(sk._nr_pfad(verz, 1), json.dumps(alt))
    assert sk._eintraege(verz) == [alt]
    with sk.einlass("ci", "nach_alt", messer=lambda: 10) as t:
        assert t.grund == "frei" and t.rang == 6
    assert "buchung" not in ereignisse(verz)[0]


def test_rang_t6_vorrang_laut_gezaehlt_und_gebucht(welt, monkeypatch, capsys):
    verz, _, pausen = welt
    _rang_wartender(verz, 1, "gegencheck")
    monkeypatch.setenv("KS_START_VORRANG", "dringend")
    t = sk.anfragen("ci", "vorrang", messer=lambda: 99)
    assert t.grund == "vorrang" and not pausen
    assert "VORRANG (dringend): Stelle ci, Rang 6" in capsys.readouterr().err
    z = ereignisse(verz)[0]
    assert z["vorrang"] == "dringend"
    assert z["gebucht_prozentpunkte"] == pytest.approx(500 / 24)
    rang = lesen(verz / "zaehler_rang.json")
    assert rang["einlass_rang_total"] == {"ci": {"vorrang": 1}}
    assert rang["frische_einlaesse"] == [{"zeit": 1000, "vorgriff": pytest.approx(500 / 24)}]
    altleser_pruefen(lesen(verz / "zaehler.json"))
    assert lesen(verz / "zaehler.json")["einlass_total"] == {}


def test_rang_t6b_leerer_vorrang_laut(welt, monkeypatch, capsys):
    verz, _, pausen = welt
    monkeypatch.setenv("KS_START_VORRANG", "")
    werte = iter([99, 10])
    t = sk.anfragen("ci", "normal", messer=lambda: next(werte))
    assert t.grund == "frei" and pausen == [15]
    assert ereignisse(verz)[0]["vorrang"] is None
    err = capsys.readouterr().err
    assert "VORRANG ohne Grund ignoriert" in err


@pytest.mark.parametrize("stelle,vorrang,schwelle,grund", [
    ("ci", "dringend", 80, "vorrang"),
    ("ci", "dringend", None, "beobachtung"),
    ("helfer", "dringend", 80, "vorrang"),
    ("helfer", "dringend", None, "beobachtung"),
])
def test_rang_sofort_vor_haengender_messquelle_ohne_warteplatz(
        welt, monkeypatch, stelle, vorrang, schwelle, grund):
    """Audit R1: Mess-Verzoegerung an der Uhr-Naht, kein echter Schlaf/Thread.

    Abhaengigkeiten: anfragen/_zyklus, Nummern-Datei, Log und Zaehler; kein
    Aufrufer muss sich aendern. Schon die erste sichtbare Datei ist ein Halter.
    """
    verz, zeit, pausen = welt
    _rang_wartender(verz, 1, "gegencheck")
    if vorrang:
        monkeypatch.setenv("KS_START_VORRANG", vorrang)
    gemessen, zustaende = [], []
    schreiben = sk._zaehler_schreiben

    def verzoegerte_messung():
        gemessen.append(True)
        sk.time.sleep(75)  # Testwert: eine volle Pause, nur auf der eingespritzten Uhr.
        return 99

    def spion(v, z):
        zustaende.extend(e["zustand"] for e in sk._eintraege(v) if e["nr"] != 1)
        return schreiben(v, z)

    monkeypatch.setattr(sk, "_zaehler_schreiben", spion)
    t = sk.anfragen(stelle, "sofort", schwelle=schwelle, messer=verzoegerte_messung)
    assert t.grund == grund and t.cpu is None and t.wartezeit == 0
    assert not gemessen and not pausen and zeit[0] == 1000
    assert zustaende and set(zustaende) == {"eingelassen"}
    z = ereignisse(verz)[0]
    assert z["cpu_prozent"] is None and z["wartezeit_sekunden"] == 0
    assert z["warte_gruende"] == {} and z["eingelassen"] == z["eintritt"]
    assert [w["nr"] for w in sk.status()["wartend"]] == [1]
    sk.freigeben(t)


def test_rang_startauskunft_beschreibt_rang_grenze_und_helfer():
    from scripts import lastsicht
    auskunft = lastsicht.startauskunft(ressourcen={"zustand": "unbekannt", "werte": {}})
    text = "\n".join(lastsicht.startauskunft_zeilen(auskunft))
    assert "80 % Last nach Einlass" in text and "nach Rang und Nummer" in text
    assert "Helfer Rang 2" in text and "wer zuerst kommt" not in text


EINLASS_FELDER = {"zeit", "form", "ereignis", "nr", "stelle", "set", "rang", "modus", "grund",
                  "schatten_grund", "wartezeit_sekunden", "eintritt", "eingelassen", "cpu_prozent",
                  "gebucht_prozentpunkte", "vorgriff_summe_prozentpunkte", "vorrang", "warte_gruende"}


def test_rang_t7_beobachtung_schatten_und_vorrang_ohne_zaehlung(welt, monkeypatch):
    verz, _, pausen = welt
    t = sk.anfragen("ci", "beobachtet", schwelle=None, messer=lambda: 99)
    assert t.grund == "beobachtung" and t.wartezeit == 0 and not pausen
    z = ereignisse(verz)[0]
    assert EINLASS_FELDER <= z.keys() and z["form"] == 2 and z["schatten_grund"] == "grenze"
    monkeypatch.setenv("KS_START_VORRANG", "Hans")
    t2 = sk.anfragen("ci", "beobachtet_vorrang", schwelle=None, messer=lambda: 99)
    assert t2.grund == "beobachtung"
    assert ereignisse(verz)[-1]["vorrang"] == "Hans"
    assert lesen(verz / "zaehler_rang.json")["einlass_rang_total"] == {}
    assert not (verz / "zaehler_zusatz.json").exists()


def test_rang_t8_versions_mischung_optionale_felder(welt, monkeypatch):
    verz, _, _ = welt
    alt = _rang_wartender(verz, 1, "build")
    for feld in ("rang", "vorgriff", "vorrang"):
        del alt[feld]
    sk._atomar(sk._nr_pfad(verz, 1), json.dumps(alt))
    assert sk.status()["wartend"][0]["rang"] == 5
    monkeypatch.setenv("KS_START_VORRANG", "Hans")
    t = sk.anfragen("ci", "neu", messer=lambda: 99)
    neu = lesen(sk._nr_pfad(verz, t.nr))
    # Kopie der alten Nummern-Pruefung: optionale neue Felder werden nicht betrachtet.
    assert isinstance(neu, dict) and isinstance(neu["nr"], int) and neu["nr"] >= 1
    assert isinstance(neu["pid"], int) and 1 <= neu["pid"] <= 2**31 - 1
    assert all(isinstance(neu[k], (int, float)) for k in ("start", "eintritt"))
    assert neu["zustand"] in ("wartet", "eingelassen") and neu["stelle"] == "ci" and isinstance(neu["set"], str)
    altleser_pruefen(lesen(verz / "zaehler.json"))
    assert set(lesen(verz / "zaehler.json")) == {"naechste_nr", "letzter_einlass", "einlass_total"}
    assert set(lesen(verz / "zaehler_zusatz.json")) == {"letzter_einlass_scharf"}
    assert set(lesen(verz / "zaehler_rang.json")) == {"frische_einlaesse", "letzter_einlass_rang", "einlass_rang_total"}


def test_rang_t9_t13_tabelle_und_reserve(monkeypatch):
    # Rechnerunabhaengig: Erwartungen gelten fuer den Haupt-PC (24 Kerne); alle drei
    # kernabhaengigen Modulwerte werden hier gemeinsam auf 24 gesetzt (GL11-E2).
    monkeypatch.setattr(sk, "KERNE_GESAMT", 24)
    monkeypatch.setattr(sk, "VORGRIFF_JE_STELLE", sk.vorgriffe_je_stelle(24))
    monkeypatch.setattr(sk, "RESERVE_GRENZE_PROZENT", 100 * (24 - sk.RESERVE_KERNE) / 24)
    assert sk.RANG_JE_STELLE == {"helfer": 2, "landen": 3, "gegencheck": 4, "build": 5,
                                "cli_adapter": 5, "ci": 6, "graph_pytest": 6, "wecker": 6,
                                "engine": 5}  # GL-45: Rang 5 wie build/cli_adapter (Plan Entscheidung 1)
    assert set(sk.RANG_JE_STELLE) == set(sk.STELLEN) == set(sk.VORGRIFF_JE_STELLE)
    # GL-17B B6: neue Stelle mit eigenem Vorgriff, bestehende Werte unveraendert.
    # GL-45: engine = 6 Kerne (25,0 Punkte bei 24 Kernen), Begruendung im Quellkommentar _KERNE_JE_STELLE.
    assert sk.VORGRIFF_JE_STELLE == {s: pytest.approx((0.7 if s == "helfer" else 5 if s == "ci" else 2 if s == "wecker" else 6 if s == "engine" else 1) * 100 / 24)
                                      for s in sk.STELLEN}
    assert sk.RANG_SPERRE_SEKUNDEN == {2: 0, 3: 0, 4: 0, 5: 75, 6: 75}
    assert list(sk.RANG_SPERRE_SEKUNDEN.values()) == sorted(sk.RANG_SPERRE_SEKUNDEN.values())
    assert sk.GRENZE_PROZENT == 80 <= sk.RESERVE_GRENZE_PROZENT
    assert sk.RESERVE_GRENZE_PROZENT == pytest.approx(100 * 20 / 24)


@pytest.mark.parametrize("kerne, reserve", [(24, 100 * 20 / 24), (12, 100 * 8 / 12), (6, 100 * 2 / 6)])
def test_reserve_grenze_ist_formel_je_kernzahl(monkeypatch, kerne, reserve):
    """Die Modulwerte folgen der Kernzahl des Rechners (os.cpu_count): 12 Kerne 66,7 %, 6 Kerne
    33,3 %; die Ungleichung GRENZE <= RESERVE gilt nur am Haupt-PC (24). Das Modul wird dazu
    mit gesetzter Kernzahl neu geladen und danach mit der echten Kernzahl wiederhergestellt."""
    import importlib
    import os
    monkeypatch.delenv("KS_KERNE_GESAMT", raising=False)  # conftest setzt 24; hier gilt os.cpu_count
    monkeypatch.setattr(os, "cpu_count", lambda: kerne)
    try:
        importlib.reload(sk)
        assert sk.KERNE_GESAMT == kerne
        assert sk.RESERVE_GRENZE_PROZENT == pytest.approx(reserve)
        assert sk.VORGRIFF_JE_STELLE == sk.vorgriffe_je_stelle(kerne)
    finally:
        monkeypatch.undo()
        importlib.reload(sk)


@pytest.mark.parametrize("kerne", [6, 8, 10, 12, 24])
def test_ruhender_rechner_laesst_jede_stelle_ein(monkeypatch, kerne):
    """GL11-E2: bei Messwert 0 und leerer Reihe laesst die echte Entscheidung jede Stelle ein,
    auch bei wenig Kernen (ohne Deckel sperrte CI ab 6 Kernen: 83 %)."""
    monkeypatch.setattr(sk, "KERNE_GESAMT", kerne)
    vorgriffe = sk.vorgriffe_je_stelle(kerne)
    for stelle in sk.STELLEN:
        assert vorgriffe[stelle] <= sk.VORGRIFF_MAX_PROZENT
        e = sk.entscheiden([1], 1, 0.0, sk.GRENZE_PROZENT, 75.0, None, 1000.0, 0.0,
                           rang=sk.RANG_JE_STELLE[stelle], vorgriff=vorgriffe[stelle])
        assert e.einlassen and e.grund == "frei", (kerne, stelle)


def test_deckel_greift_nur_unter_12_5_kernen():
    assert sk.vorgriffe_je_stelle(24) == {s: pytest.approx((0.7 if s == "helfer" else 5 if s == "ci" else 2 if s == "wecker" else 6 if s == "engine" else 1) * 100 / 24)
                                          for s in sk.STELLEN}
    assert sk.vorgriffe_je_stelle(24)["ci"] == pytest.approx(20.833, abs=1e-3)
    assert 500 / 12 > sk.VORGRIFF_MAX_PROZENT  # roh 41,7 %, gedeckelt auf 40
    assert sk.vorgriffe_je_stelle(12)["ci"] == sk.VORGRIFF_MAX_PROZENT
    assert sk.vorgriffe_je_stelle(6)["ci"] == sk.VORGRIFF_MAX_PROZENT
    # 6 Kerne, Messwert 40 %: gedeckelter CI-Vorgriff sperrt wieder (40 + 40 >= 80)
    e = sk.entscheiden([1], 1, 40.0, 80.0, 75.0, None, 1000.0, 0.0, rang=6,
                       vorgriff=sk.vorgriffe_je_stelle(6)["ci"])
    assert not e.einlassen and e.grund == "grenze"


def test_kerne_lesen_systemgrenze_none(monkeypatch):
    monkeypatch.delenv("KS_KERNE_GESAMT", raising=False)
    monkeypatch.setattr(sk.os, "cpu_count", lambda: None)
    assert sk._kerne_lesen() == sk.KERNE_HAUPT_PC == 24
    monkeypatch.setattr(sk.os, "cpu_count", lambda: 12)
    assert sk._kerne_lesen() == 12


def test_rang_t10_t17_freigabe_getrennt_und_leser(welt):
    verz, zeit, _ = welt
    t = sk.anfragen("build", "lauf", messer=lambda: 10)
    zeit[0] += 12
    sk.freigeben(t)
    assert len(ereignisse(verz)) == 1
    frei = ereignisse(verz, "freigabe")
    assert len(frei) == 1 and frei[0]["nr"] == ereignisse(verz)[0]["nr"]
    assert frei[0]["laufzeit_sekunden"] == 12 > ereignisse(verz)[0]["wartezeit_sekunden"]
    assert "wartezeit_sekunden" not in frei[0] and "laufzeit_sekunden" not in ereignisse(verz)[0]
    # GL-47 (N1 Punkt 6): jede Zeile traegt zusaetzlich die Herkunftsmarke "stand"
    assert set(frei[0]) - {"runner"} == {"zeit", "form", "ereignis", "nr", "stelle", "set", "rang", "laufzeit_sekunden", "stand"}


def test_rang_t11b_mischbetrieb_juengere_alte_marke(welt):
    verz, zeit, _ = welt
    _rang_marken(verz, 3, 1000, marke=1030)
    zeit[0] = 1080
    # #6172: 70 statt 60 - bei 60 % ist mit dem lastabhaengigen Zuschlag Platz.
    t = sk.anfragen("build", "mischbetrieb", messer=lambda: 70)
    assert t.wartezeit == 30  # bei 1080 Alter 50, zwei Pruefzyklen bis Alter >=75.
    assert ereignisse(verz)[0]["warte_gruende"] == {"einschwingen": 2}


@pytest.mark.parametrize("cpu", [74, 75])
def test_rang_t16_t16b_zwei_gegenchecks_inkl_eigenem_anteil(welt, cpu):
    verz, _, _ = welt
    erster = sk.anfragen("gegencheck", "eins", messer=lambda: cpu)
    assert erster.grund == "frei" and erster.wartezeit == 0
    zweiter = sk.anfragen("gegencheck", "zwei", messer=lambda: cpu)
    assert zweiter.grund == "frei" and zweiter.wartezeit == 75
    assert ereignisse(verz)[-1]["warte_gruende"] == {"grenze": 5}
    assert ereignisse(verz)[-1]["vorgriff_summe_prozentpunkte"] == 0
    # Gegenprobe E1: ohne eigenen Anteil wuerde der zweite falsch hereinpassen.
    assert cpu + 100 / 24 < 80 < cpu + 2 * 100 / 24


def test_rang_t18_vorgriff_bleibt_nach_freigabe(welt):
    verz, zeit, _ = welt
    erster = sk.anfragen("gegencheck", "kurz", messer=lambda: 74)
    zeit[0] = 1010
    vor_freigabe = (verz / "zaehler_rang.json").read_bytes()
    sk.freigeben(erster)
    assert not sk._nr_pfad(verz, erster.nr).exists()
    assert (verz / "zaehler_rang.json").read_bytes() == vor_freigabe
    zeit[0] = 1020
    zweiter = sk.anfragen("gegencheck", "danach", messer=lambda: 74, zyklus=20)
    assert zweiter.grund == "frei" and zweiter.wartezeit == 60
    assert ereignisse(verz)[-1]["warte_gruende"] == {"grenze": 3}
    assert ereignisse(verz)[-1]["vorgriff_summe_prozentpunkte"] == 0


def test_rang_t14_status_rang_vor_nummer(welt):
    verz, _, _ = welt
    for n, stelle in enumerate(("ci", "build", "gegencheck", "landen", "build"), 1):
        _rang_wartender(verz, n, stelle)
    assert [(t["nr"], t["rang"], t["platz"]) for t in sk.status()["wartend"]] == [
        (4, 3, 1), (3, 4, 2), (2, 5, 3), (5, 5, 4), (1, 6, 5)]


def test_rang_t15_eigene_prom_datei_mischprobe(welt, monkeypatch):
    verz, _, _ = welt
    export = verz / "export"
    export.mkdir()
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(export))
    monkeypatch.setenv("KS_START_VORRANG", "Hans")
    sk.anfragen("ci", "vorrang", messer=lambda: 99)
    roh = (export / "ks_start_rang.prom").read_bytes()
    text = roh.decode("ascii")
    assert b"\r" not in roh and roh.endswith(b"\n") and "pid" not in text.lower()
    for stelle in sk.STELLEN:
        assert f'ks_start_vorrang_total{{stelle="{stelle}"}} {1 if stelle == "ci" else 0}\n' in text
    assert "ks_start_einlass_total" not in text
    assert "ks_start_rang_stand_zeitpunkt_seconds 1000.000" in text
    # #1672-Export: schreibt ausschliesslich die alte Datei und kennt die Rang-Datei nicht.
    sk._atomar(export / sk.PROM_DATEI, sk.prom_text([], lesen(verz / "zaehler.json"), 1010))
    assert (export / "ks_start_rang.prom").read_bytes() == roh
    assert "ks_start_vorrang_total" not in (export / sk.PROM_DATEI).read_text(encoding="ascii")


@pytest.mark.parametrize("inhalt", ["[]", '{"frische_einlaesse": {}}',
    '{"frische_einlaesse": [{"zeit": true, "vorgriff": 1}]}',
    '{"frische_einlaesse": [{"zeit": 1000, "vorgriff": -1}]}',
    '{"letzter_einlass_rang": {"7": 1000}}', '{"einlass_rang_total": {"ci": {"vorrang": true}}}'])
def test_rang_kaputte_datei_nimmt_lauten_fehlerweg(welt, capsys, inhalt):
    verz, _, _ = welt
    (verz / "zaehler_rang.json").write_text(inhalt, encoding="ascii")
    t = sk.anfragen("build", "kaputt", messer=lambda: 10)
    assert t.grund == "fehler" and t.nr is None
    assert "zaehler_rang.json" in capsys.readouterr().err
    assert EINLASS_FELDER <= ereignisse(verz)[0].keys()
    assert ereignisse(verz)[0]["gebucht_prozentpunkte"] == 0


def test_rang_schreibfehler_kein_doppelter_einlass(welt, monkeypatch, capsys):
    verz, _, _ = welt
    echt = sk._atomar

    def kaputt(pfad, text, *a, **kw):
        if pfad.name == "zaehler_rang.json":
            raise OSError("Platte voll (Test)")
        return echt(pfad, text, *a, **kw)

    monkeypatch.setattr(sk, "_atomar", kaputt)
    t = sk.anfragen("build", "schreibfehler", messer=lambda: 10)
    assert t.grund == "frei"
    assert lesen(verz / "zaehler.json")["einlass_total"] == {"build": {"frei": 1}}
    assert sk.status()["fehler_total"]["zusatz"] == 1
    assert "FEHLER zusatz" in capsys.readouterr().err


def test_rang_helfer_exportiert_warteplatz_und_einlass(welt, monkeypatch):
    verz, _, _ = welt
    gesehen = []
    echt = sk._exportieren

    def spion(v, eintraege, z):
        gesehen.extend(t["zustand"] for t in eintraege if t["stelle"] == "helfer")
        return echt(v, eintraege, z)

    monkeypatch.setattr(sk, "_exportieren", spion)
    werte = iter([99, 50])
    t = sk.anfragen("helfer", "wartet", messer=lambda: next(werte))
    assert t.grund == "frei" and gesehen == ["wartet", "wartet", "eingelassen"]
    assert t.wartezeit == 15
    assert ereignisse(verz)[0]["schatten_grund"] is None


@pytest.mark.parametrize("schwelle,modus", [(None, "beobachtung"), (80, "scharf")])
def test_rang_fehlerweg_loggt_aufgeloesten_modus(welt, monkeypatch, schwelle, modus):
    verz, _, _ = welt
    monkeypatch.setenv("KS_START_KOORDINATION", "aus")
    t = sk.anfragen("build", "aus", schwelle=schwelle)
    z = ereignisse(verz)[0]
    assert t.nr is None and z["nr"] is None and z["modus"] == modus
    assert EINLASS_FELDER <= z.keys() and z["gebucht_prozentpunkte"] == 0
    assert z["schatten_grund"] is None and z["vorgriff_summe_prozentpunkte"] is None
    assert z["eintritt"] == z["eingelassen"] == 1000
    sk.freigeben(t)
    assert not ereignisse(verz, "freigabe")


@pytest.mark.parametrize("feld,wert", [("rang", True), ("rang", 7), ("vorgriff", -1),
    ("vorgriff", float("nan")), ("vorrang", None)])
def test_rang_optionale_nummernfelder_streng_pruefen(welt, feld, wert):
    verz, _, _ = welt
    eigen = _rang_wartender(verz, 1, "build")
    eigen[feld] = wert
    with pytest.raises(ValueError):
        sk._eintrag_pruefen(eigen)


def test_rang_exportfehler_ist_laut_gezaehlt(welt, monkeypatch, capsys):
    verz, _, _ = welt
    export = verz / "export"
    export.mkdir()
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(export))
    echt = sk._atomar

    def kaputt(pfad, text, *a, **kw):
        if pfad.name == "ks_start_rang.prom":
            raise OSError("Export gesperrt (Test)")
        return echt(pfad, text, *a, **kw)

    monkeypatch.setattr(sk, "_atomar", kaputt)
    assert sk.anfragen("build", "export", messer=lambda: 10).grund == "frei"
    assert "FEHLER export" in capsys.readouterr().err
    assert sk.status()["fehler_total"]["export"] > 0


def test_rang_freigabe_logfehler_verhindert_freigabe_nicht(welt, monkeypatch, capsys):
    verz, _, _ = welt
    t = sk.anfragen("build", "freigabe", messer=lambda: 10)
    vorher = (verz / "zaehler_rang.json").read_bytes()

    def kaputt(*a, **kw):
        raise OSError("Log gesperrt (Test)")

    monkeypatch.setattr(sk, "_ereignis", kaputt)
    sk.freigeben(t)
    assert not sk._nr_pfad(verz, t.nr).exists()
    assert (verz / "zaehler_rang.json").read_bytes() == vorher
    assert "Freigabe-Log" in capsys.readouterr().err
    assert sk.status()["fehler_total"]["sperre_ordner"] == 1

# GL-12 (#2986): Fall Schwelle 80 + Last None ist nicht mehr messung_unbekannt: rang_t4[80-None-frei] und t3_marke[80.0-None-frei-True] ersetzen die alten IDs.


def test_kerne_lesen_umgebungsvariable_gewinnt_und_ungueltig_laut(monkeypatch):
    monkeypatch.setattr(sk.os, "cpu_count", lambda: 4)
    monkeypatch.setenv("KS_KERNE_GESAMT", "24")
    assert sk._kerne_lesen() == 24
    monkeypatch.delenv("KS_KERNE_GESAMT")
    assert sk._kerne_lesen() == 4
    for schlecht in ("0", "-3", "abc", "", "2.5"):
        monkeypatch.setenv("KS_KERNE_GESAMT", schlecht)
        with pytest.raises(ValueError):
            sk._kerne_lesen()


# --- #5324 Startbremse je Rechner: Grenze aus config/rechner.json je Rechnername ---

_ROOT = Path(__file__).resolve().parents[1]


def test_b1_hans_mini_90_andere_80():
    """Beispiele 1 und 2. Faengt: die Grenze ist eine feste Zahl (hans-mini bekaeme 80); ein Rechner ohne
    eigenes Feld oder ein unbekannter Name bekommt nicht den Grundwert 80."""
    assert sk._grenze_lesen("hans-mini") == 90.0
    for name in ("razer", "hans02", "gibt-es-nicht"):
        assert sk._grenze_lesen(name) == 80.0


def test_b3_feld_fehlt_gibt_grundwert():
    """Beispiel 3. Faengt: ein Eintrag ohne start_grenze_prozent liefert etwas anderes als 80,0."""
    rechner = {"x": {"runner_praefix": "p"}}
    assert sk._grenze_lesen("x", rechner) == 80.0


def test_b6_grossschreibung():
    """Beispiel 6. Faengt: Namensvergleich mit Gross-/Kleinschreibung."""
    assert sk._grenze_lesen("HANS-MINI") == 90.0
    assert sk._grenze_lesen("Hans-Mini") == 90.0


def test_b7_rechnername_aus_umgebung(monkeypatch):
    """Beispiel 7. Faengt: leere/Leerzeichen-Variable wird still durch den Hostnamen ersetzt; nicht
    gesetzte Variable nutzt nicht socket.gethostname()."""
    for roh in ("", "   "):
        monkeypatch.setenv("KS_RECHNER_NAME", roh)
        with pytest.raises(ValueError, match="KS_RECHNER_NAME"):
            sk._grenze_lesen()
    monkeypatch.delenv("KS_RECHNER_NAME")
    monkeypatch.setattr(sk.socket, "gethostname", lambda: "HANS-MINI")
    assert sk._grenze_lesen() == 90.0
    monkeypatch.setenv("KS_RECHNER_NAME", "razer")
    assert sk._grenze_lesen() == 80.0


def test_b_grundwert_modul_ist_80_mit_neutralem_namen():
    """Faengt: tests/conftest.py setzt keinen neutralen Namen; dann saehen Bestandstests auf einem
    ks-mini-Runner 90 statt 80."""
    assert os.environ["KS_RECHNER_NAME"] == "test-neutral"
    assert sk.GRENZE_PROZENT == 80.0 and sk.SCHWELLE == 80.0


@pytest.mark.parametrize("name, erwartet", [("hans-mini", "schwelle 90.0"), ("razer", "schwelle 80.0")])
def test_b5_status_zeigt_grenze(tmp_path, monkeypatch, name, erwartet):
    """Beispiel 5. Faengt: status zeigt die feste 80 auch auf hans-mini. Die Grenze wird beim Import
    bestimmt, darum wird das Modul im selben Prozess frisch unter eigenem Namen geladen (kein
    Kindprozess)."""
    monkeypatch.setenv("KS_RECHNER_NAME", name)
    monkeypatch.setenv("KS_START_DIR", str(tmp_path))
    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    modname = "_sk_b5_frisch"
    spec = importlib.util.spec_from_file_location(modname, _ROOT / "scripts" / "startkoordination.py")
    frisch = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, modname, frisch)  # @dataclass braucht den Eintrag; wird zurueckgesetzt
    spec.loader.exec_module(frisch)
    assert frisch.status()["modus"] == erwartet


def test_b9_einlass_zeile_traegt_grenze_prozent(welt):
    """Beispiel 9. Faengt: die Einlass-Zeile nennt die wirksame Grenze nicht (Uebergang alter Checkouts
    waere nicht messbar); Beobachtung ohne null; Feld auch in der Freigabe-Zeile; geaenderte
    LOG_FORM/CODE_STAND."""
    verz, zeit, _ = welt
    t = sk.anfragen("build", "lauf", schwelle=90.0, messer=lambda: 10)
    zeit[0] += 1
    sk.freigeben(t)
    t2 = sk.anfragen("build", "lauf2", schwelle=None, messer=lambda: 10)
    sk.freigeben(t2)
    ein = ereignisse(verz)
    assert [z["grenze_prozent"] for z in ein] == [90.0, None]
    assert all("grenze_prozent" in z for z in ein)
    assert all("grenze_prozent" not in z for z in ereignisse(verz, "freigabe"))
    assert sk.LOG_FORM == 2 and sk.CODE_STAND == "gl47"


# --- SYS-RECHNERFREI-01 S1 (#6172): Pause nach erwarteter Last ----------------
# Soll-Zahlen von Hand aus dem Plan, nicht aus den Produkt-Konstanten.

def _nach_frischem_bau(welt, monkeypatch, kerne, grenze, cpu):
    """Frisch geladenes Modul (Zuschlag entsteht beim Import aus der Kernzahl), ein build-Einlass,
    dann fragt der naechste build an. Rueckgabe: (Wartezeit, Warte-Gruende des naechsten)."""
    verz = welt[0] / f"k{kerne}-cpu{cpu}"
    monkeypatch.setenv("KS_START_DIR", str(verz))
    monkeypatch.setenv("KS_KERNE_GESAMT", str(kerne))
    monkeypatch.setenv("KS_RECHNER_NAME", "test-neutral")
    modname = f"_startkoordination_s1_{kerne}"
    spec = importlib.util.spec_from_file_location(modname, _ROOT / "scripts" / "startkoordination.py")
    frisch = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, modname, frisch)
    spec.loader.exec_module(frisch)
    monkeypatch.setattr(frisch, "SCHWELLE", grenze)
    monkeypatch.setattr(frisch, "time", sk.time)  # eingespritzte Uhr der welt-Fixture
    erster = frisch.anfragen("build", "erster", messer=lambda: cpu)
    assert erster.grund == "frei" and erster.wartezeit == 0.0
    naechster = frisch.anfragen("build", "naechster", messer=lambda: cpu)
    assert naechster.grund == "frei"
    return naechster.wartezeit, ereignisse(verz)[-1]["warte_gruende"]


def test_s1_t1_pause_nach_last_32_kerne(welt, monkeypatch):
    """Faengt: falscher Zuschlag, vergessene Buchung. Faengt nicht: ob 2,2 Kerne richtig sind."""
    for cpu, wartezeit, gruende in ((60, 0, {}), (76, 0, {}),
                                    (77, 75, {"einschwingen": 5}), (84, 75, {"grenze": 5})):
        ergebnis = _nach_frischem_bau(welt, monkeypatch, 32, 90.0, cpu)
        assert ergebnis == (wartezeit, gruende), cpu


def test_s1_t2_pause_nach_last_24_kerne(welt, monkeypatch):
    """Dazu 12 Kerne: dort pausiert die Regel bewusst frueher als die alte (ab 45,0 statt 47,6 %).
    Faengt: Zuschlag nicht an die Kernzahl gebunden. Faengt nicht: andere Kernzahlen."""
    # 24 Kerne: 80 - 4,2 - 4,2 - 9,2 = 62,5. 12 Kerne: 80 - 8,3 - 8,3 - 18,3 = 45,0.
    for kerne, cpu, wartezeit, gruende in ((24, 62, 0, {}), (24, 63, 75, {"einschwingen": 5}),
                                           (12, 44, 0, {}), (12, 46, 75, {"einschwingen": 5})):
        ergebnis = _nach_frischem_bau(welt, monkeypatch, kerne, 80.0, cpu)
        assert ergebnis == (wartezeit, gruende), (kerne, cpu)


def test_s1_t3_pause_endet_bei_75_s_rang_2_bis_4_ohne(welt, monkeypatch):
    """Faengt: verrutschtes Fenster, geaenderte Rang-Tabelle. Faengt nicht: die echte Uhr."""
    verz, zeit, _ = welt
    # (Stelle, CPU, Abstand zur Marke, Wartezeit); die CPU liegt jeweils in der Pausen-Zone.
    faelle = [("build", 70, 74.5, 0.5), ("build", 70, 75.0, 0.0),
              ("ci", 55, 74.5, 0.5), ("ci", 55, 75.0, 0.0),
              ("helfer", 70, 5.0, 0.0), ("landen", 70, 5.0, 0.0), ("gegencheck", 70, 5.0, 0.0)]
    for nr, (stelle, cpu, abstand, wartezeit) in enumerate(faelle):
        fall = verz / f"fall{nr}"
        fall.mkdir()
        monkeypatch.setenv("KS_START_DIR", str(fall))
        _rang_marken(fall, 2, 1000.0)
        zeit[0] = 1000.0 + abstand
        t = sk.anfragen(stelle, "fenster", messer=lambda: cpu, zyklus=0.5)
        assert (t.grund, t.wartezeit) == ("frei", wartezeit), (stelle, abstand)
        assert ereignisse(fall)[0]["warte_gruende"] == ({"einschwingen": 1} if wartezeit else {}), stelle


def test_s1_t4_ereignis_traegt_hub(welt):
    """Faengt: fehlendes Log-Feld (S2 blind). Faengt nicht: falsche Auswertung."""
    verz, _, _ = welt
    sk.freigeben(sk.anfragen("build", "hub", messer=lambda: 10))
    assert ereignisse(verz)[0].get("einschwing_hub_prozent") == pytest.approx(220 / 24)
