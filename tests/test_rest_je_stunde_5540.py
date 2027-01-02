"""6a: falscher Rest, Nachsortierung und verlorene Kontowerte werden sichtbar.

Verify RED: Beispiel 1 muss vor dem Bau scheitern: der Name gewinnt statt
80 / 10 Stunden. Keine echten Anbieter-Aufrufe; nur Leser-/Registry-Grenzen.
"""
from datetime import datetime, timedelta, timezone

import pytest

import eskalation as es
import gegencheck as gc
import kontingent_stand as ks
import modellkarte as mk
import model_registry as mr
import pruefer_rotation as pr

JETZT = datetime(2030, 1, 1, tzinfo=timezone.utc)


def zeile(prozent=20, stunden=10, *, anbieter="ChatGPT/Codex", alt=0):
    return dict(anbieter=anbieter, fenster="Woche", prozent=prozent,
                stand=(JETZT - timedelta(hours=alt)).isoformat(),
                reset=None if stunden is None else (JETZT + timedelta(hours=stunden)).isoformat())


def stand(*zeilen, kurz=()):
    return dict(lesbar=True, hinweis="", konten=[], anbieter=list(zeilen), kurze_fenster=list(kurz))


@pytest.fixture
def welt(monkeypatch, tmp_path):
    paare = [("pi", "openai/a"), ("opencode", "deepseek/z")]
    karte = {p: dict(rang=1, klein=False, freigabe=frozenset({"bau", "pruefung", "routing", "recon"}),
                     basismodell=p[1], einsatz=None, abgestellt=False) for p in paare}
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: karte)
    monkeypatch.setattr(es, "_bau_freigabe_quelle", lambda: {p: u["freigabe"] for p, u in karte.items()})
    monkeypatch.setattr(gc, "familie", lambda m: "openai" if m == paare[0][1] else "deepseek")
    monkeypatch.setattr(gc, "konto", lambda m, cli=None: "openai" if m == paare[0][1] else "opencode-go")
    monkeypatch.setattr(mr, "hersteller", lambda m: (gc.familie(m), "Testkarte"))
    monkeypatch.setattr(pr, "speicher_pfad", lambda: str(tmp_path / "rotation.json"))
    monkeypatch.setattr(ks, "lies", lambda **kw: pytest.fail("Kein weiterer Abruf"))
    bewerte = ks.bewerte
    monkeypatch.setattr(ks, "bewerte", lambda s, c, m, k, **kw: bewerte(s, c, m, k, jetzt=JETZT))
    daten = stand(zeile(90, 100), zeile(20, 10, anbieter="opencode-go"),
                  dict(zeile(20, 10, anbieter="opencode-go"), fenster="Monat"))

    def reihe(rolle="worker", **kw):
        return es.wahl_reihe(rolle, kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in paare],
                             kontingent=daten, melder=lambda _: None, **kw)
    return paare, karte, daten, reihe


def test_beispiel_1_mehr_rest_je_stunde_gewinnt(welt):
    paare, _, _, reihe = welt
    r = reihe()
    assert (r.wahlen[0].cli, r.wahlen[0].model) == paare[1]
    assert r.eintraege[0]["rest_je_stunde"] == 8
    assert r.eintraege[0]["rest_prozent"] == 80
    assert ks.zeitpunkt(r.eintraege[0]["rest_bis"]) == JETZT + timedelta(hours=10)
    assert r.eintraege[0]["menge"] == "bekannt"


@pytest.mark.parametrize("ohne_rang", [False, True], ids=["mit_rang", "ohne_rang"])
@pytest.mark.parametrize("messung", ["juenger", "aelter", "fehlend"])
def test_juengere_messung_hebt_leer_merker_in_gemeinsamer_ordnung_auf(welt, monkeypatch, messung, ohne_rang):
    """Fehler: sortiere ueberschreibt den wirksamen Rang mit dem alten Merker."""
    paare, _, daten, reihe = welt
    # Derselbe Merker fuer den reststaerkeren Zugang, nur die Messung wechselt.
    seit = (JETZT - timedelta(hours=1)).timestamp()
    sperren = {"opencode-go": {"grund": "kontingent_erschoepft", "seit": seit, "bis": None}}
    monkeypatch.setattr(pr, "_lies_roh", lambda *a: {"achse": pr.ACHSE_KONTO, "gesperrt": sperren})
    if messung == "aelter":
        for z in daten["anbieter"][1:]:
            z["stand"] = (JETZT - timedelta(hours=2)).isoformat()
    elif messung == "fehlend":
        daten["anbieter"] = daten["anbieter"][:1]
    if ohne_rang:
        kandidaten = es.kandidaten

        def ohne_rangfelder(*args, **kwargs):
            liste = kandidaten(*args, **kwargs)
            for k in liste:
                del k["rang_sperre"]
                del k["rang_gesperrt"]
            return liste

        monkeypatch.setattr(es, "kandidaten", ohne_rangfelder)
    aus = reihe()
    assert len(aus.wahlen) == 2  # auch der Leer-Merker schliesst nicht aus
    erwartet = paare[::-1] if messung == "juenger" else paare
    assert [(w.cli, w.model) for w in aus.wahlen] == erwartet
    kandidat = next(k for k in aus.eintraege if k["konto"] == "opencode-go")
    assert kandidat["rang_sperre"] == (0 if messung == "juenger" else 2)
    assert kandidat["rang_gesperrt"] == (0 if messung == "juenger" else 1)


def test_beispiel_2_volles_kurzfenster_faellt_aus(welt):
    paare, _, daten, reihe = welt
    daten["kurze_fenster"] = [zeile(100, 2, anbieter="opencode-go")]
    r = reihe()
    assert [w.model for w in r.wahlen] == [paare[0][1]]
    assert r.statistik["kontingent_leer"][0][3] == JETZT + timedelta(hours=2)


