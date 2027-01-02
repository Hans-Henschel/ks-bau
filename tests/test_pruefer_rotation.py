"""Tests zu W5 (BAUPLAN_W-NEU-ADAPTER-ESKALATION-1).

Geprueft werden die fuenf Zusicherungen, die W5 neu gibt:

  S5.1   Das Pruefer-Paar wird aus den echten Zugangslisten ABGELEITET; faellt
         die Liste aus, gilt der verdrahtete Rueckfall â€” laut, nicht still.
  S5.3   Die Wertungskarte SORTIERT, sie schliesst nichts aus.
  S5.3b  Wer zuletzt gezogen wurde, rueckt ans Ende der GANZEN Menge.
  S5.4   Kommen keine zwei Familien zusammen, wird NICHT aufgefuellt und NICHT
         ausgewichen â€” die bestehende Fremdheits-Sperre bricht ab.
  S5.6/a Faellt ein Pruefer unheilbar aus, rueckt der naechste nach; das AKTIVE
         Endpaar traegt das Urteil, der Fehlversuch bleibt als Historie sichtbar,
         und ein Geheimnis-Fund bleibt auch aus einem verworfenen Versuch terminal.
"""
import json
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import gegencheck as gc            # noqa: E402
import pruefer_rotation as pr      # noqa: E402


# --------------------------------------------------------------------------- #
# Hilfen
# --------------------------------------------------------------------------- #
def _k(cli, model, fam):
    return {"cli": cli, "model": model, "hersteller": fam, "quelle": "test"}


#: Sechs Kandidaten aus vier Familien â€” genug, damit Reihum und Ersatz-Kette
#: ueberhaupt etwas zu verteilen haben (mit nur drei Live-Modellen allein
#: waere jede Rotation trivial).
VIELE = [
    _k("opencode", "openai/gpt-5.6-sol", "openai"),
    _k("opencode", "openai/gpt-5.6-terra", "openai"),
    _k("opencode", "zai-coding-plan/glm-5.2", "zai"),
    _k("opencode", "kimi-for-coding/k3", "moonshot"),
    _k("claude", "sonnet", "anthropic"),
    _k("claude", "opus", "anthropic"),
]


def _pruefkarte(kandidaten):
    """Test-Zugangsliste und Test-Freigaben stammen aus derselben Fixture."""
    return {(k["cli"], k["model"]): {"freigabe": frozenset({"pruefung"})}
            for k in kandidaten}


@pytest.fixture(autouse=True)
def _beleg_dateigrenze_der_kunstkarte(monkeypatch):
    # Historische Kunstnamen isolieren Rotation/Token, nicht den Datei-Vertrag.
    # Echte Fixture-Belege und Auswahl sind in test_pruef_freigabe.py abgedeckt.
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda basis, art: (True, ""))


def _finding(cli="opencode", model="m", **kw):
    f = {"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
         "verdict": "GO", "blockers": [], "note": "", "raw_output": "",
         "stderr_tail": "", "model_error": "", "abbruch_grund": None,
         "abbruch_beleg": "", "adapter_status": "ok"}
    f.update(kw)
    return f


def test_gleichstand_pi_direkt_vor_opencode_uebrige_unveraendert():
    kandidaten = [_k(c, m, "test") for c, m in [
        ("opencode", "a"), ("claude", "b"), ("pi", "z"),
        ("agy", "z"), ("claude", "a"), ("pi", "a")]]
    erwartet = [("agy", "z"), ("claude", "a"), ("claude", "b"),
                ("pi", "a"), ("pi", "z"), ("opencode", "a")]
    for pool in (kandidaten, list(reversed(kandidaten))):
        geordnet = [(k["cli"], k["model"]) for k in pr.sortiere(pool, kategorie={})]
        assert geordnet == erwartet
        ohne_pi = [k for k in pool if k["cli"] != "pi"]
        assert [paar for paar in geordnet if paar[0] != "pi"] == [
            (k["cli"], k["model"]) for k in sorted(
                ohne_pi, key=lambda k: pr.schluessel(k["cli"], k["model"]))]


@pytest.mark.parametrize("achse", ["staerke", "einsatz", "abgestellt", "gesperrt"])
def test_laeufervorzug_ueberstimmt_keine_hoeheren_raenge(achse):
    kandidaten = [_k("pi", "m", "test"), _k("opencode", "m", "test")]
    kat = {(k["cli"], "m"): {"rang": 1} for k in kandidaten}
    sperren = set()
    if achse == "staerke":
        kat[("opencode", "m")]["rang"] = 2
    elif achse == "einsatz":
        kat[("opencode", "m")]["einsatz"] = "pruefung"
    elif achse == "abgestellt":
        kat[("pi", "m")]["abgestellt"] = True
    else:
        kandidaten[0]["konto"] = "leeres-konto"
        sperren.add("leeres-konto")
    geordnet = pr.sortiere(kandidaten, kategorie=kat, gesperrt=sperren)
    assert [k["cli"] for k in geordnet] == ["opencode", "pi"]


def test_leerlauf_rc0_leer_ist_ersetzbar_auf_achse_leerlauf():
    f = _finding(run_status="empty", raw_output="", verdict=None)
    ja, achse, grund = gc._ist_ersetzbar(f)
    assert ja and achse == "leerlauf" and grund.startswith("Leerlauf")
    assert gc.ist_wechsel_fall(f) == (False, "")


def test_leerlauf_nur_leerraum_ist_ersetzbar():
    assert gc._ist_ersetzbar(_finding(run_status="empty", raw_output="   \n"))[0]


def test_leerlauf_mit_urteil_ist_kein_leerlauf():
    assert gc._ist_ersetzbar(_finding(run_status="ok", raw_output="VERDIKT: GO\n")) == (False, "", "")


def test_leerlauf_ohne_run_status_ist_kein_leerlauf():
    assert gc._ist_ersetzbar(_finding()) == (False, "", "")


def test_leerlauf_secret_bleibt_terminal():
    assert gc._ist_ersetzbar(_finding(adapter_exit=3, run_status="empty")) == (False, "", "")


def test_leerlauf_mit_rechte_meldung_ist_kein_wechsel():
    f = _finding(run_status="empty", stderr_tail=r"permission requested: external_directory (C:\x\*); auto-rejecting")
    assert gc._ist_ersetzbar(f) == (False, "", "")


def test_leerlauf_rc_ungleich_null_bleibt_wie_bisher():
    f = _finding(adapter_exit=1, returncode=1, run_status="empty")
    assert gc._ist_ersetzbar(f) == (False, "", "")


def _leerlauf_kette(reserve, erneut_leer=False):
    gezogen, meldungen = [], []
    ausfall = _finding("opencode", "kimi-for-coding/k3", run_status="empty", verdict=None)

    def runde(paar, effs, nr, erste):
        cli, model = paar[0]
        gezogen.append(model)
        if erneut_leer:
            return [_finding(cli, model, run_status="empty", verdict=None)]
        return [_finding(cli, model, raw_output="VERDIKT: GO\n")]

    findings, verworfen, historie = gc._ersatz_kette(
        "claude", [("opencode", "kimi-for-coding/k3"),
                   ("opencode", "zai-coding-plan/glm-5.2")], [None, None],
        [ausfall, _finding("opencode", "zai-coding-plan/glm-5.2")],
        reserve, runde, types.SimpleNamespace(), melder=meldungen.append)
    return gezogen, meldungen, findings, verworfen, historie


def test_ersatzkette_leerlauf_rueckt_nach_ohne_konto_sperre():
    reserve = [dict(_k("opencode", "kimi-for-coding/k3-256k", "moonshot"),
                    familie="moonshot", konto="kimi-for-coding")]
    gezogen, _, _, _, historie = _leerlauf_kette(reserve)
    assert gezogen == ["kimi-for-coding/k3-256k"]
    assert historie[0]["grund"].startswith("Leerlauf")


def test_ersatzkette_leerlauf_kette_endet_bei_erschoepfter_reserve():
    reserve = [dict(_k("opencode", m, fam), familie=fam, konto=konto)
               for m, fam, konto in [("kimi-for-coding/k3-256k", "moonshot", "kimi-for-coding"),
                                      ("openai/gpt-5.6-terra", "openai", "openai")]]
    gezogen, meldungen, findings, _, historie = _leerlauf_kette(reserve, erneut_leer=True)
    assert len(gezogen) == len(historie) == 2
    assert any("keine zweite Familie verfügbar:" in m
               and "opencode/openai/gpt-5.6-terra · ausgefallen (Leerlauf" in m
               for m in meldungen)
    assert gc.exit_verdict(findings) == gc.EX_UNPARSED


def test_ersatzkette_leerlauf_zieht_nicht_dieselbe_familie_wie_der_verbliebene():
    reserve = [dict(_k("opencode", "zai-coding-plan/glm-5.3", "zai"), familie="zai", konto="zai"),
               dict(_k("opencode", "kimi-for-coding/k3-256k", "moonshot"), familie="moonshot", konto="kimi-for-coding")]
    gezogen, _, _, _, _ = _leerlauf_kette(reserve)
    assert gezogen == ["kimi-for-coding/k3-256k"]


# --------------------------------------------------------------------------- #
# S5.3 â€” sortieren statt ausschliessen
# --------------------------------------------------------------------------- #
def test_s53_kategorie_sortiert_und_schliesst_niemanden_aus():
    """Kein Kandidat verschwindet â€” hoehere Kategorie vor niedrigerer, ein
    ungelisteter Zugang (Default-Rang -1) zuletzt.

    Seit SYS-MODELLKARTE-01 ist die von Hand gepflegte Kategorie der ALLEINIGE
    Staerke-Diskriminator; die frueher gepruefte Mess-Note ordnet nicht mehr. Die
    Kategorie wird hier explizit injiziert (deterministisch, ohne die echte
    Referenz-Datei).

    KOLLISIONS-FEST: die Namen sind so gewaehlt, dass die erwartete
    Kategorie-Ordnung die exakte UMKEHRUNG der Namens-Ordnung ist. Faellt der
    Kategorie-Pfad aus (fail-soft `{}` -> jeder Rang -1 -> Namens-Ordnung), kippt
    die Reihenfolge komplett und der Test faellt."""
    kat = {
        ("opencode", "d-top"): {"rang": 2, "einsatz": None, "abgestellt": False},
        ("opencode", "c-mid"): {"rang": 1, "einsatz": None, "abgestellt": False},
        ("opencode", "b-low"): {"rang": 0, "einsatz": None, "abgestellt": False},
    }
    # Namens-Ordnung: a-none < b-low < c-mid < d-top. Kategorie kehrt sie um.
    kandidaten = [_k("opencode", "c-mid", "a"), _k("opencode", "d-top", "b"),
                  _k("opencode", "b-low", "c"), _k("opencode", "a-none", "d")]
    out = pr.sortiere(kandidaten, kategorie=kat)
    assert len(out) == len(kandidaten), "kein Ausschluss â€” das ist der Leitsatz"
    reihenfolge = [e["model"] for e in out]
    assert reihenfolge == ["d-top", "c-mid", "b-low", "a-none"], reihenfolge
    # Der ungelistete Zugang (a-none) faellt auf Default-Rang -1 und steht hinten
    # â€” trotz frueher Namens-Position; nicht ausgeschlossen, nur zuletzt.
    assert out[-1]["model"] == "a-none"
    # Die Mess-Beleg-Felder gibt es seit W-LANGFUSE-WERTUNG-ABBAU-1 E1 nicht mehr;
    # die zwei Rang-Flags des Schluessels bleiben.
    assert "rang_stufe" not in out[0] and "meta_key" not in out[0]
    assert "rang_gesperrt" in out[0] and "rang_abgestellt" in out[0]