@pytest.mark.parametrize("kurz", [False, True])
def test_altes_volles_fenster_sperrt_bis_zum_reset(welt, kurz):
    """Fehler: nach 24 h wird ein noch nicht erneuertes volles Konto waehlbar."""
    paare, _, daten, reihe = welt
    voll = zeile(100, 8, anbieter="opencode-go", alt=30)
    if kurz:
        voll["fenster"] = "5 Stunden"
        daten["kurze_fenster"] = [voll]
    else:
        daten["anbieter"][1] = voll
    w = ks.bewerte(daten, *paare[1], "opencode-go", jetzt=JETZT)
    assert w["status"] == "leer" and not w["hinten"]
    assert ks.zeitpunkt(w["bis"]) == JETZT + timedelta(hours=8)
    assert ks.zeitpunkt(w["stand"]) == JETZT - timedelta(hours=30)
    aus = reihe()
    assert [w.model for w in aus.wahlen] == [paare[0][1]]
    assert aus.statistik["kontingent_leer"][0][3] == JETZT + timedelta(hours=8)


@pytest.mark.parametrize("kurz", [False, True], ids=["lang", "kurz"])
@pytest.mark.parametrize("fall", ["dublette", "ueberzug"])
def test_dublette_und_ueberzug_sperren_weiter(welt, kurz, fall):
    """Fehler: Dubletten/101 Prozent heben eine bekannte Leer-Sperre auf."""
    paare, _, daten, reihe = welt
    voll = zeile(100 if fall == "dublette" else 101, 2, anbieter="opencode-go")
    if kurz:
        voll["fenster"] = "5 Stunden"
    zeilen = [dict(voll, prozent=20), voll] if fall == "dublette" else [voll]
    if kurz:
        daten["kurze_fenster"] = zeilen
    else:
        daten["anbieter"][1:] = zeilen + [dict(voll, fenster="Monat", prozent=20)]
    original = [dict(z) for z in zeilen]
    wert = ks.bewerte(daten, *paare[1], "opencode-go", jetzt=JETZT)
    assert wert["status"] == "leer" and not wert["hinten"]
    assert ks.zeitpunkt(wert["bis"]) == JETZT + timedelta(hours=2)
    assert wert["hinweis"] == ("" if kurz else ks.FENSTER_HINWEIS)
    if not kurz:
        assert wert["menge"] == "bekannt"
        assert wert["rest_prozent"] == 0 and wert["rest_je_stunde"] == 0
    aus = reihe()
    assert [w.model for w in aus.wahlen] == [paare[0][1]]
    assert aus.statistik["kontingent_leer"][0][3] == JETZT + timedelta(hours=2)
    assert zeilen == original


def test_beispiel_4_schwerer_bau_einstufung_vor_rest(welt):
    paare, karte, _, reihe = welt
    karte[paare[0]]["rang"] = 2
    assert reihe("bauer").wahlen[0].model == paare[0][1]


def test_beispiel_5_normaler_bau_einstufung_vor_rest(welt):
    paare, karte, _, reihe = welt
    karte[paare[0]]["rang"] = 2
    assert reihe("bauer", anspruch="normal").wahlen[0].model == paare[0][1]


def test_knappstes_langes_fenster_zaehlt():
    w = ks.bewerte(stand(zeile(20, 10), dict(zeile(40, 100), fenster="Monat")), "pi", "openai/a", "openai", jetzt=JETZT)
    assert w["menge"] == "bekannt"
    assert w["rest_je_stunde"] == .6
    assert w["rest_prozent"] == 60
    assert ks.zeitpunkt(w["rest_bis"]) == JETZT + timedelta(hours=100)


@pytest.mark.parametrize("luecke", [zeile(None), zeile(stunden=None), zeile(stunden=0)])
def test_fehlende_werte_sind_weder_null_noch_voll(luecke):
    w = ks.bewerte(stand(zeile(), dict(luecke, fenster="Monat")), "pi", "openai/a", "openai", jetzt=JETZT)
    assert w["menge"] == "unvollstaendig"
    assert w["rest_je_stunde"] == 8
    w = ks.bewerte(stand(luecke), "pi", "openai/a", "openai", jetzt=JETZT)
    assert w["menge"] == "fehlend"
    assert all(w[f] is None for f in ("rest_je_stunde", "rest_prozent", "rest_bis"))


@pytest.mark.parametrize("messpunkt", [None, (JETZT + timedelta(hours=1)).isoformat()],
                         ids=["fehlt", "zukunft"])
@pytest.mark.parametrize("teilweise", [False, True], ids=["ein_fenster", "zwei_fenster"])
def test_ungueltiger_messzeitpunkt_ist_kein_bekannter_rest(welt, messpunkt, teilweise):
    """Fehler: ungueltig gemessener grosser Rest verdraengt gueltigen kleinen."""
    paare, _, daten, reihe = welt
    ungueltig = zeile(20, 10, anbieter="opencode-go")
    ungueltig["stand"] = messpunkt
    daten["anbieter"][1:] = [ungueltig]
    if teilweise:
        daten["anbieter"].append(dict(zeile(40, 100, anbieter="opencode-go"), fenster="Monat"))
    wert = ks.bewerte(daten, *paare[1], "opencode-go", jetzt=JETZT)
    assert wert["status"] == "ungewiss"
    assert wert["menge"] == ("unvollstaendig" if teilweise else "fehlend")
    if teilweise:
        assert wert["rest_je_stunde"] == .6
        assert wert["rest_prozent"] == 60
        assert ks.zeitpunkt(wert["rest_bis"]) == JETZT + timedelta(hours=100)
    else:
        assert all(wert[f] is None for f in ("rest_je_stunde", "rest_prozent", "rest_bis"))
    aus = reihe()
    assert [w.model for w in aus.wahlen] == [paare[0][1], paare[1][1]]
    assert aus.eintraege[0]["menge"] == "bekannt"
    assert aus.eintraege[0]["rest_je_stunde"] == .1
    assert aus.eintraege[1]["menge"] == wert["menge"]


@pytest.mark.parametrize("konto,anbieter", [("commandcode", "Command Code"),
                                             ("opencode-go", "opencode-go")])
@pytest.mark.parametrize("vorhanden", ["Woche", "Monat"])
@pytest.mark.parametrize("zusatz", [False, True])
def test_fehlendes_langes_fenster_ist_unvollstaendig(konto, anbieter, vorhanden, zusatz):
    """Fehler: eine ganz fehlende Zeile gilt als vollstaendig bekannter Rest."""
    z = dict(zeile(20, 10, anbieter=anbieter), fenster=vorhanden)
    daten = stand(z, zeile(90, 100))
    if zusatz:
        daten["anbieter"].append(dict(zeile(0, 1, anbieter=anbieter), fenster="Zusatz"))
    teil = ks.bewerte(daten, "pi", "test/a", konto, jetzt=JETZT)
    ganz = ks.bewerte(daten, "pi", "openai/a", "openai", jetzt=JETZT)
    assert teil["menge"] == "unvollstaendig"
    assert teil["rest_je_stunde"] == 8
    assert teil["rest_prozent"] == 80
    assert ks.zeitpunkt(teil["rest_bis"]) == JETZT + timedelta(hours=10)
    eingaben = [dict(teil, model="a"), dict(ganz, model="z")]
    assert pr.sortiere(eingaben, rolle="prozess", anspruch="normal", kategorie={})[0]["konto"] == "openai"
    assert ks.bewerte(stand(), "pi", "test/a", konto, jetzt=JETZT)["menge"] == "fehlend"


@pytest.mark.parametrize("konto,anbieter", [("commandcode", "Command Code"),
                                             ("opencode-go", "opencode-go"),
                                             ("openai", "ChatGPT/Codex"),
                                             ("agy", "Agy (Gemini)")])
def test_erwartete_und_zusaetzliche_lange_fenster(konto, anbieter):
    zeilen = [zeile(20, 10, anbieter=anbieter)]
    if konto in ("commandcode", "opencode-go"):
        zeilen.append(dict(zeile(20, 20, anbieter=anbieter), fenster="Monat"))
    zeilen.append(dict(zeile(40, 100, anbieter=anbieter), fenster="Zusatz"))
    w = ks.bewerte(stand(*zeilen), "pi", "agy/gemini-test", konto, jetzt=JETZT)
    assert w["menge"] == "bekannt"
    assert w["rest_je_stunde"] == .6
    assert w["rest_prozent"] == 60
    assert ks.zeitpunkt(w["rest_bis"]) == JETZT + timedelta(hours=100)
    if konto in ("openai", "agy"):
        w = ks.bewerte(stand(zeilen[-1]), "pi", "agy/gemini-test", konto, jetzt=JETZT)
        assert w["menge"] == "unvollstaendig"


def test_konto_ohne_fenstervorgabe_behaelt_bisherige_menge():
    # Ein unregistriertes Konto erhaelt keine erfundene Pflichtfensterliste.
    w = ks._menge([zeile()], JETZT, konto="anderes-konto")
    assert w["menge"] == "bekannt" and w["rest_je_stunde"] == 8
    assert ks._menge([], JETZT, konto="anderes-konto")["menge"] == "fehlend"


@pytest.mark.parametrize("fehler", ["negativ", "ueber_100", "doppelt", "leer", "leerraum",
                                     "reset_ohne_zone", "stand_ohne_zone"])
@pytest.mark.parametrize("teilweise", [False, True])
def test_ungueltige_fenster_sind_fehlende_zahlen(fehler, teilweise, monkeypatch):
    # Audit d0a267c1: Rohzeilen sperren weiter bei Dubletten/101 Prozent;
    # nur negative Mengen fehlen. Unzonierte Zeiten weist der Leser zurueck.
    z = zeile()
    if fehler == "negativ":
        z["prozent"] = -1
    elif fehler == "ueber_100":
        z["prozent"] = 101
    elif fehler in ("leer", "leerraum"):
        z["fenster"] = "" if fehler == "leer" else "  "
    elif fehler == "reset_ohne_zone":
        z["reset"] = (JETZT + timedelta(hours=10)).replace(tzinfo=None).isoformat()
    elif fehler == "stand_ohne_zone":
        z["stand"] = JETZT.replace(tzinfo=None).isoformat()
    zeilen = [z, dict(z, prozent=100)] if fehler == "doppelt" else [z]
    if teilweise:
        zeilen.append(dict(zeile(40, 100), fenster="Monat"))
    daten = stand(*zeilen)
    original = [dict(z) for z in zeilen]
    if fehler in ("reset_ohne_zone", "stand_ohne_zone"):
        monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)
        monkeypatch.setattr(ks, "lesen", lambda **kw: daten)
        gelesen = ks.lies(jetzt=JETZT)
        assert not gelesen["lesbar"]
        assert ks.bewerte(gelesen, "pi", "openai/a", "openai", jetzt=JETZT)["menge"] == "fehlend"
    else:
        w = ks.bewerte(daten, "pi", "openai/a", "openai", jetzt=JETZT)
        voll = fehler in ("ueber_100", "doppelt")
        assert w["status"] == ("leer" if voll else "ok")
        assert not w["hinten"]
        assert ks.zeitpunkt(w["bis"]) == (JETZT + timedelta(hours=10) if voll else None)
        assert w["prozent"] == (100 if fehler == "doppelt" else z["prozent"])
        if fehler == "negativ":
            assert w["menge"] == ("unvollstaendig" if teilweise else "fehlend")
            assert w["rest_je_stunde"] == (.6 if teilweise else None)
            assert w["rest_prozent"] == (60 if teilweise else None)
        else:
            # Leere Namen ersetzen nicht die erwartete Woche, ihre Zahlen
            # bleiben aber ebenso wie beide Dubletten im Minimum wirksam.
            assert w["menge"] == ("unvollstaendig" if fehler in ("leer", "leerraum") else "bekannt")
            assert w["rest_je_stunde"] == (0 if voll else .6 if teilweise else 8)
            assert w["rest_prozent"] == (0 if voll else 60 if teilweise else 80)
        erwarteter_reset = None if fehler == "negativ" and not teilweise else (
            JETZT + timedelta(hours=100 if teilweise and not voll else 10))
        assert ks.zeitpunkt(w["rest_bis"]) == erwarteter_reset
    assert daten["anbieter"] == original  # Gemeinsam gelesener Stand bleibt unveraendert.