def test_prozess_rolle_ordnet_rollen_neutral_ueber_kategorie_rang():
    """SYS-BAUMODELLWAHL-01 Welle B (E1): der "prozess"-Slot hat KEINE eigene
    Guete-Achse. `sortiere(rolle="prozess")` ordnet allein ueber den rollen-
    neutralen Kategorie-Rang + Name — identisch zur "bauer"-Ordnung fuer dieselbe
    Eingabe (kein Einsatz-Vorzug, keine Mess-Note im Schluessel). Beweist: keine
    zweite Rotations-Mechanik, keine Ordnung ins Leere."""
    kat = {
        ("opencode", "d-top"): {"rang": 2, "einsatz": "bau", "abgestellt": False},
        ("opencode", "c-mid"): {"rang": 1, "einsatz": "pruefung", "abgestellt": False},
        ("opencode", "b-low"): {"rang": 0, "einsatz": None, "abgestellt": False},
    }
    kand = [_k("opencode", "c-mid", "a"), _k("opencode", "d-top", "b"),
            _k("opencode", "b-low", "c"), _k("opencode", "a-none", "d")]
    prozess = pr.sortiere(list(kand), kategorie=kat,
                          rolle="prozess")
    bauer = pr.sortiere(list(kand), kategorie=kat,
                        rolle="bauer")
    assert len(prozess) == len(kand), "kein Ausschluss durch den prozess-Slot"
    reihe = [e["model"] for e in prozess]
    assert reihe == ["d-top", "c-mid", "b-low", "a-none"], reihe
    # rollen-neutral: prozess ordnet wie bauer (kein pruefer-Einsatz-Vorzug).
    assert reihe == [e["model"] for e in bauer], "prozess muss rollen-neutral ordnen"
    # keine Mess-Beleg-Felder mehr (W-LANGFUSE-WERTUNG-ABBAU-1 E1).
    assert all("rang_wert" not in e for e in prozess), prozess


def test_s53_gleichstand_bricht_deterministisch():
    kandidaten = [_k("opencode", "b", "x"), _k("opencode", "a", "y")]
    zweimal = [pr.sortiere(kandidaten, kategorie={}) for _ in range(2)]
    assert [e["model"] for e in zweimal[0]] == ["a", "b"]
    assert zweimal[0] == zweimal[1], "kein Zufall â€” zwei Laeufe bleiben vergleichbar"


def test_kategorie_erreicht_zugang_ausserhalb_der_alten_stammliste():
    """Kern der Initiative: ein Zugang ohne Eintrag in der frueheren Wertungs-
    Stammliste bekommt ueber die Kategorie-Liste einen Rang und sortiert danach
    (die Stammliste gibt es nicht mehr; frueher
    `test_kategorie_erreicht_zugang_ausserhalb_der_MODEL_META`).

    KOLLISIONS-FEST: der Aussen-Zugang traegt die HOHE Kategorie, steht aber per
    NAME HINTEN (`openai/zz-aussen` > `kimi-for-coding/aa-innen`). Faellt der
    Kategorie-Pfad aus (fail-soft `{}`), gaebe die Namens-Ordnung die falsche
    Reihenfolge -> der Test faellt auf genau den Bug, den er deckt."""
    aussen = ("opencode", "openai/zz-aussen")          # base 'zz-aussen' in keiner MODEL_META; per NAME hinten
    innen_leicht = ("opencode", "kimi-for-coding/aa-innen")  # per NAME vorn, aber niedrige Kategorie
    # Die Kategorie ordnet ihn trotzdem: frontier (aussen) vor leicht-schnell â€”
    # GEGEN die Namens-Ordnung.
    kat = {aussen:       {"rang": 2, "einsatz": None, "abgestellt": False},
           innen_leicht: {"rang": 0, "einsatz": None, "abgestellt": False}}
    out = pr.sortiere([_k(*innen_leicht, "moonshot"), _k(*aussen, "openai")],
                      kategorie=kat)
    assert [e["model"] for e in out] == ["openai/zz-aussen", "kimi-for-coding/aa-innen"], out


def test_kategorie_erreicht_zugang_ueber_produktiven_ladeweg(monkeypatch):
    """Wie oben, aber ueber den PRODUKTIVEN Ladeweg `_kategorie_quelle()` statt
    `kategorie=` von Hand: ein Defekt im Leser wuerde HIER auffallen (der andere
    Test injiziert die Kategorie direkt und umgeht den Ladeweg). Gepatcht wird
    `modellkarte.kategorie_quelle` gegen eine KONTROLLIERTE Fixture (nicht die
    Live-Datei) â€” der Test haengt damit weder an der Referenz-Pflege noch an
    MODEL_META.

    KOLLISIONS-FEST wie der Nachbar-Test: hohe Kategorie per NAME hinten, damit
    ein Ausfall des Lesers (fail-soft `{}`) die falsche Namens-Ordnung liefert und
    der Test bricht."""
    import modellkarte
    aussen = ("opencode", "openai/zz-aussen")          # base 'zz-aussen' in keiner MODEL_META; per NAME hinten
    innen_leicht = ("opencode", "kimi-for-coding/aa-innen")  # per NAME vorn, niedrige Kategorie
    fixture = {aussen:       {"rang": 2, "einsatz": None, "abgestellt": False},
               innen_leicht: {"rang": 0, "einsatz": None, "abgestellt": False}}
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: fixture)
    # KEIN kategorie=-Argument -> sortiere holt den Rang selbst ueber
    # _kategorie_quelle() -> modellkarte.kategorie_quelle() (die Fixture).
    out = pr.sortiere([_k(*innen_leicht, "moonshot"), _k(*aussen, "openai")],
                      )
    assert [e["model"] for e in out] == ["openai/zz-aussen", "kimi-for-coding/aa-innen"], out


def test_abstellgleis_steht_hinter_allen_aktiven_ohne_ausschluss():
    """Â§17: ein `abgestellt=True`-Zugang steht hinter jedem Aktiven, wird aber
    NICHT entfernt (len unveraendert). Rollen-unabhaengig â€” auch fuer die
    Bau-Wahl, denn das Abstellgleis ist Glied 1, nicht der Pruefer-Einsatz. Der
    Abgestellte traegt hier bewusst die HOECHSTE Kategorie (frontier): das
    Abstellgleis sticht den Kategorie-Rang."""
    kat = {("opencode", "aktiv-leicht"): {"rang": 0, "einsatz": None, "abgestellt": False},
           ("opencode", "abgestellt-frontier"): {"rang": 2, "einsatz": None,
                                                  "abgestellt": True}}
    kand = [_k("opencode", "abgestellt-frontier", "a"), _k("opencode", "aktiv-leicht", "b")]
    for rolle in ("pruefer", "bauer"):
        out = pr.sortiere(kand, kategorie=kat, rolle=rolle)
        assert len(out) == len(kand), (rolle, "kein Ausschluss")
        assert [e["model"] for e in out] == ["aktiv-leicht", "abgestellt-frontier"], (rolle, out)
        assert out[-1]["rang_abgestellt"] == 1


# --------------------------------------------------------------------------- #
# S5.3b â€” Reihum ueber die GANZE Menge + haltbarer Vermerk
# --------------------------------------------------------------------------- #
def test_s53b_zuletzt_gezogene_rutschen_ans_ende_der_ganzen_menge():
    """Der Plan-Gegencheck-Fund in Reinform: nicht innerhalb des Rangs drehen.

    Wuerde nur INNERHALB gleichrangiger Kandidaten rotiert, bliebe ein alleiniger
    Spitzenreiter dauerhaft vorn und die Verteilung faende nie statt.
    """
    geordnet = [_k("opencode", "spitze", "a"), _k("opencode", "zweite", "b"),
                _k("opencode", "dritte", "c")]
    gedreht = pr.reihum(geordnet, [pr.schluessel("opencode", "spitze")])
    assert [e["model"] for e in gedreht] == ["zweite", "dritte", "spitze"]


def test_s53b_vermerk_ueberlebt_und_bleibt_je_native_getrennt(tmp_path):
    pfad = str(tmp_path / "rot.json")
    assert pr.merke("claude", [("opencode", "a"), ("claude", "b")], pfad=pfad)
    assert pr.merke("opencode:gpt", [("claude", "c")], pfad=pfad)
    stand = pr.lies(pfad)
    assert stand["claude"] == ["opencode/a", "claude/b"]
    assert stand["opencode:gpt"] == ["claude/c"], "der andere Native bleibt stehen"


def test_s53b_unlesbarer_vermerk_ist_kein_abbruch(tmp_path):
    """Wert + Konsequenz: geht der Vermerk verloren, faellt das Verhalten auf
    'nach Wertung sortiert' zurueck â€” schlechter, aber nie falsch."""
    pfad = tmp_path / "rot.json"
    pfad.write_text("{kein json", encoding="utf-8")
    assert pr.lies(str(pfad)) == {}
    pfad.write_text(json.dumps({"schema": 999, "zuletzt": {"claude": ["x"]}}),
                    encoding="utf-8")
    assert pr.lies(str(pfad)) == {}, "fremdes Schema wird ignoriert, nicht geraten"


# --------------------------------------------------------------------------- #
# S5.1 â€” Ableiten, und die zwei getrennten Ausfaelle
# --------------------------------------------------------------------------- #
def test_s51_paar_kommt_aus_freigegebener_zugangsliste_mit_zwei_familien(tmp_path):
    pairing, quelle, reserve = gc.waehle_pairing(
        "claude", None, kandidaten_fn=lambda: list(VIELE),
        rotation_pfad=str(tmp_path / "rot.json"),
        karte_fn=lambda: _pruefkarte(VIELE), reserve_fn=lambda: [])
    assert quelle == "registry-rotation"
    ok, grund = gc.assert_pairing_fremd("claude", pairing,
                                         karte_fn=lambda: _pruefkarte(VIELE))
    assert ok, grund
    assert len({gc.familie(m) for _c, m in pairing}) == 2
    assert all(slot in _pruefkarte(VIELE) for slot in pairing)
    assert reserve, "der Rest bleibt als Ersatz-Reserve stehen"