@pytest.mark.parametrize("fehler", ["negativ", "ueber_100", "doppelt", "leer", "reset_ohne_zone"])
def test_ungueltiges_kurzfenster_erfindet_keine_sperre(fehler, monkeypatch):
    # Audit d0a267c1: voller Rohstand sperrt auch bei Dubletten/101/leeren
    # Namen; negative Zahl sperrt nicht. Zeitzonen prueft die Lesergrenze.
    z = dict(zeile(100, 2), fenster="5 Stunden")
    if fehler == "negativ":
        z["prozent"] = -1
    elif fehler == "ueber_100":
        z["prozent"] = 101
    elif fehler == "leer":
        z["fenster"] = ""
    elif fehler == "reset_ohne_zone":
        z["reset"] = (JETZT + timedelta(hours=2)).replace(tzinfo=None).isoformat()
    kurze = [z, dict(z)] if fehler == "doppelt" else [z]
    daten = stand(zeile(), kurz=kurze)
    if fehler == "reset_ohne_zone":
        monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)
        monkeypatch.setattr(ks, "lesen", lambda **kw: daten)
        assert not ks.lies(jetzt=JETZT)["lesbar"]
    else:
        w = ks.bewerte(daten, "pi", "openai/a", "openai", jetzt=JETZT)
        assert w["status"] == ("ok" if fehler == "negativ" else "leer")
        assert not w["hinten"]
        assert ks.zeitpunkt(w["bis"]) == (None if fehler == "negativ" else JETZT + timedelta(hours=2))
        assert w["menge"] == "bekannt" and w["rest_je_stunde"] == 8
        assert w["hinweis"] == ""


# Je Glied ein Gegensatz: das fruehere gewinnt trotz Vorteil im naechsten.
@pytest.mark.parametrize("glied", ["merker_leer", "aufruf_leer", "reserve", "ersatz", "voll", "bremse",
                                    "bau_aufsicht", "programm", "einstufung", "menge",
                                    "rest", "klein", "pi", "name", "menge_unvollstaendig"])
def test_schluessel_glieder_einzeln(glied):
    a = dict(cli="opencode", model="z", konto="a", menge="bekannt", rest_je_stunde=1)
    b = dict(cli="opencode", model="a", konto="b", menge="bekannt", rest_je_stunde=100)
    kat = {("opencode", "z"): dict(rang=1, klein=False, freigabe={"bau"}),
           ("opencode", "a"): dict(rang=2, klein=True, freigabe={"bau"})}
    kw = dict(rolle="pruefer", kategorie=kat)
    if glied == "merker_leer":
        kw["gesperrt"] = {"b"}
        a["nur_ersatz"] = True
    elif glied == "aufruf_leer":
        kw["gesperrt"] = {"a"}
        kw["gesperrte_konten"] = {"b"}
        a["nur_ersatz"] = True
    elif glied == "reserve":
        b["zen_reserve"] = True
        a["nur_ersatz"] = True
    elif glied == "ersatz":
        b["nur_ersatz"] = True
        a["kontingent_hinten"] = True
    elif glied == "voll":
        b["kontingent_hinten"] = True
        kw["rolle"] = "bauer"
        kat[("opencode", "z")]["freigabe"] = {"bau-aufsicht"}
    elif glied == "bremse":
        kw["gesperrt"] = {"b": {"grund": pr.GRUND_BREMSE}}
        a["kontingent_hinten"] = True
    elif glied == "bau_aufsicht":
        kw["rolle"] = "bauer"
        b["cli"] = "pi"
        kat[("pi", "a")] = kat.pop(("opencode", "a"))
        kat[("pi", "a")]["freigabe"] = {"bau-aufsicht"}
        kw["bevorzugte_cli_nicht"] = "opencode"
    elif glied == "programm":
        b["cli"] = "pi"
        kat[("pi", "a")] = kat.pop(("opencode", "a"))
        kw["bevorzugte_cli_nicht"] = "pi"
    elif glied == "einstufung":
        kat[("opencode", "z")]["rang"] = 3
        a["menge"] = "unvollstaendig"
    else:
        kat[("opencode", "a")]["rang"] = 1
        if glied == "menge":
            b["menge"] = "unvollstaendig"
        elif glied == "menge_unvollstaendig":
            a["menge"], b["menge"] = "unvollstaendig", "fehlend"
        elif glied == "rest":
            a["rest_je_stunde"] = 101
        else:
            a["rest_je_stunde"] = 100
            if glied == "klein":
                kat[("opencode", "z")]["klein"] = True
                kat[("opencode", "a")]["klein"] = False
                b["cli"] = "pi"
                kat[("pi", "a")] = kat.pop(("opencode", "a"))
            else:
                kat[("opencode", "a")]["klein"] = False
                if glied == "pi":
                    a["cli"] = "pi"
                    kat[("pi", "z")] = kat.pop(("opencode", "z"))
                else:
                    a["model"], b["model"] = "a", "z"
    geordnet = pr.sortiere([b, a], **kw)
    assert geordnet[0]["konto"] == "a"
    # Diese zwei Nachbarpaare sind auf gueltigen Daten monoton gekoppelt:
    # Lauf-leer => leer; bekannter Rest >= 0 vor neutraler unbekannter Zahl.
    # Ein Tausch aendert dort nicht die Auswahl, aber den Schluessel-Vertrag
    # fuer wahl_unterschied(). Deshalb auch seine getrennten Felder pruefen.
    if glied == "aufruf_leer":
        assert geordnet[0]["wahl_schluessel"][:2] == (True, False)
    if glied == "menge_unvollstaendig":
        assert geordnet[0]["wahl_schluessel"][8:10] == (1, 0)
        assert "unvollstaendig" in pr.wahl_unterschied(a, b, **kw)
        assert "fehlend" in pr.wahl_unterschied(a, b, **kw)


@pytest.mark.parametrize("rolle", ["prozess", "bauer", "pruefer"])
@pytest.mark.parametrize("anspruch", ["gering", "normal", "hoch"])
def test_einstufung_je_anspruch_und_rolle(rolle, anspruch):
    a = dict(cli="pi", model="z", menge="bekannt", rest_je_stunde=1)
    b = dict(cli="pi", model="a", menge="bekannt", rest_je_stunde=10)
    kat = {("pi", "z"): {"rang": 2}, ("pi", "a"): {"rang": 1}}
    rang_zaehlt = anspruch == "hoch" or anspruch == "normal" and rolle in ("bauer", "pruefer")
    assert pr.sortiere([a, b], rolle=rolle, anspruch=anspruch, kategorie=kat)[0]["model"] == ("z" if rang_zaehlt else "a")


def test_zuletzt_aendert_die_ordnung_nicht(welt):
    _, _, _, reihe = welt
    r = reihe("bauer")
    # Nur den Sieger markieren: die alte Drehung wuerde jetzt den Zweiten nehmen.
    zuletzt = [pr.schluessel(r.wahlen[0].cli, r.wahlen[0].model)]
    assert reihe("bauer", zuletzt=zuletzt).wahlen == r.wahlen


def test_prueferreihe_folgt_derselben_ordnung(welt, monkeypatch):
    paare, karte, daten, reihe = welt
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: karte)
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda *a: (True, ""))
    r = gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in paare],
        kontingent=daten, karte_fn=lambda: karte, melder=lambda _: None)
    assert [k["model"] for k in r] == [k["model"] for k in reihe("pruefer").eintraege]
    assert r[0]["model"] == paare[1][1]
    # Die Rest-Ordnung wird hier innerhalb derselben Ersatzklasse geprueft;
    # den vorgelagerten Familien-Nachrang prueft der eigene Integrationstest.
    r = gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in paare],
        kontingent=daten, karte_fn=lambda: karte, melder=lambda _: None,
        sortier_fn=lambda ks: list(reversed(ks)))
    assert r[0]["model"] == paare[1][1]


@pytest.mark.parametrize("konto_zustand", ["bremse", "voll"])
@pytest.mark.parametrize("nachrang", [True, False])
def test_ersatz_familien_hinter_gebremsten_und_vor_leeren(
        welt, monkeypatch, konto_zustand, nachrang):
    """Fehler: reststarker DeepSeek ueberholt gebremste Regel-Pruefer.

    Auch gemerkt leere Konten behalten Regel vor Ersatz; ohne Konstante
    entscheidet wieder Rest. Keine Anbieterabfrage, echter Pruefer-Wahlweg.
    """
    paare, karte, daten, _ = welt
    normal, deep = paare
    leer = ("opencode", "openai/leer")
    glm = ("opencode", "zai-coding-plan/glm-leer")
    paare.extend([leer, glm])
    for p in (leer, glm):
        karte[p] = dict(karte[normal], basismodell=p[1])
    familien = {normal[1]: "openai", deep[1]: "deepseek",
                leer[1]: "openai", glm[1]: "zai"}
    konten = {normal[1]: "openai", deep[1]: "opencode-go",
              leer[1]: "leer-normal", glm[1]: "leer-ersatz"}
    monkeypatch.setattr(gc, "familie", familien.get)
    monkeypatch.setattr(gc, "konto", lambda m, cli=None: konten[m])
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: karte)
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda *a: (True, ""))
    if not nachrang:
        monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    sperren = {}
    if konto_zustand == "bremse":
        sperren["openai"] = {"grund": pr.GRUND_BREMSE}
    else:
        daten["anbieter"][0] = zeile(100, None)
    sperren.update({k: {"grund": "kontingent_erschoepft"}
                    for k in ("leer-normal", "leer-ersatz")})
    eingaben = dict(kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in paare],
                    kontingent=daten, melder=lambda _: None, _sperren=sperren)
    aus = gc.kandidaten_pruefer("claude", karte_fn=lambda: karte, **eingaben)
    erwartet = [normal, deep, leer, glm] if nachrang else [deep, normal, leer, glm]
    assert [(k["cli"], k["model"]) for k in aus] == erwartet
    assert next(k["rest_je_stunde"] for k in aus if k["model"] == deep[1]) == 8
    if konto_zustand == "voll":
        assert next(k["rest_je_stunde"] for k in aus if k["model"] == normal[1]) is None
    assert ("; nur als Ersatz" in next(k["wahl_grund"] for k in aus
                                      if k["model"] == deep[1])) == nachrang
    # Selbst eine starke Zen-Reserve bleibt hinter normalen Ersatz-Familien.
    zen = ("opencode", "openai/zen")
    familien[zen[1]], konten[zen[1]] = "openai", "zen"
    karte[zen] = dict(karte[normal], rang=99, basismodell=zen[1])
    roh = [dict(cli=c, model=m) for c, m in paare]
    gruppe = gc.familien_kandidaten("claude", roh, [dict(cli=zen[0], model=zen[1])],
        kontingent=daten, karte_fn=lambda: karte, _sperren=sperren)
    assert [(k["cli"], k["model"]) for k in gruppe] == erwartet[:2] + [zen] + erwartet[2:]
    # Auch ein lauflokaler neuer Bremszustand darf diese Gruppen nicht drehen.
    from types import SimpleNamespace
    findings = [dict(cli=normal[0], model=normal[1], adapter_exit=1, returncode=1,
                     raw_output="", abbruch_grund="kontingent_erschoepft")]
    gezogen = []

    def runde(pairing, efforts, runde_nr, parallel, **kw):
        gezogen.extend(pairing)
        return [dict(cli=c, model=m, adapter_exit=0, returncode=0,
                     raw_output="VERDIKT: GO") for c, m in pairing]

    gc._ersatz_kette("claude", [normal], [None], findings, gruppe, runde,
                     SimpleNamespace(pruef_art="plan"), melder=lambda _: None)
    assert gezogen == [deep]