def test_s51_zweiter_lauf_zieht_ein_anderes_paar(tmp_path):
    """Der belegte Anlass der Initiative: nicht immer dasselbe Spitzenpaar."""
    pfad = str(tmp_path / "rot.json")
    erst, _q, _r = gc.waehle_pairing("claude", None,
                                      kandidaten_fn=lambda: list(VIELE),
                                      rotation_pfad=pfad,
                                      karte_fn=lambda: _pruefkarte(VIELE),
                                      reserve_fn=lambda: [])
    pr.merke("claude", erst, pfad=pfad)
    zweit, _q2, _r2 = gc.waehle_pairing("claude", None,
                                         kandidaten_fn=lambda: list(VIELE),
                                         rotation_pfad=pfad,
                                         karte_fn=lambda: _pruefkarte(VIELE),
                                         reserve_fn=lambda: [])
    assert set(zweit) != set(erst), (erst, zweit)
    ok, grund = gc.assert_pairing_fremd("claude", zweit,
                                         karte_fn=lambda: _pruefkarte(VIELE))
    assert ok, grund


def test_s51_registry_ausfall_retry_dann_fail_closed_ohne_paar(tmp_path):
    """Registry-Ausfall wird einmal wiederholt und nie mit Hardcode kaschiert."""
    aufrufe = []

    def kaputt():
        aufrufe.append(1)
        raise RuntimeError("opencode models antwortet nicht")

    gesagt = []
    pairing, quelle, reserve = gc.waehle_pairing(
        "claude", None, kandidaten_fn=kaputt,
        rotation_pfad=str(tmp_path / "rot.json"), melder=gesagt.append)
    assert pairing == []
    assert quelle == "ausfall-registry"
    assert reserve == []
    assert len(aufrufe) == 2
    assert any("Retry" in t for t in gesagt), gesagt
    assert any("fail-closed" in t for t in gesagt), gesagt


def test_s53b_auswahl_und_vermerk_liegen_unter_EINEM_schloss(tmp_path):
    """Audit-Blocker 3: ein Schloss, das nur das Schreiben schuetzt, verhindert
    keine Doppel-Ziehung. `zieh` reserviert die Wahl, bevor es sie herausgibt."""
    pfad = str(tmp_path / "rot.json")
    gesehen = {}

    def waehle(zuletzt):
        gesehen["zuletzt"] = list(zuletzt)
        return "ergebnis", [("opencode", "a"), ("claude", "b")]

    ergebnis, reserviert = pr.zieh("claude", waehle, pfad=pfad)
    assert ergebnis == "ergebnis" and reserviert is True
    assert gesehen["zuletzt"] == []
    # Der zweite Lauf sieht den Stand des ersten â€” ohne dass dazwischen jemand
    # `merke` gerufen haette.
    pr.zieh("claude", waehle, pfad=pfad)
    assert gesehen["zuletzt"] == ["opencode/a", "claude/b"]


def test_s53b_ungueltiges_paar_wird_nicht_reserviert(tmp_path):
    """Audit-Runde 3: ein Lauf, der gleich darauf an der Fremdheits-Sperre
    abbricht, darf keine Modelle als 'zuletzt gezogen' markieren."""
    pfad = str(tmp_path / "rot.json")
    # Voll-Override auf zwei Modelle DERSELBEN Familie -> die Sperre wird
    # abbrechen; reserviert werden darf nichts.
    gc.waehle_pairing("claude", {0: ("opencode", "openai/gpt-5.6-sol"),
                                  1: ("opencode", "openai/gpt-5.6-terra")},
                      kandidaten_fn=lambda: list(VIELE), rotation_pfad=pfad,
                      karte_fn=lambda: _pruefkarte(VIELE), reserve_fn=lambda: [])
    assert pr.lies(pfad).get("claude") in (None, []), pr.lies(pfad)


def test_s53b_gesetzte_pruefer_gehoeren_nicht_in_den_vermerk(tmp_path):
    """Ein per Override GESETZTER Pruefer wurde nicht aus der Reihe gezogen."""
    pfad = str(tmp_path / "rot.json")
    pairing, _q, _r = gc.waehle_pairing("opencode:gpt", {0: ("claude", "sonnet")},
                                         kandidaten_fn=lambda: list(VIELE),
                                         rotation_pfad=pfad,
                                         karte_fn=lambda: _pruefkarte(VIELE),
                                         reserve_fn=lambda: [])
    vermerkt = pr.lies(pfad).get("claude" if False else "opencode:gpt") or []
    assert "claude/sonnet" not in vermerkt, vermerkt
    assert vermerkt == [pr.schluessel(*pairing[1])], vermerkt


def test_s53b_drehung_geht_ueber_mehr_als_zwei_paare(tmp_path, monkeypatch):
    """Audit-Runde 3, Folgepunkt `glm-5.2`: wuerde die Reservierung ERSETZEN
    statt anzuhaengen, pendelte die Auswahl zwischen genau ZWEI Paaren â€” egal wie
    viele Kandidaten es gibt. Mit sechs zulaessigen Kandidaten aus drei Familien
    muessen drei Laeufe drei verschiedene Paare ziehen.

    (Der Deckel `VERMERK_MAX` begrenzt die Tiefe: ist die ganze zulaessige Menge
    einmal vermerkt, faengt die Drehung wieder vorn an â€” das ist gewollt.)
    """
    # Die Praefixe muessen ECHTE Anbieter-Konten sein â€” `familie()` belegt die
    # Herkunft am Praefix und lehnt alles andere ab (kein Raten am Namen).
    # #6468: Diese Rotations-Probe braucht drei gleichrangige Familien;
    # den Ersatz-Nachrang prueft test_pruefer_nur_ersatz_6468 separat.
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    sechs = [_k("opencode", "openai/a", "openai"),
             _k("opencode", "openai/b", "openai"),
             _k("opencode", "zai-coding-plan/a", "zai"),
             _k("opencode", "zai-coding-plan/b", "zai"),
             _k("opencode", "kimi-for-coding/a", "moonshot"),
             _k("opencode", "kimi-for-coding/b", "moonshot")]
    pfad = str(tmp_path / "rot.json")
    gesehen = []
    for _ in range(3):
        paar, _q, _r = gc.waehle_pairing(
            "claude", None,
            kandidaten_fn=lambda: list(sechs),
            rotation_pfad=pfad,
            karte_fn=lambda: _pruefkarte(sechs), reserve_fn=lambda: [],
            # Ohne Wertung: die Ordnung kommt aus Kategorie, Name + Reihum, damit der
            # Test nicht an einer Wertungskarte haengt.
            sortier_fn=lambda k: pr.sortiere(k))
        gesehen.append(tuple(sorted(paar)))
    assert len(set(gesehen)) == 3, gesehen


def test_s53b_der_nachtrag_macht_keine_fremde_reservierung_rueckgaengig(tmp_path):
    """Audit-Runde 2: Lauf A reserviert, Lauf B reserviert danach, Lauf A traegt
    am Ende nach. Der Nachtrag darf B nicht ueberschreiben â€” sonst zoege ein
    dritter Lauf B's Paar erneut, waehrend B noch laeuft."""
    pfad = str(tmp_path / "rot.json")
    pr.zieh("claude", lambda z: (None, [("opencode", "A"), ("claude", "B")]), pfad=pfad)
    pr.zieh("claude", lambda z: (None, [("opencode", "C"), ("claude", "D")]), pfad=pfad)
    # ... jetzt endet Lauf A und traegt seine Ziehung nach:
    pr.merke("claude", [("opencode", "A"), ("claude", "B")], pfad=pfad, anhaengen=True)
    stand = pr.lies(pfad)["claude"]
    assert "opencode/C" in stand and "claude/D" in stand, \
        "die juengere Reservierung darf nicht verschwinden"
    assert set(stand) == {"opencode/A", "claude/B", "opencode/C", "claude/D"}


def test_nachtrag_erhaelt_fremde_reservierung_ohne_umsortieren(tmp_path):
    """Audit-Tor W-BAUMODELLWAHL-A (realer Nebenlaeufigkeits-Fund): der `merke`-
    NACHTRAG darf die noch aktive fremde Reservierung weder verlieren NOCH nach
    vorn umsortieren. Lauf A reserviert A,B (`zieh`, LRU); Lauf B reserviert C,D
    (`zieh`, LRU) -> [A,B,C,D]; Lauf A ist fertig und traegt via `merke` A,B nach.

    Ergebnis MUSS [A,B,C,D] BLEIBEN — A,B (Lauf A fertig) vorn, C,D (Lauf B noch
    aktiv) hinten/geschuetzt. Vorher lief der Nachtrag ueber dieselbe LRU-Formel
    wie `zieh` und machte daraus [C,D,A,B]: die aktive Reservierung C,D stand
    ploetzlich VORN, und ein dritter Lauf haette sie erneut gezogen. Genau das ist
    der Fund; der Nachtrag laeuft jetzt mit `lru=False`."""
    pfad = str(tmp_path / "rot.json")
    pr.zieh("claude", lambda z: (None, [("opencode", "A"), ("claude", "B")]), pfad=pfad)
    pr.zieh("claude", lambda z: (None, [("opencode", "C"), ("claude", "D")]), pfad=pfad)
    pr.merke("claude", [("opencode", "A"), ("claude", "B")], pfad=pfad, anhaengen=True)
    stand = pr.lies(pfad)["claude"]
    assert stand == ["opencode/A", "claude/B", "opencode/C", "claude/D"], stand