@pytest.mark.parametrize("lang", ["bekannt", "unvollstaendig", "fehlend"])
@pytest.mark.parametrize("kurz", [
    "keine_zeile", "zahl_fehlt", "reset_erreicht", "zeitpunkt_fehlt",
    "zeitpunkt_zukuenftig", "reset_fehlt", "leer", "frei", "gemischt_frei",
])
@pytest.mark.parametrize("rolle,aufgabe", [
    ("worker", "Aufgabenbearbeitung"), ("bauer", "Bauen"), ("pruefer", "Prüfung"),
])
def test_grundsatz_nennt_rest_und_zweiten(welt, rolle, aufgabe, lang, kurz):
    """Fehler: Rest-Entscheid und Folgeplätze verschweigen fehlende Eignungsmessung."""
    paare, karte, _, reihe = welt
    aus = reihe(rolle)
    text = aus.wahlen[0].grund
    if rolle == "pruefer":
        # Die Ersatzbindung entscheidet vor dem Rest; der Hinweis gilt trotzdem.
        assert "10 %" in text and "0,10 je Stunde" in text
        assert f"statt {paare[1][0]}/{paare[1][1]}, weil" in text
    else:
        assert "80 %" in text and "2030-01-01 11:00" in text and "8,00 je Stunde" in text
        assert "statt %s/%s, weil" % paare[0] in text
        assert "Rest je Stunde" in text
    hinweis = f"Für {aufgabe} ist kein freies Modell belegt"
    assert all(hinweis in w.grund for w in aus.wahlen)
    ersatz = "Einstufung von Hand ist nur ungemessener Ersatz, kein Eignungsnachweis"
    assert all(ersatz in w.grund for w in aus.wahlen)
    assert all(ks.FENSTER_HINWEIS in w.grund for w in aus.wahlen)
    assert all(w.grund.startswith(f"Wahl {rolle}: ") for w in aus.wahlen)
    # Auch ein anderer Entscheidungsgrund und eine einzige verbleibende Wahl
    # brauchen denselben Hinweis; die Aufgabenart kommt aus der Lauf-Rolle.
    karte[paare[0]]["rang"] = 2
    assert all(hinweis in w.grund and ersatz in w.grund for w in reihe(rolle).wahlen)
    einzeln = reihe(rolle, ausgeschlossene_modelle=[paare[0][1]]).wahlen[0].grund
    assert hinweis in einzeln and ersatz in einzeln
    # Feste Wahlen ohne Auswahl (Wunsch/Ausnahme/kein rest) bleiben textgleich.
    for freigabe in ("routing", "fester Wunsch", "FREIGABE-AUSNAHME: Test"):
        fest = mk.wahl_grund(rolle, "pi", "openai/a", "openai", None,
                            freigabe=freigabe, platz=1, gesamt=1, ausgeschlossen=[])
        assert fest == (f"Wahl {rolle}: pi/openai/a · Konto openai · Denkstufe Vorgabe · "
                        f"weil {freigabe}, Platz 1 von 1, 0 übersprungen (keine)")
    leer = mk.wahl_grund(rolle, "—", "—", "—", None, freigabe="kein Modell",
                        platz=0, gesamt=0, ausgeschlossen=[], rest={})
    assert hinweis not in leer

    # Derselbe echte Wahlweg: Kurzfenster-Unsicherheit muss unabhaengig
    # von bekanntem, unvollstaendigem oder fehlendem Langrest sichtbar sein.
    daten = welt[2]
    if lang == "unvollstaendig":
        daten["anbieter"][2]["prozent"] = None
    elif lang == "fehlend":
        daten["anbieter"] = daten["anbieter"][:1]
    vorher = ks.bewerte(daten, *paare[1], "opencode-go", jetzt=JETZT)
    z = dict(zeile(20, 2, anbieter="opencode-go"), fenster="5 Stunden")
    if kurz == "zahl_fehlt":
        z["prozent"] = None
    elif kurz == "reset_erreicht":
        z["reset"] = JETZT.isoformat()
    elif kurz == "zeitpunkt_fehlt":
        z["stand"] = None
    elif kurz == "zeitpunkt_zukuenftig":
        z["stand"] = (JETZT + timedelta(hours=1)).isoformat()
    elif kurz == "reset_fehlt":
        z["reset"] = None
    elif kurz == "leer":
        z["prozent"] = 100
    daten["kurze_fenster"] = [] if kurz == "keine_zeile" else [z]
    if kurz == "gemischt_frei":
        daten["kurze_fenster"].insert(0, dict(z, stand=None))
    wert = ks.bewerte(daten, *paare[1], "opencode-go", jetzt=JETZT)
    gemessen = kurz in {"leer", "frei", "gemischt_frei"}
    assert wert["hinweis"] == ("" if gemessen else ks.FENSTER_HINWEIS)
    assert wert["menge"] == lang
    for feld in ("menge", "rest_je_stunde", "rest_prozent", "rest_bis"):
        assert wert[feld] == vorher[feld]
    erwartet = "leer" if kurz == "leer" else vorher["status"]
    assert wert["status"] == erwartet
    aus = reihe(rolle)
    ziel = [w for w in aus.wahlen if (w.cli, w.model) == paare[1]]
    if kurz == "leer":
        assert not ziel  # Die bestehende Sperre bleibt wirksam.
    else:
        assert len(ziel) == 1
        assert ziel[0].grund.count(ks.FENSTER_HINWEIS) == (0 if gemessen else 1)
        assert hinweis in ziel[0].grund and ersatz in ziel[0].grund
    if lang == "fehlend":
        # Claude hat vor PR 2 absichtlich keinen zugeordneten Langrest.
        claude = ks.bewerte(daten, "claude", "claude-x", "claude:anthropic", jetzt=JETZT)
        text = mk.wahl_grund(rolle, "claude", "claude-x", "claude:anthropic", None,
                             freigabe="pruefung", platz=1, gesamt=1,
                             ausgeschlossen=[], rest=claude)
        assert "Rest unbekannt" in text
        assert text.count(ks.FENSTER_HINWEIS) == 1