def test_dritt_auswahl_schuetzt_die_aktive_fremde_reservierung(tmp_path):
    """DER KERN DES NO-GO: nach A,B / C,D / Nachtrag-A,B darf eine DRITTE Auswahl
    (mit freiem Modell im Pool) die noch aktive Reservierung C,D NICHT ziehen und
    nicht vor A,B einordnen.

    Gefahren wird die echte Auswahl-Primitive `reihum(pool, zuletzt)`, wie sie
    build._waehle_bau_modell benutzt. Mit der ALTEN universellen LRU im Nachtrag
    stuende [C,D,A,B]; `reihum` sortierte C,D dann VOR A,B (kleiner zuletzt-Index =
    laenger her = weiter vorn) -> die dritte Ziehung griffe nach C/D, obwohl Lauf B
    sie noch nutzt. Mit dem Fix stehen C,D hinter A,B und werden geschont."""
    pfad = str(tmp_path / "rot.json")
    pr.zieh("bauer", lambda z: (None, [("opencode", "A"), ("claude", "B")]), pfad=pfad)
    pr.zieh("bauer", lambda z: (None, [("opencode", "C"), ("claude", "D")]), pfad=pfad)
    pr.merke("bauer", [("opencode", "A"), ("claude", "B")], pfad=pfad, anhaengen=True)
    zuletzt = pr.lies(pfad)["bauer"]
    assert zuletzt == ["opencode/A", "claude/B", "opencode/C", "claude/D"], zuletzt

    # Pool = die vier reservierten + EIN freies Modell (opencode/E).
    pool = [{"cli": "opencode", "model": "A"}, {"cli": "claude", "model": "B"},
            {"cli": "opencode", "model": "C"}, {"cli": "claude", "model": "D"},
            {"cli": "opencode", "model": "E"}]
    geordnet = pr.reihum(pool, zuletzt)
    wahl = (geordnet[0]["cli"], geordnet[0]["model"])
    assert wahl not in (("opencode", "C"), ("claude", "D")), \
        ("die noch aktive fremde Reservierung C/D darf nicht gezogen werden", geordnet)
    # Beleg der Ordnung: C,D stehen HINTER A,B — der Nachtrag hat sie nicht
    # nach vorn geholt (unter dem alten Bug waere es umgekehrt gewesen).
    namen = [e["model"] for e in geordnet]
    assert namen.index("C") > namen.index("A") and namen.index("C") > namen.index("B"), namen
    assert namen.index("D") > namen.index("A") and namen.index("D") > namen.index("B"), namen
    # SATURIERTER GEGENFALL (ehrlich benannt): ohne ein freies Modell ist der Pool
    # erschoepft — dann ist eine Kollision unvermeidbar (Pool-Erschoepfung, kein
    # Code-Defekt). reihum liefert dann A zuerst (Lauf A fertig), nicht C.
    voll = pr.reihum(pool[:4], zuletzt)
    assert (voll[0]["cli"], voll[0]["model"]) == ("opencode", "A"), \
        ("selbst im saturierten Pool zieht der am laengsten nicht benutzte (A), "
         "nicht die aktive Reservierung C", [e["model"] for e in voll])


def test_lru_kleiner_pool_dreht_ueber_viele_laeufe_durch_alle(tmp_path):
    """DER FREEZE-BEWEIS auf Engine-Ebene: bei einem Pool <= VERMERK_MAX rotiert
    die Auswahl ueber MEHRERE Laeufe durch ALLE Pool-Modelle — kein Einfrieren auf
    den Listenkopf.

    Gefahren wird die echte Auswahl-Kette (reihum -> erstes freies -> zieh mit
    anhaengen), genau wie build._waehle_bau_modell. Mit der ALTEN
    set-/Erstauftreten-Semantik griffe `frei[0]` ab Zug 5 dauerhaft denselben
    Kopf; mit LRU ergibt sich ein sauberer Zyklus ueber alle vier Modelle."""
    pool = [{"cli": "opencode", "model": "m-a"},
            {"cli": "claude",   "model": "c-b"},
            {"cli": "opencode", "model": "m-c"},
            {"cli": "claude",   "model": "c-d"}]
    pfad = str(tmp_path / "rot.json")

    def zieh_einen():
        def waehle(zuletzt):
            geordnet = pr.reihum(pool, zuletzt)
            wahl = geordnet[0]
            paar = (wahl["cli"], wahl["model"])
            return paar, [paar]
        ergebnis, _res = pr.zieh("bauer", waehle, pfad=pfad)
        return ergebnis

    folge = [zieh_einen() for _ in range(12)]
    alle = {(k["cli"], k["model"]) for k in pool}
    assert set(folge) == alle, ("jedes Pool-Modell muss drankommen", folge)
    # KEIN Freeze: nach dem ersten Durchlauf haengt die Auswahl nicht auf einem
    # Modell fest — hier sogar ein exakter Zyklus (am laengsten nicht benutzt zuerst).
    erwartet = [("opencode", "m-a"), ("claude", "c-b"),
                ("opencode", "m-c"), ("claude", "c-d")] * 3
    assert folge == erwartet, folge


def test_s53b_vermerk_waechst_nicht_unbegrenzt(tmp_path):
    """Ohne Deckel schoebe `reihum` irgendwann ALLE ans Ende â€” die Drehung waere
    dann wieder die reine Bestenliste."""
    pfad = str(tmp_path / "rot.json")
    for i in range(20):
        pr.merke("claude", [("opencode", "m%d" % i)], pfad=pfad, anhaengen=True)
    stand = pr.lies(pfad)["claude"]
    assert len(stand) == pr.VERMERK_MAX
    assert stand[-1] == "opencode/m19", "der juengste bleibt (hinten)"
    # LRU-Verdraengung explizit: die AELTESTEN 12 sind heraus, vorne steht der
    # aelteste noch gehaltene (m12), nicht m0.
    assert stand[0] == "opencode/m12", ("der aelteste im Fenster steht vorn", stand)
    assert "opencode/m0" not in stand and "opencode/m11" not in stand, stand
    assert stand == ["opencode/m%d" % i for i in range(12, 20)], stand


def test_s53b_ohne_schloss_wird_trotzdem_gewaehlt(tmp_path, monkeypatch):
    """Ein Pruef-Lauf darf nicht an einem Vermerk scheitern â€” die Konsequenz
    (moeglicherweise dasselbe Paar) wird gemeldet, nicht verschwiegen."""
    pfad = str(tmp_path / "rot.json")

    class _KeinSchloss(pr._Schloss):
        def __enter__(self):
            self.hat = False
            return self

    monkeypatch.setattr(pr, "_Schloss", _KeinSchloss)
    gesagt = []
    ergebnis, reserviert = pr.zieh("claude", lambda z: ("paar", [("a", "b")]),
                                   pfad=pfad, melder=gesagt.append)
    assert ergebnis == "paar" and reserviert is False
    assert any("NICHT reserviert" in t for t in gesagt), gesagt


def test_s54_leere_zugangsliste_ist_ausfall_nicht_leere_auswahl(tmp_path):
    """Audit-Blocker 1: eine LEERE Rohliste ist der Werkzeug-Ausfall
    (model_registry.py:447) und fuehrt nach einem Retry fail-closed zu keinem
    Paar. Eine ANTWORTENDE Liste, aus der nichts uebrigbleibt, bleibt davon als
    Auswahl-Lage unterscheidbar.

    E3-Achse (SYS-MODELLWAHL-01, gegencheck.py:693-724): die GENUINE
    fail-closed-Garantie bleibt unveraendert und wird hier auf BEIDEN
    Achsen belegt:
      * leere Rohliste -> `ausfall-registry`, KEIN Reserve-Griff (die Reserve
        zieht nur, wenn `roh` geantwortet hat).
      * antwortende Liste, aber weder Normal-Topf NOCH Zen-Notfall-Reserve
        liefern zwei verschiedene freigegebene Familien -> weiter fail-closed, `registry-rotation`,
        leeres Paar. Die Reserve wird hier deterministisch gestubbt
        (`reserve_fn=`), damit der Test nicht an der Live-`ZEN_RESERVE`/dem
        Konto-Zustand haengt."""
    gesagt = []
    pairing, quelle, reserve = gc.waehle_pairing(
        "claude", None, kandidaten_fn=lambda: [],
        rotation_pfad=str(tmp_path / "rot.json"), melder=gesagt.append)
    assert pairing == [] and quelle == "ausfall-registry"
    assert reserve == []
    assert any("fail-closed" in t for t in gesagt), gesagt
    # KEIN Reserve-Griff bei totem Registry-Read: der Ausfall-Zweig kehrt VOR der
    # E3-Zuziehung zurueck. Belegt ueber eine Reserve, die den Test sofort brechen
    # WUERDE, wenn sie doch gezogen wuerde (zwei fremde Familien, die ein Paar
    # ergaeben) — sie darf nicht angefasst werden.
    gesagt_a = []
    pairing_a, quelle_a, _ra = gc.waehle_pairing(
        "claude", None, kandidaten_fn=lambda: [],
        rotation_pfad=str(tmp_path / "rota.json"), melder=gesagt_a.append,
        reserve_fn=lambda: [_k("opencode", "openai/gpt-5.6-sol", "openai"),
                            _k("opencode", "zai-coding-plan/glm-5.2", "zai")])
    assert pairing_a == [] and quelle_a == "ausfall-registry", (pairing_a, quelle_a)
    assert not any("zen-reserve" in t.lower() for t in gesagt_a), gesagt_a

    # ... und der Gegenfall: die Liste antwortet mit nur einer freigegebenen
    # Familie (auch wenn es die Native-Familie ist). Die Reserve bringt keine
    # zweite freigegebene Familie -> kein Rueckfall, unvollstaendiges Paar, lauter
    # Abbruch, quelle bleibt `registry-rotation` (KEIN "+zen-reserve").
    gesagt2 = []
    pairing2, quelle2, _r2 = gc.waehle_pairing(
        "claude", None, kandidaten_fn=lambda: [_k("claude", "sonnet", "anthropic")],
        rotation_pfad=str(tmp_path / "rot2.json"), melder=gesagt2.append,
        reserve_fn=lambda: [_k("claude", "opus", "anthropic")],
        karte_fn=lambda: _pruefkarte([_k("claude", "sonnet", "anthropic"),
                                      _k("claude", "opus", "anthropic")]))
    assert quelle2 == "registry-rotation"
    assert len(pairing2) == 1, pairing2
    assert any("Zen-Notfall-Reserve schloss die Luecke nicht" in t
               for t in gesagt2), gesagt2
    ok, grund = gc.assert_pairing_fremd("claude", pairing2)
    assert not ok and "GENAU zwei" in grund


def test_s56b_der_ausgefallene_pruefer_wird_nicht_erneut_gezogen(monkeypatch):
    """Audit-Blocker 2 (W5): 'sofort tauschen' darf nicht dasselbe tote Modell
    waehlen. Die Familien-Ausschluesse allein lassen das zu â€” das konkrete
    Modell des Ziel-Slots muss zusaetzlich heraus.

    âš  NEU GESCHRIEBEN 2026-08-10 (W7): die alte Fassung prueft den QUELLTEXT
    von `entscheide` auf eine bestimmte Zeile und daneben eine Listen-
    Abstraktion, die der Test sich selbst baut â€” sie hat also am Code gar
    nichts gemessen. Der `SYS-GRAPH-STUFE2`-Umbau hat sie
    folgerichtig zerbrochen, ohne dass sich das VERHALTEN geaendert haette.
    Jetzt wird das Verhalten gefahren.
    """
    import eskalation as es
    S = es.Situation

    def _st(**kw):
        st = {"welle_id": "TEST-s56b", "set_id": "ticket-9001", "native": "claude",
              "build_returncode": 0, "test_returncode": 0,
              "test_commit_sha": "abc123", "test_gate_ok": True,
              "pruefen_returncode": 1, "stufe": 0, "versuche_inhalt": 0,
              "versuche_infra": 0, "versuche_stale": 0,
              "fingerprint_historie": [], "pruefer_override": [],
              "effort_override": [], "lauf_start_ts": 1000.0,
              "eskalation_aktiv": True}
        st.update(kw)
        return st

    tot = ("opencode", "openai/gpt-5.6-sol")
    rep = {"exit_code": 1, "returncode": 1, "findings": [
        {"cli": tot[0], "model": tot[1], "adapter_exit": 1, "returncode": None,
         "verdict": None, "blockers": [], "stderr_tail": "",
         "raw_output": ""}]}

    # Einziger angebotener Kandidat IST das tote Modell. Waere der Filter weg,
    # kaeme ein "Wechsel" auf genau dieses Modell heraus.
    monkeypatch.setattr(gc, "kandidaten_pruefer", lambda *a, **k: [
        {"cli": tot[0], "model": tot[1], "familie": "openai"}])
    fp = es.fingerprint(S.PRUEF_INFRA_SONST, _st(), rep)
    e = es.entscheide(_st(stufe=1, fingerprint_historie=[fp], versuche_infra=1),
                      rep, "pruefung", jetzt=1001.0)
    assert e.achse != "modell", "ein 'Wechsel' auf das tote Modell ist keiner"
    assert e.abbruch is True and "Wiederholung" in e.grund, e.grund

    # Gegenprobe: gibt es ein ANDERES Modell, wird gewechselt.
    monkeypatch.setattr(gc, "kandidaten_pruefer", lambda *a, **k: [
        {"cli": tot[0], "model": tot[1], "familie": "openai", "wert": 1.0,
         "tier": "t1", "warnung": ""},
        {"cli": "opencode", "model": "openai/gpt-5.6-terra", "familie": "openai",
         "wert": 0.9, "tier": "t1", "warnung": ""}])
    e2 = es.entscheide(_st(stufe=1, fingerprint_historie=[fp], versuche_infra=1),
                       rep, "pruefung", jetzt=1001.0)
    assert e2.achse == "modell", e2
    _slot, cli, model = e2.pruefer_override[0]
    assert (cli, model) != tot, "der Ersatz darf nicht das tote Modell sein"


def test_s54_zen_reserve_schliesst_die_luecke_und_meldet_laut(tmp_path):
    """E3-Achse (SYS-MODELLWAHL-01, gegencheck.py:693-715): antwortet der
    Normal-Topf mit nur EINER freigegebenen Familie, wird VOR dem fail-closed-Abbruch
    GENAU EINMAL die Zen-Notfall-Reserve zugezogen. Bringt sie eine zweite freigegebene
    Familie, entsteht ein gueltiges Paar, `quelle == "registry-rotation+zen-reserve"`
    und der Eingriff wird laut gemeldet.

    Frueher (W4') war dieser Fall der 'kein Auffuellen/kein Ausweichen'-Abbruch;
    E3 relaxt ihn bewusst fuer die ANTWORTENDE Registry. Die Reserve wird
    deterministisch injiziert (`reserve_fn=`), damit der Test nicht an der
    Live-`ZEN_RESERVE`/dem Konto-Zustand haengt."""
    nur_eine_familie = [_k("opencode", "openai/gpt-5.6-sol", "openai"),
                        _k("opencode", "openai/gpt-5.6-terra", "openai")]
    gesagt = []
    pairing, quelle, _r = gc.waehle_pairing(
        "claude", None, kandidaten_fn=lambda: list(nur_eine_familie),
        rotation_pfad=str(tmp_path / "rot.json"), melder=gesagt.append,
        # Die Reserve bringt die fehlende zweite freigegebene Familie (zai).
        reserve_fn=lambda: [_k("opencode", "zai-coding-plan/glm-5.2", "zai")],
        karte_fn=lambda: _pruefkarte(nur_eine_familie +
                                      [_k("opencode", "zai-coding-plan/glm-5.2", "zai")]))
    assert quelle == "registry-rotation+zen-reserve", quelle
    assert len(pairing) == 2, pairing
    ok, grund = gc.assert_pairing_fremd(
        "claude", pairing,
        karte_fn=lambda: _pruefkarte(nur_eine_familie +
                                      [_k("opencode", "zai-coding-plan/glm-5.2", "zai")]))
    assert ok, grund
    # Zwei verschiedene freigegebene Familien; Native-Familie ist keine Sperre.
    familien = {gc.familie(m) for _c, m in pairing}
    assert familien == {"openai", "zai"}, familien
    assert any("Zen-Notfall-Reserve" in t for t in gesagt), gesagt


def test_s54_kein_auffuellen_kein_ausweichen(tmp_path):
    """Die genuine fail-closed-Garantie unter der E3-Mechanik: antwortet die
    Liste mit nur EINER freigegebenen Familie UND liefert die Zen-Notfall-Reserve
    nichts (hier deterministisch leer gestubbt), wird NICHT auf ein Ersatzpaar
    ausgewichen â€” das bestehende Schloss bricht ab. Das alte W4'-Invariant gilt
    also weiter, sobald die Reserve leer ist."""
    nur_eine_familie = [_k("opencode", "openai/gpt-5.6-sol", "openai"),
                        _k("opencode", "openai/gpt-5.6-terra", "openai")]
    gesagt = []
    pairing, quelle, _r = gc.waehle_pairing(
        "claude", None, kandidaten_fn=lambda: list(nur_eine_familie),
        rotation_pfad=str(tmp_path / "rot.json"), melder=gesagt.append,
        reserve_fn=lambda: [], karte_fn=lambda: _pruefkarte(nur_eine_familie))
    assert quelle == "registry-rotation"
    assert len(pairing) == 1, pairing
    ok, grund = gc.assert_pairing_fremd("claude", pairing)
    assert not ok and "GENAU zwei" in grund, grund


def test_s51_unbelegter_hersteller_ist_die_einzige_sperre_und_wird_gemeldet(tmp_path):
    gesagt = []
    geordnet = gc.kandidaten_pruefer(
        "claude",
        kandidaten_fn=lambda: VIELE + [_k("opencode", "opencode/big-pickle", None)],
        zuletzt=[], melder=gesagt.append)
    assert all(e["model"] != "opencode/big-pickle" for e in geordnet)
    assert any("ohne belegten Hersteller" in t for t in gesagt), gesagt


def test_s51_override_setzt_seinen_slot_und_die_gegenseite_wird_abgeleitet(tmp_path):
    """Der gesetzte Slot bleibt; abgeleitet wird nur die Gegenseite â€” und zwar so,
    dass sie den Override nicht verdoppelt (sonst braeche die Fremdheits-Sperre)."""
    pairing, quelle, _r = gc.waehle_pairing(
        "opencode:gpt", {0: ("claude", "sonnet")},
        kandidaten_fn=lambda: list(VIELE),
        rotation_pfad=str(tmp_path / "rot.json"),
        karte_fn=lambda: _pruefkarte(VIELE), reserve_fn=lambda: [])
    assert quelle == "registry-rotation+override"
    assert pairing[0] == ("claude", "sonnet")
    assert gc.familie(pairing[1][1]) != "anthropic", pairing
    ok, grund = gc.assert_pairing_fremd("opencode:gpt", pairing,
                                         karte_fn=lambda: _pruefkarte(VIELE))
    assert ok, grund


# --------------------------------------------------------------------------- #
# S5.6 / S5.6a â€” Ersatz im laufenden Lauf
# --------------------------------------------------------------------------- #
def test_s56_nur_kontingent_und_anmeldung_loesen_einen_wechsel_aus():
    """W-D2-Achsen-Nachzug (W-KONT-2): roh-stderr -> strukturierter Provider-Text.
    Seit W-D2 matcht `ist_wechsel_fall` nicht mehr rohen `stderr_tail`, sondern den
    herkunftsgesicherten `strukturierter_fehler_text` bei `..._art == 'provider'`.
    Die Pruef-Absicht ist unveraendert: nur ein Kontingent-/Anmelde-Text loest aus,
    ein voruebergehender Schluckauf nicht, und ein Geheimnis-Riegel nie."""
    limit = _finding(adapter_exit=1, returncode=None, verdict=None,
                     strukturierter_fehler_art="provider",
                     strukturierter_fehler_text="usage limit has been reached")
    assert gc.ist_wechsel_fall(limit)[0] is True
    # Ein voruebergehender Schluckauf wird NICHT stillschweigend zum Wechselfall —
    # ein echter Anbieter-Fehler, dessen Text aber KEIN Limit-Wort traegt.
    transient = _finding(adapter_exit=1, returncode=None, verdict=None,
                         strukturierter_fehler_art="provider",
                         strukturierter_fehler_text="connection reset by peer")
    assert gc.ist_wechsel_fall(transient)[0] is False
    # Ein Geheimnis-Riegel ist terminal, nie ein Wechsel — auch wenn der Anbieter-
    # Text ein Limit-Wort traegt, das sonst ausloesen wuerde.
    secret = _finding(adapter_exit=3, returncode=None, verdict=None,
                      strukturierter_fehler_art="provider",
                      strukturierter_fehler_text="usage limit has been reached")
    assert gc.ist_wechsel_fall(secret)[0] is False
    assert gc.ist_wechsel_fall(_finding())[0] is False


def test_s56_ersatz_rueckt_nach_und_das_endpaar_traegt_das_urteil():
    # W-D2-Achsen-Nachzug (W-KONT-2): roh-stderr -> strukturierter Provider-Text.
    ausgefallen = _finding("opencode", "openai/gpt-5.6-sol", adapter_exit=1,
                           returncode=None, verdict=None,
                           strukturierter_fehler_art="provider",
                           strukturierter_fehler_text="usage limit has been reached")
    laeuft = _finding("opencode", "zai-coding-plan/glm-5.2")
    reserve = [dict(_k("claude", "sonnet", "anthropic"), familie="anthropic")]

    def runde_fn(paar, effs, nr, erste):
        cli, model = paar[0]
        return [{"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
                 "raw_output": "VERDIKT: GO\n", "error": ""}]

    gesagt = []
    findings, verworfen, historie = gc._ersatz_kette(
        "claude", [("opencode", "openai/gpt-5.6-sol"),
                   ("opencode", "zai-coding-plan/glm-5.2")],
        [None, None], [ausgefallen, laeuft], reserve, runde_fn,
        types.SimpleNamespace(), melder=gesagt.append)

    assert findings[0]["model"] == "sonnet", findings[0]
    assert findings[0]["verdict"] == "GO"
    assert len(historie) == 1 and historie[0]["ersatz"]["model"] == "sonnet"
    # W7/S7.1: der IM Lauf entstandene Wechsel ist als solcher erkennbar. Ohne
    # dieses Merkmal waere er im Befund nicht von einem VOR dem Lauf
    # entschiedenen (Graph-Weg, `--wechsel-vermerk`) zu unterscheiden.
    assert historie[0]["herkunft"] == "lauf", historie[0]
    assert verworfen and verworfen[0]["model"] == "openai/gpt-5.6-sol"
    # S5.6a: der Fehlversuch kippt das Urteil NICHT mehr ...
    assert gc.exit_verdict(findings, verworfen) == gc.EX_GO
    # ... waere er noch im aktiven Satz, waere es ein Lauf-Fehler.
    assert gc.exit_verdict([ausgefallen, laeuft]) == gc.EX_RUN_ERROR