@pytest.mark.parametrize("stunden,alt,erwartet", [(0, 0, None), (.1, 0, 320), (10, 48, 8)])
def test_reset_untergrenze_und_alter(stunden, alt, erwartet):
    w = ks.bewerte(stand(zeile(stunden=stunden, alt=alt)), "pi", "openai/a", "openai", jetzt=JETZT)
    assert w["rest_je_stunde"] == erwartet


@pytest.mark.parametrize("konto,model", [("claude:anthropic", "claude-x"), ("agy", "agy/claude-x")])
def test_keine_zahl_eines_fremden_kontos(konto, model):
    daten = stand(zeile(anbieter="Agy (Gemini)"))
    daten["konten"] = [dict(zeile(), konto="fremd")]
    w = ks.bewerte(daten, "claude" if konto.startswith("claude") else "agy", model, konto, jetzt=JETZT)
    assert w["menge"] == "fehlend" and w["rest_je_stunde"] is None


def test_anspruch_unbekannt_ist_fehler():
    with pytest.raises(ValueError, match="Anspruch|anspruch"):
        pr.sortiere([], anspruch="mittel")


def test_unvollstaendiger_rest_ordnungsneutral():
    pool = [dict(cli="pi", model=m, menge="unvollstaendig", rest_je_stunde=r)
            for m, r in [("a", 1), ("z", 100)]]
    assert pr.sortiere(pool, kategorie={})[0]["model"] == "a"


def test_gleiches_konto_hat_gleichen_rest(welt, monkeypatch):
    """Fehler: eine weiterlaufende Uhr entscheidet vor klein und Pi/OpenCode."""
    paare, karte, _, reihe = welt
    paare[:] = [("opencode", "openai/a"), ("pi", "openai/a")]
    for p in paare:
        karte[p] = dict(rang=1, klein=False, freigabe={"routing"}, basismodell="a")
    monkeypatch.setattr(gc, "familie", lambda m: "openai")
    monkeypatch.setattr(gc, "konto", lambda m, cli=None: "openai")

    class Uhr(datetime):
        aufrufe = 0

        @classmethod
        def now(cls, tz=None):
            cls.aufrufe += 1
            return (JETZT + timedelta(seconds=cls.aufrufe)).astimezone(tz)

    # Echte Rechnung; nur die Uhr ersetzt. Bewegt sich auch zwischen Wahlen.
    monkeypatch.setattr(ks, "datetime", Uhr)
    monkeypatch.setattr(ks, "bewerte", _ECHTE_BEWERTUNG)
    erste = reihe()
    zweite = reihe()
    assert Uhr.aufrufe == 2  # genau eine Uhrablesung je Wahl
    for r in (erste, zweite):
        assert len({k["rest_je_stunde"] for k in r.eintraege}) == 1
        assert [k["cli"] for k in r.eintraege] == ["pi", "opencode"]
    assert erste.wahlen == zweite.wahlen
    karte[("opencode", "openai/a")]["klein"] = True
    assert reihe().wahlen[0].cli == "opencode"  # klein steht noch vor Pi


_ECHTE_BEWERTUNG = ks.bewerte