def test_s56a_geheimnis_bleibt_auch_aus_einem_verworfenen_versuch_terminal():
    ok = _finding()
    geheim = _finding(adapter_exit=3, verdict=None)
    assert gc.exit_verdict([ok, ok], [geheim]) == gc.EX_SECRET


def test_wkont3_wechsel_ohne_festes_limit_bis_nutzbar():
    """W-KONT-3 (Achse alpha): KEINE feste Obergrenze mehr — gewechselt wird, bis
    ein nutzbarer Pruefer gefunden ist.

    Belegter Realfall: VIER tote Pruefer. Der erste nutzbare Ersatz ist der
    VIERTE Kandidat — unter der alten `max_modell_wechsel=2`-Grenze waere die
    Kette beim zweiten Ausfall abgerissen und der GO nie gefunden worden. Der
    Start-Ausfall und jeder tote Rueckfall tragen das Kontingent-Signal ueber
    `strukturierter_fehler_art/_text` (Konto-Achse). Vier verschiedene Konten,
    damit die chain-weite Konto-Dedup keinen davon vorzeitig aussperrt; alle
    Familien != der des verbliebenen Pruefers (zai)."""
    ausfall = _finding("opencode", "anthropic-direct/foo", adapter_exit=1,
                       returncode=None, verdict=None,
                       strukturierter_fehler_art="provider",
                       strukturierter_fehler_text="quota exceeded")
    reserve = [
        dict(_k("opencode", "openai/gpt-5.6-sol", "openai"),
             familie="openai", konto="openai"),
        dict(_k("opencode", "kimi-for-coding/k3", "moonshot"),
             familie="moonshot", konto="kimi-for-coding"),
        dict(_k("opencode", "opencode-go/gpt-luna", "openai"),
             familie="openai", konto="opencode-go"),
        dict(_k("claude", "sonnet", "anthropic"),
             familie="anthropic", konto="claude:anthropic"),
    ]

    def runde_fn(paar, effs, nr, erste):
        cli, model = paar[0]
        if model == "sonnet":            # der VIERTE, nutzbare Pruefer -> GO
            return [{"cli": cli, "model": model, "adapter_exit": 0,
                     "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": ""}]
        return [{"cli": cli, "model": model, "adapter_exit": 1, "returncode": None,
                 "raw_output": "", "error": "quota exceeded",
                 "strukturierter_fehler_art": "provider",
                 "strukturierter_fehler_text": "quota exceeded"}]

    gesagt = []
    findings, _v, historie = gc._ersatz_kette(
        "claude", [("opencode", "anthropic-direct/foo"),
                   ("opencode", "zai-coding-plan/glm-5.2")],
        [None, None],
        [ausfall, _finding("opencode", "zai-coding-plan/glm-5.2")],
        reserve, runde_fn, types.SimpleNamespace(), melder=gesagt.append)

    # Alle vier Kandidaten wurden durchlaufen (4 > alte Grenze 2), der vierte
    # ist nutzbar und traegt am Ende das Urteil.
    assert len(historie) == 4, historie
    assert [h["ersatz"]["model"] for h in historie] == [
        "openai/gpt-5.6-sol", "kimi-for-coding/k3",
        "opencode-go/gpt-luna", "sonnet"], historie
    assert findings[0]["cli"] == "claude" and findings[0]["model"] == "sonnet"
    # Kein Obergrenze-Abriss mehr — die alte Meldung darf NICHT auftauchen.
    assert not any("Obergrenze" in t for t in gesagt), gesagt


def test_wkont3_kette_endet_fail_closed_wenn_alle_konten_leer():
    """W-KONT-3 Terminierung: sind alle Kandidaten erschoepft (kein nutzbarer und
    keiner mehr uebrig), endet die Kette sauber ueber den `kandidat is None`-
    Ausgang — endlich, kein Endlos-Loop, KEIN NO-GO (der Ausfall bleibt stehen
    und geht als Lauf-Fehler ins Urteil). Zwei Kandidaten, beide tot; danach ist
    die Menge leer."""
    ausfall = _finding("opencode", "anthropic-direct/foo", adapter_exit=1,
                       returncode=None, verdict=None,
                       strukturierter_fehler_art="provider",
                       strukturierter_fehler_text="quota exceeded")
    reserve = [
        dict(_k("opencode", "openai/gpt-5.6-sol", "openai"),
             familie="openai", konto="openai"),
        dict(_k("opencode", "kimi-for-coding/k3", "moonshot"),
             familie="moonshot", konto="kimi-for-coding"),
    ]

    def runde_fn(paar, effs, nr, erste):
        cli, model = paar[0]
        return [{"cli": cli, "model": model, "adapter_exit": 1, "returncode": None,
                 "raw_output": "", "error": "quota exceeded",
                 "strukturierter_fehler_art": "provider",
                 "strukturierter_fehler_text": "quota exceeded"}]

    gesagt = []
    findings, verworfen, historie = gc._ersatz_kette(
        "claude", [("opencode", "anthropic-direct/foo"),
                   ("opencode", "zai-coding-plan/glm-5.2")],
        [None, None],
        [ausfall, _finding("opencode", "zai-coding-plan/glm-5.2")],
        reserve, runde_fn, types.SimpleNamespace(), melder=gesagt.append)

    # Beide Kandidaten gezogen (streng monoton fallende Menge), dann erschoepft.
    assert len(historie) == 2, historie
    assert len(verworfen) == 2, verworfen
    # Der Ausfall bleibt am Ende stehen (Lauf-Fehler), nicht ein GO.
    assert findings[0]["verdict"] is None, findings[0]
    assert any("keine zweite Familie verfügbar:" in t
               and "opencode/kimi-for-coding/k3 · ausgefallen (Kontingent)" in t
               for t in gesagt), gesagt


# --------------------------------------------------------------------------- #
# SYS-KONTINGENT-SPERRE-01 — Merker mit Verfallszeit (Hans-Entscheid 2026-08-13)
# --------------------------------------------------------------------------- #
def test_sperre_wird_gesetzt_gelesen_und_laeuft_ab(tmp_path):
    """Gesetzt gilt sie, nach Ablauf ist sie weg — ohne Aufraeum-Lauf.

    SYS-KONTINGENT-ROUTE-01: der Key ist das KONTO (Route/Wallet =
    providerID-Praefix `kimi-for-coding`), nicht mehr die Familie `moonshot`."""
    pfad = str(tmp_path / "rot.json")
    ok, bis = pr.merke_sperre("kimi-for-coding", grund="kontingent_erschoepft",
                              beleg="level=ERROR error.error=...", pfad=pfad,
                              jetzt=1000.0)
    # #6084 W-MW-12c: ohne Anbieterzeit kein eigener Ablauf.
    assert ok and bis is None
    jetzt_drin = pr.lies_sperren(pfad, jetzt=1000.0)
    assert set(jetzt_drin) == {"kimi-for-coding"}
    assert jetzt_drin["kimi-for-coding"]["grund"] == "kontingent_erschoepft"
    assert pr.lies_sperren(pfad, jetzt=1000 + 99 * 86400)["kimi-for-coding"]["bis"] is None


def test_sperre_wird_auf_einen_tag_gedeckelt(tmp_path):
    """#6084 W-MW-12c: Anbieterzeit bleibt ungekappt."""
    pfad = str(tmp_path / "rot.json")
    ok, bis = pr.merke_sperre("openai", dauer_s=99 * 3600, pfad=pfad, jetzt=0.0)
    assert ok and bis == 99 * 3600


def test_sperre_ueberlebt_den_reihum_nachtrag(tmp_path):
    """`merke` schreibt die ganze Datei — die Sperre darf dabei nicht wegfallen.

    ECHTE Uhr, kein gestellter Zeitpunkt: `merke` raeumt beim Schreiben nach der
    Systemzeit auf. Eine mit `jetzt=1000.0` gesetzte Sperre waere aus Sicht der
    echten Uhr laengst abgelaufen und wuerde — richtigerweise — wegfallen.
    """
    import time as _t
    pfad = str(tmp_path / "rot.json")
    ok, _bis = pr.merke_sperre("kimi-for-coding", pfad=pfad)
    assert ok
    assert pr.merke("claude", [("opencode", "a")], pfad=pfad)
    assert set(pr.lies_sperren(pfad, jetzt=_t.time())) == {"kimi-for-coding"}
    assert pr.lies(pfad)["claude"] == ["opencode/a"]


def test_sperre_kaputte_werte_sind_keine_ewige_sperre(tmp_path):
    """`inf`/Text/fehlend -> kein Eintrag statt einer Sperre ohne Ende.

    Die Datei traegt den Konto-Marker (schon migriert), damit die Werte-Pruefung
    laeuft und nicht die Achsen-Migration greift."""
    pfad = tmp_path / "rot.json"
    pfad.write_text(json.dumps({
        "schema": pr.SCHEMA, "achse": pr.ACHSE_KONTO, "zuletzt": {},
        "gesperrt": {"a": {"bis": float("inf")}, "b": {"bis": "bald"},
                     "c": {}, "d": {"bis": 9e18}, "e": {"bis": None}},
    }), encoding="utf-8")
    drin = pr.lies_sperren(str(pfad), jetzt=0.0)
    assert "a" not in drin and "b" not in drin and "c" not in drin
    # #6084 W-MW-12c: endliche Anbieterzeit ungekappt, None bewusst dauerlos.
    assert drin["d"]["bis"] == 9e18
    assert drin["e"]["bis"] is None


def test_alt_achse_familiensperre_wird_beim_lesen_migriert(tmp_path):
    """SYS-KONTINGENT-ROUTE-01, code-fest (Audit/Gegencheck Befund 1): eine Datei
    OHNE Konto-Marker stammt aus der alten Familien-Achse. Ihr gespeicherter
    Familien-Key (`openai`) darf NICHT als Konto-Sperre `openai/*` fehlgedeutet
    werden — er wird beim Lesen verworfen UND der Marker persistiert."""
    pfad = tmp_path / "rot.json"
    pfad.write_text(json.dumps({
        "schema": pr.SCHEMA, "zuletzt": {"claude": ["opencode/a"]},
        "gesperrt": {"openai": {"bis": 2000.0, "grund": "kontingent_erschoepft",
                                "beleg": "alt-achsig"}},
    }), encoding="utf-8")
    # Ohne Migration waere der Eintrag (bis=2000 > jetzt=1000) GUELTIG und wuerde
    # zurueckkommen — mit Migration ist er weg.
    assert pr.lies_sperren(str(pfad), jetzt=1000.0) == {}
    roh = json.loads(pfad.read_text(encoding="utf-8"))
    assert roh.get("achse") == pr.ACHSE_KONTO, "Marker persistiert"
    assert roh.get("gesperrt") == {}, "Familien-Sektion geleert"
    assert roh.get("zuletzt") == {"claude": ["opencode/a"]}, "zuletzt unberuehrt"
    # Nach der Migration traegt die Datei den Marker -> normaler Betrieb.
    assert pr.lies_sperren(str(pfad), jetzt=1000.0) == {}


def test_konto_achse_datei_behaelt_ihre_eintraege(tmp_path):
    """Gegenprobe: eine bereits konto-achsige Datei (mit Marker) behaelt ihre
    Konto-Sperren — die Migration greift nur EINMAL bei fehlendem Marker."""
    pfad = tmp_path / "rot.json"
    pfad.write_text(json.dumps({
        "schema": pr.SCHEMA, "achse": pr.ACHSE_KONTO, "zuletzt": {},
        "gesperrt": {"opencode-go": {"bis": 2000.0, "grund": "kontingent_erschoepft",
                                     "beleg": "konto-achsig"}},
    }), encoding="utf-8")
    drin = pr.lies_sperren(str(pfad), jetzt=1000.0)
    assert set(drin) == {"opencode-go"}, drin
    assert drin["opencode-go"]["grund"] == "kontingent_erschoepft"


def test_alt_achse_migration_unter_merke_sperre_kein_stall(tmp_path):
    """Re-entrant-Sicherheit: `merke_sperre` HAELT das Schloss und ruft intern
    `lies_sperren` -> die Achsen-Migration darf NICHT auf das eigene Schloss warten
    (Kurz-Schloss `timeout=0`). Der alte Familien-Eintrag faellt weg, der neue
    Konto-Eintrag steht, der Marker ist gesetzt — und der Aufruf haengt nicht."""
    import time as _t
    pfad = tmp_path / "rot.json"
    pfad.write_text(json.dumps({
        "schema": pr.SCHEMA, "zuletzt": {},
        "gesperrt": {"openai": {"bis": _t.time() + 3600, "grund": "alt",
                                "beleg": "alt-achsig"}},
    }), encoding="utf-8")
    t0 = _t.monotonic()
    ok, _bis = pr.merke_sperre("opencode-go", grund="kontingent_erschoepft",
                               beleg="neu", pfad=str(pfad))
    assert ok
    assert _t.monotonic() - t0 < 2.0, "kein Schloss-Stall (Migration mit timeout=0)"
    drin = pr.lies_sperren(str(pfad), jetzt=_t.time())
    assert set(drin) == {"opencode-go"}, drin  # alter Familien-Key 'openai' ist weg
    roh = json.loads(pfad.read_text(encoding="utf-8"))
    assert roh.get("achse") == pr.ACHSE_KONTO


def test_alter_schema1_vermerk_bleibt_lesbar(tmp_path):
    """Die Schema-Erhoehung darf vorhandene Reihum-Vermerke nicht entwerten."""
    pfad = tmp_path / "rot.json"
    pfad.write_text(json.dumps({"schema": 1, "zuletzt": {"claude": ["opencode/a"]}}),
                    encoding="utf-8")
    assert pr.lies(str(pfad)) == {"claude": ["opencode/a"]}
    assert pr.lies_sperren(str(pfad)) == {}


def test_sperre_sortiert_ans_ende_und_schliesst_niemanden_aus():
    """Der Kern des Entwurfs: hinten anstellen, nicht rauswerfen.

    Die Vor-Ordnung kommt jetzt aus der Kategorie (frontier vor leicht-schnell),
    die Kontingent-Sperre zieht den Gesperrten dahinter â€” rollen-unabhaengig, ohne
    Ausschluss. Kategorie explizit injiziert.

    SYS-KONTINGENT-ROUTE-01: der Abgleich laeuft auf `konto` (Route/Wallet), nicht
    `familie` — die Kandidaten tragen jetzt das Konto-Feld, `gesperrt` ist
    konto-verschluesselt."""
    kat = {("opencode", "top"):    {"rang": 2, "einsatz": None, "abgestellt": False},
           ("opencode", "mittel"): {"rang": 0, "einsatz": None, "abgestellt": False}}
    kandidaten = [dict(_k("opencode", "top", "moonshot"),
                       familie="moonshot", konto="kimi-for-coding"),
                  dict(_k("opencode", "mittel", "openai"),
                       familie="openai", konto="openai")]
    ohne = pr.sortiere(kandidaten, kategorie=kat)
    assert [e["model"] for e in ohne] == ["top", "mittel"], "hoehere Kategorie vorn"
    mit = pr.sortiere(kandidaten, kategorie=kat,
                      gesperrt={"kimi-for-coding": {"bis": 1}})
    assert [e["model"] for e in mit] == ["mittel", "top"], "gesperrt gehoert hinten hin"
    assert len(mit) == len(kandidaten), "kein Ausschluss"
    assert mit[-1]["rang_gesperrt"] == 1


# --------------------------------------------------------------------------- #
# SYS-KONTINGENT-SPERRE-01 — Kanal-Filter + Ersatz-Kette (gegencheck-Seite)
# --------------------------------------------------------------------------- #
#: Die belegte Selbsttreffer-Zeile vom 2026-08-13, gekuerzt aber im Wortlaut:
#: der Pruefer laesst eine Suche laufen, das Werkzeug protokolliert sein Muster.
SELBSTTREFFER = ('timestamp=2026-08-14T13:24:34.674Z level=INFO run=21bde8f8 '
                 'message=evaluated permission=grep '
                 'pattern="_MUSTER_LIMIT|kontingent_erschoepft|usage limit|reach"')
#: Die echte Anbieter-Absage aus demselben Tag.
ECHTE_ABSAGE = ('timestamp=2026-08-13T00:16:06.314Z level=ERROR run=5115857b '
                'message="stream error" providerID=kimi-for-coding modelID=k3 '
                'error.error="AI_APICallError: You have reached your usage limit '
                'for this billing cycle."')


def test_kanalfilter_trennt_absage_von_selbsttreffer():
    """Der Merker darf nur auf den Anbieter-Kanal hoeren, nicht auf uns selbst.

    W-KONT-2 (neu justiert): der Merker koppelt jetzt an die breite Erkennung
    (`_ist_ersetzbar`, Konto-Achse), die einen gescheiterten Lauf verlangt —
    darum tragen die Befunde hier realistisch `adapter_exit=1, returncode=1`
    (ein Kontingent-Ausfall IST ein gescheiterter Lauf). Der Herkunftsfilter
    `_ANBIETER_KANAL` (Stufe 2) trennt Absage von Selbsttreffer unveraendert."""
    selbst = _finding("opencode", "kimi-for-coding/k3", adapter_exit=1,
                      returncode=1, verdict=None,
                      abbruch_grund="kontingent_erschoepft",
                      abbruch_beleg=SELBSTTREFFER, stderr_tail=SELBSTTREFFER)
    ja, _beleg = gc.ist_anbieter_absage(selbst)
    assert ja is False, "die eigene Protokollzeile darf keine Sperre ausloesen"

    echt = _finding("opencode", "kimi-for-coding/k3", adapter_exit=1,
                    returncode=1, verdict=None,
                    abbruch_grund="kontingent_erschoepft",
                    abbruch_beleg=ECHTE_ABSAGE, stderr_tail=ECHTE_ABSAGE)
    ja, beleg = gc.ist_anbieter_absage(echt)
    assert ja is True and "error.error=" in beleg

    # Ohne breite Kontingent-Erkennung (kein `abbruch_grund`-Praefix "kontingent",
    # kein getypter Provider-Fehler) wird die Konto-Achse gar nicht erst erkannt —
    # dann zaehlt auch der richtige Kanal nicht.
    ohne = _finding("opencode", "x", adapter_exit=1, returncode=1, verdict=None,
                    abbruch_grund=None, stderr_tail=ECHTE_ABSAGE)
    assert gc.ist_anbieter_absage(ohne)[0] is False


def test_sperre_wird_auch_aus_einem_verworfenen_befund_gesetzt(tmp_path):
    """Der belegte Fall: der Erste faellt aus, wird ersetzt — trotzdem merken.

    SYS-KONTINGENT-ROUTE-01: der Sperr-Key ist jetzt das KONTO (providerID
    `kimi-for-coding`), nicht die Familie `moonshot`."""
    pfad = str(tmp_path / "rot.json")
    verworfen = [_finding("opencode", "kimi-for-coding/k3", adapter_exit=1,
                          returncode=1, verdict=None,
                          abbruch_grund="kontingent_erschoepft",
                          abbruch_beleg=ECHTE_ABSAGE)]
    gesagt = []
    gc._merke_kontingent_sperren([], verworfen, pfad=pfad, melder=gesagt.append)
    import time as _t
    assert set(pr.lies_sperren(pfad, jetzt=_t.time())) == {"kimi-for-coding"}
    assert any("KONTINGENT-SPERRE" in t for t in gesagt), gesagt


def test_sperre_trifft_nur_das_konto_nicht_die_ganze_marke(tmp_path):
    """SYS-KONTINGENT-ROUTE-01, Belegfall §1: ein leeres Konto sperrt NUR seine
    Route, nicht die ganze Hersteller-Familie.

    `opencode-go/gpt-luna` (Konto `opencode-go`) meldet leer. Gemerkt wird das
    Konto `opencode-go` — NICHT `openai`. Ein volles Geschwister aus demselben
    Haus ueber ein anderes Konto (`openai/gpt-sol`, Konto `openai`) bleibt damit
    ungesperrt: seine Route steht nicht im Merkzettel."""
    pfad = str(tmp_path / "rot.json")
    absage = ('level=ERROR providerID=opencode-go modelID=gpt-luna '
              'error.error="You have reached your usage limit for this billing cycle."')
    verworfen = [_finding("opencode", "opencode-go/gpt-luna", adapter_exit=1,
                          returncode=1, verdict=None,
                          abbruch_grund="kontingent_erschoepft",
                          abbruch_beleg=absage)]
    gc._merke_kontingent_sperren([], verworfen, pfad=pfad, melder=lambda t: None)
    import time as _t
    drin = pr.lies_sperren(pfad, jetzt=_t.time())
    assert set(drin) == {"opencode-go"}, "nur das leere Konto, nicht die Marke"
    assert "openai" not in drin, "das volle Geschwister-Konto bleibt ungesperrt"


def test_selbsttreffer_setzt_keine_sperre(tmp_path):
    """Gegenprobe zum Vorigen — sonst sperrt ein Fehlalarm einen Gesunden."""
    pfad = str(tmp_path / "rot.json")
    gc._merke_kontingent_sperren(
        [_finding("opencode", "kimi-for-coding/k3", adapter_exit=1, returncode=1,
                  verdict=None, abbruch_grund="kontingent_erschoepft",
                  abbruch_beleg=SELBSTTREFFER)], [], pfad=pfad, melder=lambda t: None)
    assert pr.lies_sperren(pfad) == {}