@pytest.mark.parametrize("normal_leer", [False, True])
def test_zen_reserve_bleibt_hinter_normalen_zugaengen(welt, monkeypatch, normal_leer):
    """Fehler: Reserve verdraengt freie, aber nicht gemerkt leere Normalzugaenge."""
    paare, karte, daten, _ = welt
    karte[paare[1]]["rang"] = 3  # Reserve staerker und mit mehr freiem Rest
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: karte)
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda *a: (True, ""))
    normal = [dict(cli=paare[0][0], model=paare[0][1])]
    reserve = [dict(cli=paare[1][0], model=paare[1][1])]
    # #6084: Die Messung darf den hier geprueften Leer-Merker nicht entkraeften.
    sperren = {"openai": {"grund": "kontingent_erschoepft", "seit": JETZT.timestamp()}} if normal_leer else {}
    erwartet = list(reversed(paare)) if normal_leer else paare
    kw = dict(kontingent=daten, karte_fn=lambda: karte, _sperren=sperren)
    r = gc.familien_kandidaten("claude", normal, zen=reserve + normal, **kw)
    assert [(k["cli"], k["model"]) for k in r] == erwartet
    grund = pr.wahl_unterschied(r[0], r[1], kategorie=karte, gesperrt=sperren)
    assert grund == ("Konto nicht leer" if normal_leer else "normaler Zugang vor Zen-Reserve")
    assert gc.familien_kandidaten("claude", [], zen=reserve, **kw) == []
    gelesen = []

    def lesen(**kw):
        gelesen.append(True)
        return daten

    monkeypatch.setattr(ks, "lies", lesen)
    r = gc.familien_kandidaten("claude", normal, zen=reserve,
                               karte_fn=lambda: karte, _sperren=sperren)
    assert [(k["cli"], k["model"]) for k in r] == erwartet
    assert gelesen == [True]  # beide Gruppen teilen genau einen Abruf


@pytest.mark.parametrize("ohne_schluessel", [False, True])
@pytest.mark.parametrize("leer", ["frei", "merker", "aufruf"])
def test_ersatzkette_leer_vor_reserveglied(monkeypatch, ohne_schluessel, leer):
    """Fehler: die Kette startet gemerkt leer vor freier Zen-Reserve.

    Auch ohne mitgelieferten Schluessel muessen Leer- und Reserve-Glieder
    vor der Listenposition wirken. Nur die Modell-Laufgrenze wird ersetzt.
    """
    from types import SimpleNamespace
    monkeypatch.setattr(gc, "familie", lambda m: "openai")
    monkeypatch.setattr(gc, "konto", lambda m, cli=None: m)
    monkeypatch.setattr(pr, "_kategorie_quelle", dict)
    monkeypatch.setattr(ks, "lies", lambda **kw: pytest.fail("Kein weiterer Abruf"))
    normal = {"cli": "pi", "model": "normal", "konto": "normal"}
    zen = {"cli": "pi", "model": "zen", "konto": "zen", "zen_reserve": True}
    sperren = {"normal": {"grund": "kontingent_erschoepft"}} if leer == "merker" else {}
    # Absichtlich Reserve zuerst: Position darf kein Ersatz fuer den Rang sein.
    reserve = pr.sortiere([zen, normal], kategorie={}, gesperrt=sperren)
    reserve.reverse()
    if ohne_schluessel:
        for k in reserve:
            k.pop("wahl_schluessel")
    ausgefallen = "normal" if leer == "aufruf" else "ausfall"
    findings = [{"cli": "pi", "model": ausgefallen, "adapter_exit": 1, "returncode": 1,
                 "raw_output": "", "abbruch_grund": "kontingent_erschoepft"}]
    gezogen = []

    def runde(pairing, efforts, runde_nr, parallel, **kw):
        gezogen.extend(pairing)
        return [{"cli": c, "model": m, "adapter_exit": 0, "returncode": 0,
                 "raw_output": "VERDIKT: GO"} for c, m in pairing]

    gc._ersatz_kette("claude", [("pi", ausgefallen)], [None], findings,
        reserve, runde, SimpleNamespace(pruef_art="smoke"), melder=lambda _: None)
    assert gezogen == [("pi", "normal" if leer == "frei" else "zen")]


@pytest.mark.parametrize("prozent,status", [(20, "ok"), (100, "leer")])
def test_alter_stand_bleibt_in_anzeige_und_nicht_ohne_zahl(monkeypatch, capsys, prozent, status):
    """Fehler: alte laufende Fenster werden unbekannt oder ihr Alter verschwindet."""
    import json
    daten = stand(zeile(prozent, alt=30))
    aufrufe = []

    def lesen(**kw):
        aufrufe.append(kw)
        return daten

    monkeypatch.setattr(ks, "lies", lesen)
    kandidaten = [{"cli": "pi", "model": "openai/a"}]
    assert ks.main(["--json"], jetzt=JETZT, kandidaten=kandidaten) == 0
    bericht = json.loads(capsys.readouterr().out)
    assert bericht["konten_ohne_zahl"] == []
    w = bericht["konten"][0]
    assert w["status"] == status and not w["hinten"]
    assert ks.zeitpunkt(w["stand"]) == JETZT - timedelta(hours=30)
    assert w["rest_je_stunde"] == (100 - prozent) / 10
    assert ks.main([], jetzt=JETZT, kandidaten=kandidaten) == 0
    text = capsys.readouterr().out
    assert "openai: " + status in text
    assert "Stand " + ks._anzeige_zeit(daten["anbieter"][0]["stand"]) in text
    assert text.split("Konten ohne Zahl", 1)[1].strip() == ""
    assert len(aufrufe) == 2  # genau einmal je main-Aufruf


def test_anzeige_und_json(monkeypatch, capsys):
    monkeypatch.setattr(ks, "lies", lambda **kw: stand(zeile()))
    kandidaten = [dict(cli="pi", model="openai/a")]
    assert ks.main([], jetzt=JETZT, kandidaten=kandidaten) == 0
    assert "frei 80 % bis 2030-01-01 11:00, 8,00 je Stunde" in capsys.readouterr().out
    assert ks.main(["--json"], jetzt=JETZT, kandidaten=kandidaten) == 0
    import json
    w = json.loads(capsys.readouterr().out)["konten"][0]
    assert w["menge"] == "bekannt" and w["rest_je_stunde"] == 8