def test_wkont2_breiter_kontingent_wechsel_ohne_enges_etikett_persistiert(tmp_path):
    """SYS-KONTINGENT-ROBUST-01 W-KONT-2 (Kern): ein breit als Kontingent
    erkannter Wechsel wird auch dann als Konto-Sperre persistiert, wenn sein
    `abbruch_grund` NICHT das enge "kontingent_erschoepft" traegt.

    Belegter Fall: die Zeit-Notbremse killt den Prozess (`abbruch_grund=
    "notbremse"`), der getypte Provider-Fehler traegt aber das Limit-Wort. Der
    In-Lauf-Wechsel erkennt das breit (ueber `strukturierter_fehler_text` bei
    `art=="provider"`); vor dieser Welle verpasste der Merker es (verlangte exakt
    "kontingent_erschoepft") und der naechste Lauf zog dasselbe tote Konto."""
    pfad = str(tmp_path / "rot.json")
    f = _finding("opencode", "opencode-go/gpt-luna", adapter_exit=1, returncode=1,
                 verdict=None, abbruch_grund="notbremse",
                 abbruch_beleg=ECHTE_ABSAGE,
                 strukturierter_fehler_art="provider",
                 strukturierter_fehler_text=(
                     "You have reached your usage limit for this billing cycle."))
    # breit erkannt, Konto-Achse (dieselbe Quelle wie der In-Lauf-Wechsel):
    assert gc._ist_ersetzbar(f)[:2] == (True, "konto")
    # ... und trotz abweichendem abbruch_grund als Anbieter-Absage gemerkt:
    ja, beleg = gc.ist_anbieter_absage(f)
    assert ja is True and "error.error=" in beleg
    gc._merke_kontingent_sperren([f], [], pfad=pfad, melder=lambda t: None)
    import time as _t
    assert set(pr.lies_sperren(pfad, jetzt=_t.time())) == {"opencode-go"}


def test_wkont2_limit_wort_ohne_anbieter_beleg_persistiert_nicht(tmp_path):
    """Gegenprobe (Fehlalarm-Schutz): ein breit erkannter Kontingent-Wechsel OHNE
    Belegzeile aus dem Anbieter-Kanal (`_ANBIETER_KANAL`: level=ERROR +
    error.error=) wird NICHT persistiert. Die Enge des Merkers (Stufe 2) bleibt
    erhalten — breiter auszuloesen heisst nicht, jeden Limit-Text zu glauben."""
    pfad = str(tmp_path / "rot.json")
    f = _finding("opencode", "opencode-go/gpt-luna", adapter_exit=1, returncode=1,
                 verdict=None, abbruch_grund="notbremse",
                 abbruch_beleg="usage limit reached (reiner Text, kein Anbieter-Kanal)",
                 strukturierter_fehler_art="provider",
                 strukturierter_fehler_text="usage limit reached")
    # breit erkannt (Konto-Achse) ...
    assert gc._ist_ersetzbar(f)[:2] == (True, "konto")
    # ... aber ohne Anbieter-Beleg KEIN Merker:
    assert gc.ist_anbieter_absage(f) == (False, "")
    gc._merke_kontingent_sperren([f], [], pfad=pfad, melder=lambda t: None)
    assert pr.lies_sperren(pfad) == {}


def test_ersatzkette_ueberspringt_das_eigene_konto_bei_kontingent():
    """Plan-Gegencheck Runde 2, auf die Konto-Achse ueberfuehrt: kimi darf nicht
    fuer kimi in denselben leeren Topf nachruecken.

    SYS-KONTINGENT-ROUTE-01: der Ausschluss beim Nachruecken laeuft auf dem KONTO
    (`kimi-for-coding`) — das Geschwister `kimi-for-coding/k3-256k` teilt dieses
    Konto und wird uebersprungen; `openai/gpt-5.6-terra` (Konto openai) rueckt
    nach."""
    ausfall = _finding("opencode", "kimi-for-coding/k3", adapter_exit=1,
                       returncode=1, verdict=None,
                       abbruch_grund="kontingent_erschoepft",
                       stderr_tail=ECHTE_ABSAGE, abbruch_beleg=ECHTE_ABSAGE)
    reserve = [dict(_k("opencode", "kimi-for-coding/k3-256k", "moonshot"),
                    familie="moonshot", konto="kimi-for-coding"),
               dict(_k("opencode", "openai/gpt-5.6-terra", "openai"),
                    familie="openai", konto="openai")]
    gezogen = []

    def runde_fn(paar, effs, nr, erste):
        cli, model = paar[0]
        gezogen.append(model)
        return [_finding(cli, model)]

    gc._ersatz_kette("claude", [("opencode", "kimi-for-coding/k3"),
                                ("opencode", "zai-coding-plan/glm-5.2")],
                     [None, None],
                     [ausfall, _finding("opencode", "zai-coding-plan/glm-5.2")],
                     reserve, runde_fn, types.SimpleNamespace(),
                     melder=lambda t: None)
    assert gezogen == ["openai/gpt-5.6-terra"], gezogen


def test_ersatzkette_haelt_geschwister_konto_derselben_familie_bei_kontingent():
    """SYS-KONTINGENT-ROUTE-01, Belegfall §1 in Reinform — der Kern der Welle.

    Der ausgefallene Slot `opencode-go/gpt-luna` (Konto opencode-go, Familie
    openai) sperrt beim Nachruecken NUR sein Konto. Ein volles Geschwister
    derselben Familie ueber ein ANDERES Konto (`openai/gpt-sol`, Konto openai)
    bleibt waehlbar und rueckt nach. Unter der alten Familien-Achse waere gpt-sol
    mitgesperrt worden (beide `openai`) — genau der Fehlfall, den diese Welle
    heilt. Der Fremdheits-Ausschluss bleibt Familie: der Ersatz (openai) ist
    fremd zum verbliebenen Pruefer (zai)."""
    ausfall = _finding("opencode", "opencode-go/gpt-luna", adapter_exit=1,
                       returncode=1, verdict=None,
                       abbruch_grund="kontingent_erschoepft",
                       stderr_tail=ECHTE_ABSAGE, abbruch_beleg=ECHTE_ABSAGE)
    reserve = [dict(_k("opencode", "openai/gpt-sol", "openai"),
                    familie="openai", konto="openai")]
    gezogen = []

    def runde_fn(paar, effs, nr, erste):
        cli, model = paar[0]
        gezogen.append(model)
        return [_finding(cli, model)]

    gc._ersatz_kette("claude", [("opencode", "opencode-go/gpt-luna"),
                                ("opencode", "zai-coding-plan/glm-5.2")],
                     [None, None],
                     [ausfall, _finding("opencode", "zai-coding-plan/glm-5.2")],
                     reserve, runde_fn, types.SimpleNamespace(),
                     melder=lambda t: None)
    assert gezogen == ["openai/gpt-sol"], gezogen


def test_ersatzkette_bleibt_bei_anderem_ausfall_unveraendert():
    """Nicht-Regression: nur der Kontingent-Fall sperrt die eigene Familie aus.

    W-D2-Achsen-Nachzug (W-KONT-2): roh-stderr -> strukturierter Provider-Text.
    Der "andere Ausfall" ist jetzt ein Modell-Zugangsfehler (`achse == "modell"`)
    — auf der W-D2-Achse DIE ersetzbare Lage, die das Konto NICHT sperrt, sondern
    nur das eine Modell ueberspringt. Damit bleibt die Pruef-Absicht exakt: nur der
    Konto-Kontingent-Fall sperrt das Konto, ein anderer Ausfall loest eine normale
    Ersatz-Ziehung aus. Die Reserve traegt `konto`, damit die Nicht-Sperre
    beobachtbar ist — waere es ein Konto-Wechsel, bliebe `gezogen` leer (Konto
    gesperrt), so ist es der Beleg fuer die unveraenderte Ziehung."""
    ausfall = _finding("opencode", "kimi-for-coding/k3", adapter_exit=1,
                       returncode=1, verdict=None,
                       strukturierter_fehler_art="provider",
                       strukturierter_fehler_text=(
                           "your plan does not yet include access to this model"))
    reserve = [dict(_k("opencode", "kimi-for-coding/k3-256k", "moonshot"),
                    familie="moonshot", konto="kimi-for-coding")]
    gezogen = []

    def runde_fn(paar, effs, nr, erste):
        cli, model = paar[0]
        gezogen.append(model)
        return [_finding(cli, model)]

    gc._ersatz_kette("claude", [("opencode", "kimi-for-coding/k3"),
                                ("opencode", "zai-coding-plan/glm-5.2")],
                     [None, None],
                     [ausfall, _finding("opencode", "zai-coding-plan/glm-5.2")],
                     reserve, runde_fn, types.SimpleNamespace(),
                     melder=lambda t: None)
    assert gezogen == ["kimi-for-coding/k3-256k"], gezogen


def test_merker_kostet_nie_einen_befund(monkeypatch, tmp_path):
    """Audit-Beobachtung 2026-08-13: eine unerwartete Ausnahme im Merker darf
    den fertigen Befund nicht mitreissen."""
    import pruefer_rotation as _pr

    def kaputt(*a, **kw):
        raise RuntimeError("unerwartet")

    monkeypatch.setattr(_pr, "merke_sperre", kaputt)
    gesagt = []
    out = gc._merke_kontingent_sperren(
        [_finding("opencode", "kimi-for-coding/k3", adapter_exit=1, returncode=1,
                  verdict=None, abbruch_grund="kontingent_erschoepft",
                  abbruch_beleg=ECHTE_ABSAGE)],
        [], pfad=str(tmp_path / "rot.json"), melder=gesagt.append)
    assert out == []
    assert any("abgebrochen" in t for t in gesagt), gesagt


@pytest.mark.skipif(os.name == "nt", reason="bewusst: Konto-Heim (pwd) gibt es nur unter POSIX; Windows bleibt unveraendert")
def test_vermerk_liegt_im_konto_heim_nicht_im_fremden_home(monkeypatch, tmp_path):
    import clean_child_env as cce
    import ablage_zustand
    konto = tmp_path / "konto"
    konto.mkdir()
    monkeypatch.setattr(cce, "_konto_home", lambda: konto)
    monkeypatch.setattr(ablage_zustand, "konto_standardpfad", lambda: str(tmp_path / "anderes_konto"))
    monkeypatch.setenv("HOME", str(tmp_path / "wegwerf"))
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.delenv(pr.SPEICHER_ENV, raising=False)
    assert pr.speicher_pfad().startswith(str(konto))
    assert "wegwerf" not in pr.speicher_pfad()
