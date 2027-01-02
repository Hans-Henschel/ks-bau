"""W-MW-4a: Freigabe und lesende Wahl, ohne Netz oder Modellstart.

Verify RED: fehlende Rollen-Zuordnung laesst go_sichtung ohne Pruef-Regel.
V5: Parallelprobe mit hoechstens vier unabhaengigen Dateien statt xdist;
der Auftrag begrenzt Rechnerlast und verlangt diese Versandform.
"""
from datetime import datetime, timezone
import json
import re

import pytest
import cli_adapter
import eskalation as es
import gegencheck as gc
import kontingent_stand as ks
import modellkarte as mk
import model_registry as mr
import pruefer_rotation as pr


@pytest.fixture
def welt(monkeypatch, tmp_path):
    paare = [("pi", "openai/a"), ("opencode", "deepseek/b"),
             ("claude", "claude-test-c"), ("opencode", "openai/ohne")]
    karte = {p: dict(freigabe=frozenset({"bau", "pruefung", "routing", "recon"}),
                     basismodell=p[1], rang=1, einsatz=None, abgestellt=False)
             for p in paare}
    karte[paare[-1]]["freigabe"] = frozenset()
    # Absichtlich verschiedene Kategorien, damit die freie Ordnung feststeht.
    for paar, rang in zip(paare, (2, 1, 0, 2)):
        karte[paar]["rang"] = rang
    familie = {p[1]: f for p, f in zip(paare, ("openai", "deepseek", "anthropic", "openai"))}
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(es, "_bau_freigabe_quelle",
                        lambda: {p: u["freigabe"] for p, u in karte.items()})
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: karte)
    monkeypatch.setattr(gc, "familie", lambda m: familie.get(m))
    monkeypatch.setattr(gc, "konto", lambda m, cli=None: "konto-" + cli)
    monkeypatch.setattr(gc, "treue_faehig", lambda *a: (True, "gemessen"))
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: karte)
    pfad = tmp_path / "rotation.json"
    monkeypatch.setattr(pr, "speicher_pfad", lambda: str(pfad))
    monkeypatch.setattr(mr, "alle_kandidaten",
                        lambda: [dict(cli=c, model=m) for c, m in paare])
    monkeypatch.setattr(mr, "hersteller", lambda m: (familie.get(m), "Testkarte"))
    monkeypatch.setattr(ks, "lies", lambda **kw: pytest.fail("Kein externer Leser in waehle"))
    return paare, karte, pfad


@pytest.mark.parametrize("achse", (pr.ACHSE_KONTO, "alte-familie"))
def test_sperren_lesen_schreibt_nie(welt, monkeypatch, achse):
    _, _, pfad = welt
    pfad.write_text(json.dumps(dict(schema=pr.SCHEMA, achse=achse,
        gesperrt={"konto-pi": dict(bis=4102444800)})), encoding="utf-8")
    vorher = pfad.read_bytes()
    dateien = set(pfad.parent.iterdir())
    original = pr._lies_roh
    gelesen = []
    def lesen(p=None):
        roh = original(p)
        if p == pfad:
            gelesen.append(p)
            if len(gelesen) > 1:
                # Deterministisch derselbe Austausch wie durch einen Alt-Prozess.
                return dict(roh, achse="alte-familie")
        return roh
    monkeypatch.setattr(pr, "_lies_roh", lesen)
    monkeypatch.setattr(pr, "_migriere_achse",
                        lambda *a: pytest.fail("waehle darf keine Migration schreiben"))
    assert es.waehle("bauer", rotation_pfad=pfad).model is not None
    assert len(gelesen) == 1
    assert pfad.read_bytes() == vorher
    assert set(pfad.parent.iterdir()) == dateien


def test_ausnahme_nur_fuer_wunschmodell(welt):
    paare, _, _ = welt
    with pytest.raises(ValueError, match="wunsch|Wunsch"):
        es.waehle("bauer", freigabe_ausnahme="Messzweck")
    wahl = es.waehle("bauer", wunsch=paare[-1], freigabe_ausnahme="Messzweck")
    assert (wahl.cli, wahl.model) == paare[-1]
    assert "FREIGABE-AUSNAHME: Messzweck" in wahl.grund


@pytest.mark.parametrize("lage", ("ohne-kartenzeile", "ohne-basismodell"))
def test_ausnahme_ohne_kartenzeile_stuerzt_nicht(welt, lage):
    paare, karte, _ = welt
    if lage == "ohne-kartenzeile":
        del karte[paare[0]]
        wahl = es.waehle("bauer", wunsch=paare[0], freigabe_ausnahme="Messzweck")
        assert (wahl.cli, wahl.model) == paare[0]
        assert wahl.grund.strip()
    else:
        for p in paare[:2]:
            karte[p]["basismodell"] = None
        wahl = es.waehle("bauer")
        assert wahl.model is not None
        assert not any((c, m) in paare[:2] and "Basismodell schon" in g
                       for c, m, g in wahl.ausgeschlossen)


@pytest.mark.parametrize("rolle,art,merker_sperrt", (
    ("worker", None, False), ("pruefer", "audit", False),
    ("go_nachpruefung", "go_nachpruefung", False),
    ("bauer", None, True), ("smoke", "smoke", True)))
def test_rueckkehr_merker_nur_wo_er_ausschliesst(welt, monkeypatch, rolle, art, merker_sperrt):
    paare, _, pfad = welt
    jetzt = datetime(2030, 1, 1, tzinfo=timezone.utc)
    reset = datetime(2030, 1, 1, 1, tzinfo=timezone.utc)
    merker = datetime(2030, 1, 1, 3, tzinfo=timezone.utc)
    monkeypatch.setattr(pr.time, "time", lambda: jetzt.timestamp())
    pfad.write_text(json.dumps(dict(schema=pr.SCHEMA, achse=pr.ACHSE_KONTO,
        gesperrt={"konto-pi": dict(bis=merker.timestamp())})), encoding="utf-8")
    monkeypatch.setattr(ks, "bewerte", lambda s, c, m, k, **kw: dict(
        status="leer", bis=reset.isoformat(), konto=k, quelle="Test",
        stand=jetzt.isoformat(), hinten=False))
    wahl = es.waehle(rolle, pruef_art=art, rotation_pfad=pfad,
        kandidaten_fn=lambda: [dict(cli=paare[0][0], model=paare[0][1])],
        kontingent={"lesbar": True})
    assert wahl.model is None
    # #6084 W-MW-12c: alle Rollen nutzen ausschliesslich den Messreset.
    assert wahl.kontingent_bis == reset


@pytest.mark.parametrize("mit_stand_leerem_konto", (True, False))
@pytest.mark.parametrize("gedaechtnis", ("konto", "benutzt"))
def test_rueckkehr_mit_hart_gesperrtem_konto(welt, monkeypatch, mit_stand_leerem_konto, gedaechtnis):
    paare, _, pfad = welt
    jetzt = datetime(2030, 1, 1, tzinfo=timezone.utc)
    frueh = datetime(2030, 1, 1, 1, tzinfo=timezone.utc)
    spaet = datetime(2030, 1, 1, 3, tzinfo=timezone.utc)
    monkeypatch.setattr(pr.time, "time", lambda: jetzt.timestamp())
    pfad.write_text(json.dumps(dict(schema=pr.SCHEMA, achse=pr.ACHSE_KONTO,
        gesperrt={"konto-opencode": dict(bis=frueh.timestamp())})), encoding="utf-8")
    monkeypatch.setattr(ks, "bewerte", lambda s, c, m, k, **kw: dict(
        status="leer" if c == "pi" else "ungewiss", bis=spaet.isoformat(),
        konto=k, quelle="Test", stand=jetzt.isoformat(), hinten=False))
    pool = paare[:2] if mit_stand_leerem_konto else paare[1:2]
    kw = dict(gesperrte_konten=("konto-opencode",), konten_hart=True) if gedaechtnis == "konto" else dict(benutzt=(paare[1],))
    wahl = es.waehle("bauer", rotation_pfad=pfad, kontingent={"lesbar": True},
        kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in pool], **kw)
    assert wahl.model is None
    # #6084 W-MW-12c: Aufruf-Sperre bleibt, Merker erfindet keine Rueckkehr.
    assert wahl.kontingent_bis == (spaet if mit_stand_leerem_konto else None)


@pytest.mark.parametrize("als_paar", (True, False))
@pytest.mark.parametrize("name", ("openai/anderer-platz", "openai/start"))
def test_ausgeschlossenes_modell_unter_anderem_platz(welt, monkeypatch, als_paar, name):
    paare, _, _ = welt
    original = mr.startname
    monkeypatch.setattr(mr, "startname", lambda m: "openai/start"
        if m in (paare[0][1], "openai/anderer-platz", "openai/start") else original(m))
    ausgeschlossen = (paare[0][0], name) if als_paar else name
    wahl = es.waehle("bauer", ausgeschlossene_modelle=(ausgeschlossen,))
    assert (wahl.cli, wahl.model) != paare[0]
    assert (*paare[0], "Modell ausgeschlossen") in wahl.ausgeschlossen


@pytest.mark.parametrize("rand", ("", " \t"))
@pytest.mark.parametrize("eingabe", ("wunsch", "benutzt", "modell", "paar", "bau-name", "bau-paar", "ausnahme"))
def test_namen_aller_eingaben_einheitlich_aufgeloest(welt, monkeypatch, eingabe, rand):
    # Fund 1: dieselbe Alias->Startname-Kette fuer jede Aufrufer-Eingabe.
    paare, karte, _ = welt
    paar = paare[2]
    karte[("claude", "haiku")] = dict(karte[paar], freigabe=frozenset())
    original = mr.startname
    monkeypatch.setattr(mr, "startname", lambda m: "claude/start"
                        if m == paar[1] else original(m))
    kw = dict(erlaubte_programme=("claude",),
              kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in paare])
    if eingabe in ("wunsch", "ausnahme"):
        kw["wunsch"] = ("claude", "haiku")
        if eingabe == "ausnahme":
            karte[paar]["freigabe"] = frozenset()
            kw["freigabe_ausnahme"] = "Testzweck"
    elif eingabe == "benutzt":
        kw["benutzt"] = (("claude", "haiku"),)
    elif eingabe in ("modell", "paar"):
        kw["ausgeschlossene_modelle"] = ("haiku" if eingabe == "modell" else ("claude", "haiku"),)
    else:
        kw["bau_modell"] = "haiku" if eingabe == "bau-name" else ("claude", "haiku")
    # Dieselbe Aufloesung muss bei jeder Modell-Eingabe Rand-Leerraum entfernen.
    def mit_rand(wert):
        if isinstance(wert, tuple):
            return (wert[0], rand + wert[1] + rand)
        return rand + wert + rand
    for feld in ("wunsch", "bau_modell"):
        if feld in kw:
            kw[feld] = mit_rand(kw[feld])
    for feld in ("benutzt", "ausgeschlossene_modelle"):
        if feld in kw:
            kw[feld] = tuple(mit_rand(wert) for wert in kw[feld])
    wahl = es.waehle("worker", **kw)
    if eingabe in ("wunsch", "ausnahme"):
        assert (wahl.cli, wahl.model) == paar
    else:
        assert wahl.model is None


@pytest.mark.parametrize("name", tuple(n for n, s in mr.STARTNAMEN.items()
    if s[0] == mr.startname("agy/gemini-4-neon")))
@pytest.mark.parametrize("ausnahme", (False, True))
def test_neon_wunsch_unter_jedem_namen(welt, monkeypatch, name, ausnahme):
    # Fund 2: alle echten Neon-Schreibweisen meinen denselben Start.
    _, karte, _ = welt
    paar = ("agy", "agy/gemini-4-neon-low")
    karte[paar] = dict(freigabe=frozenset() if ausnahme else {"routing"},
                       basismodell="neon", rang=1, einsatz=None, abgestellt=False)
    monkeypatch.setattr(gc, "familie", lambda m: "google")
    wahl = es.waehle("worker", wunsch=("agy", name),
        kandidaten_fn=lambda: [dict(cli=paar[0], model=paar[1])],
        freigabe_ausnahme="Testzweck" if ausnahme else None)
    assert (wahl.cli, wahl.model) == paar
    assert wahl.startname == mr.startname(name)


@pytest.mark.parametrize("art,rolle", tuple(gc.LAUF_ROLLE_JE_PRUEF_ART.items()))
def test_pruef_art_folgt_der_lauf_rolle(welt, monkeypatch, art, rolle):
    # Fund 3: Beleg und Lese-Grenze folgen der Rolle, Widerspruch ist laut.
    original = es.kandidaten
    arten = []
    def kandidaten(*a, **kw):
        arten.append(kw["pruef_art"])
        return original(*a, **kw)
    monkeypatch.setattr(es, "kandidaten", kandidaten)
    paare, _, _ = welt
    quelle = lambda: [dict(cli=c, model=m) for c, m in paare]
    es.waehle(rolle, pruef_art=art, kandidaten_fn=quelle)
    assert arten.pop() == art
    es.waehle(rolle, kandidaten_fn=quelle)
    assert arten.pop() in {a for a, r in gc.LAUF_ROLLE_JE_PRUEF_ART.items() if r == rolle}
    andere = next(a for a, r in gc.LAUF_ROLLE_JE_PRUEF_ART.items() if r != rolle)
    with pytest.raises(ValueError, match="Pruef-Art|pruef_art"):
        es.waehle(rolle, pruef_art=andere, kandidaten_fn=quelle)
    es.waehle("pruefer", kandidaten_fn=quelle)
    assert arten.pop() is None


@pytest.mark.parametrize("rolle", ("worker", "pruefer", "smoke", "bauer"))
@pytest.mark.parametrize("blockade", ("benutzt", "konto"))
@pytest.mark.parametrize("merker", (False, True))
def test_rueckkehr_ohne_schon_benutzte(welt, monkeypatch, rolle, blockade, merker):
    # Runde 4/Fund 1: bei Bau-Rollen zaehlt ein leeres Konto auch mit
    # benutztem Paar. Die anderen Rollen behalten ihre Gedaechtnis-Regel.
    paare, _, pfad = welt
    jetzt = datetime(2030, 1, 1, tzinfo=timezone.utc)
    reset = datetime(2030, 1, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(pr.time, "time", lambda: jetzt.timestamp())
    if merker:
        pfad.write_text(json.dumps(dict(schema=pr.SCHEMA, achse=pr.ACHSE_KONTO,
            gesperrt={"konto-pi": dict(bis=reset.timestamp())})), encoding="utf-8")
    monkeypatch.setattr(ks, "bewerte", lambda s, c, m, k, **kw: dict(
        status="ungewiss" if merker else "leer", bis=reset.isoformat(),
        konto=k, quelle="Test", stand=jetzt.isoformat(), hinten=False))
    kw = dict(benutzt=(paare[0],)) if blockade == "benutzt" else dict(
        gesperrte_konten=("konto-pi",), konten_hart=True)
    wahl = es.waehle(rolle, rotation_pfad=pfad, kontingent={"lesbar": True},
        kandidaten_fn=lambda: [dict(cli=paare[0][0], model=paare[0][1])], **kw)
    assert wahl.model is None
    # #6084 W-MW-12c: ohne Leermessung kein Rueckkehrtermin.
    assert wahl.kontingent_bis == (
        reset if not merker and (blockade == "konto" or rolle == "bauer") else None)


@pytest.mark.parametrize("rolle", ("bauer", "worker", "pruefer", "smoke"))
@pytest.mark.parametrize("lage", ("benutzt-und-leer", "alle-nur-merker", "spaetere-merker"))
def test_rueckkehr_eine_regel(welt, monkeypatch, rolle, lage):
    # Fund 1: ein benutztes freies Modell darf die Rueckkehr des anderen
    # nicht verschlucken; ein benutztes Modell selbst zaehlt nie mit.
    paare, _, pfad = welt
    jetzt = datetime(2030, 1, 1, tzinfo=timezone.utc)
    reset = datetime(2030, 1, 1, 1, tzinfo=timezone.utc)
    spaet = datetime(2030, 1, 1, 3, tzinfo=timezone.utc)
    monkeypatch.setattr(pr.time, "time", lambda: jetzt.timestamp())
    sperren = {} if lage == "benutzt-und-leer" else {
        "konto-" + c: dict(bis=spaet.timestamp()) for c, _ in paare[:2]}
    pfad.write_text(json.dumps(dict(schema=pr.SCHEMA, achse=pr.ACHSE_KONTO,
        gesperrt=sperren)), encoding="utf-8")
    monkeypatch.setattr(ks, "bewerte", lambda s, c, m, k, **kw: dict(
        status="leer" if lage == "spaetere-merker" or (
            lage == "benutzt-und-leer" and c == "opencode") else "ungewiss",
        bis=reset.isoformat(), konto=k, quelle="Test",
        stand=jetzt.isoformat(), hinten=False))
    wahl = es.waehle(rolle, rotation_pfad=pfad, kontingent={"lesbar": True},
        benutzt=(paare[0],) if lage == "benutzt-und-leer" else (),
        kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in paare[:2]])
    # #6084 W-MW-12c: reiner Merker sperrt in keiner Rolle.
    if lage == "alle-nur-merker":
        assert wahl.model is not None
        assert wahl.kontingent_bis is None
    else:
        assert wahl.model is None
        assert wahl.kontingent_bis == reset


def test_smoke_waehlt_nach_pruefer_regeln(welt):
    # Runde 6 / Fund 1: smoke darf code-review nicht als Pruef-Freigabe nehmen;
    # bei gleichem Rang ist Einsatz seit 6a neutral, dann gilt der Name.
    paare, karte, _ = welt
    karte[paare[0]].update(freigabe={"code-review"}, rang=3)
    karte[paare[1]].update(freigabe={"pruefung"}, rang=1, einsatz="audit")
    karte[paare[2]].update(freigabe={"pruefung"}, rang=1)
    alt = gc.kandidaten_pruefer("claude", pruef_art="smoke", kontingent=False)
    neu = es.waehle("smoke")
    assert (alt[0]["cli"], alt[0]["model"]) == paare[2]
    assert (neu.cli, neu.model) == paare[2]
    assert "weil pruefung," in neu.grund
    # Der Start-Riegel bleibt absichtlich weiter als die automatische Wahl.
    assert mk.darf_starten("smoke", *paare[0], karte=karte).erlaubt


def test_messung_nur_mit_wunsch(welt):
    # Runde 6 / Fund 2: eine Messung darf kein beliebiges Modell waehlen.
    paare, _, _ = welt
    with pytest.raises(ValueError, match="messung.*[Ww]unsch|[Ww]unsch.*messung"):
        es.waehle("messung")
    wahl = es.waehle("messung", wunsch=paare[0])
    assert (wahl.cli, wahl.model) == paare[0]


@pytest.mark.parametrize("als_paar", (False, True))
@pytest.mark.parametrize("bekannt", (False, True))
def test_bau_modell_prueft_nie_sich_selbst(welt, als_paar, bekannt):
    # Runde 6 / Fund 3: Rand-Leerraum darf den Basismodell-Ausschluss nicht
    # verlieren; ohne Kartentreffer laut melden, aber wie alt weiterwaehlen.
    paare, _, _ = welt
    name = paare[0][1] if bekannt else "openai/nicht-in-karte"
    eingabe = (paare[0][0], " \t" + name + "\n ") if als_paar else " \t" + name + "\n "
    meldungen = []
    neu = es.waehle("pruefer-audit", bau_modell=eingabe, wunsch=paare[0],
                    melder=meldungen.append)
    alt = gc.kandidaten_pruefer("claude", pruef_art="audit", bau_modell=name,
                               kontingent=False)
    assert ((neu.cli, neu.model) == paare[0]) == (not bekannt)
    assert (paare[0] in [(k["cli"], k["model"]) for k in alt]) == (not bekannt)
    if bekannt:
        assert (*paare[0], "Bau-Basismodell prueft nicht mit") in neu.ausgeschlossen
    else:
        assert any(name in text and "Bau-Modell" in text and "Karte" in text
                   for text in meldungen)


def test_smoke_dreht_mit(welt):
    # 6a: smoke behaelt wie alle Rollen die Rest-Ordnung, kein Reihum.
    paare, _, _ = welt
    kopf = es.waehle("smoke")
    wahl = es.waehle("smoke", zuletzt=[pr.schluessel(kopf.cli, kopf.model)])
    assert (kopf.cli, kopf.model) == paare[0]
    assert (wahl.cli, wahl.model) == paare[0]


def test_wunsch_als_liste_wird_sauber_abgelehnt(welt):
    # Fund 3: JSON-Listen duerfen beim Ablehnungstext keinen TypeError werfen.
    paare, _, _ = welt
    wahl = es.waehle("bauer", wunsch=list(paare[-1]))
    assert wahl == es.waehle("bauer", wunsch=paare[-1])
    assert wahl.model is None and "wird nicht ersetzt" in wahl.grund


@pytest.mark.parametrize("tokens", ({"bau"}, {"bau-aufsicht"}, {"recon"}))
def test_zusaetzliche_freigabe_als_menge(welt, tokens):
    # Fund 4: Holdout braucht recon UND (bau ODER bau-aufsicht).
    paare, karte, _ = welt
    karte[paare[0]]["freigabe"] = tokens | {"recon"}
    wahl = es.waehle("spaeher", wunsch=paare[0],
        zusaetzliche_freigabe=mk.BAU_FREIGABEN)
    assert (wahl.model is not None) == bool(tokens & mk.BAU_FREIGABEN)
    if wahl.model is None:
        assert "zusaetzliche Freigabe fehlt" in str(wahl.ausgeschlossen)


@pytest.mark.parametrize("rolle", ("bauer", "planer", "test-schreiber"))
@pytest.mark.parametrize("eingabe", ("weiches-konto", "andere-cli"))
def test_weiche_konten_nur_ausserhalb_bau(welt, monkeypatch, rolle, eingabe):
    # CLI-/Konto-Wahl pruefen, nicht den temporaeren Familiennachrang (#6468).
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    # Fund 5: diese Nachpruefer-Eingaben sind beim Bau Aufruf-Fehler,
    # keine neue Konto-Priorisierung vor der Basismodell-Entdopplung.
    kw = dict(gesperrte_konten={"konto-pi"}) if eingabe == "weiches-konto" else dict(
        bevorzugte_cli_nicht="pi")
    with pytest.raises(ValueError, match="Bau-Rolle"):
        es.waehle(rolle, **kw)
    assert es.waehle("go_nachpruefung", **kw).cli == "opencode"
    assert es.waehle(rolle, gesperrte_konten={"konto-pi"}, konten_hart=True).model


def test_rollen_tabelle_vollstaendig():
    # getattr macht die fehlende Regel zum fachlichen Assert, nicht Importfehler.
    regeln = getattr(mk, "LAUF_ROLLEN_FREIGABEN", {})
    assert set(regeln) == set(cli_adapter.TRACE_LAUF_ROLLEN)
    assert regeln["go_sichtung"] == frozenset({"pruefung"})
    assert es.ROLLEN_FREIGABEN == regeln


@pytest.mark.parametrize("rolle", cli_adapter.TRACE_LAUF_ROLLEN)
def test_rolle_ohne_freigabe_abgelehnt(welt, rolle):
    paare, karte, _ = welt
    c, m = paare[-1]
    urteil = mk.darf_starten(rolle, c, m)
    assert urteil.erlaubt is False
    assert rolle in urteil.meldung and m in urteil.meldung
    assert "freigegebene Modelle:" in urteil.meldung
    assert all(karte[p]["freigabe"] & mk.LAUF_ROLLEN_FREIGABEN[rolle]
               for p in urteil.freigegebene)
    assert (c, m) not in urteil.freigegebene


def test_go_sichtung_braucht_pruefung(welt):
    paare, karte, _ = welt
    c, m = paare[0]
    karte[(c, m)]["freigabe"] = {"routing"}
    assert not mk.darf_starten("go_sichtung", c, m).erlaubt
    karte[(c, m)]["freigabe"] = {"pruefung"}
    assert mk.darf_starten("go_sichtung", c, m).erlaubt


def test_code_review_nur_mit_merkmal(welt):
    paare, karte, _ = welt
    c, m = paare[2]
    karte[(c, m)]["freigabe"] = {"code-review"}
    assert not mk.darf_starten("pruefer-audit", c, m).erlaubt
    assert mk.darf_starten("pruefer-audit", c, m, claude_code_review=True).erlaubt
    assert not mk.darf_starten("pruefer-plan", c, m, claude_code_review=True).erlaubt
    assert not mk.darf_starten("pruefer-audit", *paare[0], claude_code_review=True).erlaubt


def test_ausnahme_nie_in_pruef_rolle(welt):
    paare, _, _ = welt
    c, m = paare[-1]
    for grund in ("", " ", "Messung ohne Lauf-Freigabe"):
        for rolle, tokens in mk.LAUF_ROLLEN_FREIGABEN.items():
            urteil = mk.darf_starten(rolle, c, m, freigabe_ausnahme=grund)
            if tokens == frozenset({"pruefung"}) or not grund.strip():
                assert not urteil.erlaubt, (rolle, grund)
    urteil = mk.darf_starten("messung", c, m, freigabe_ausnahme="Vergleich fuer Messung")
    assert urteil.erlaubt and "FREIGABE-AUSNAHME: Vergleich fuer Messung" in urteil.meldung
    assert m in urteil.meldung


def test_kurzname_wird_vor_erlaubnis_aufgeloest(welt):
    paare, karte, _ = welt
    c, m = paare[2]
    karte[("claude", "haiku")] = dict(karte[(c, m)], freigabe=frozenset())
    urteil = mk.darf_starten("worker", "claude", "haiku")
    assert urteil.erlaubt and urteil.model == m


@pytest.mark.parametrize("achse", ("konto", "alte-familie"))
def test_waehle_nur_lesend(welt, achse):
    paare, _, pfad = welt
    pfad.write_text(json.dumps(dict(schema=pr.SCHEMA, achse=achse,
        zuletzt={"bauer": [pr.schluessel(*paare[0])]},
        gesperrt={"konto-pi": dict(bis=4102444800, grund="Test", beleg="Test")})), encoding="utf-8")
    vorher = pfad.read_bytes()
    dateien = set(pfad.parent.iterdir())
    wahl = es.waehle("bauer", rotation_pfad=pfad,
                      zuletzt=pr.lies(pfad)["bauer"])
    assert wahl.model is not None
    assert pfad.read_bytes() == vorher
    assert set(pfad.parent.iterdir()) == dateien


@pytest.mark.parametrize("lage", ("registry-leer", "karte-unlesbar"))
def test_leere_menge_ohne_ersatz(welt, monkeypatch, capsys, lage):
    if lage == "registry-leer":
        monkeypatch.setattr(mr, "alle_kandidaten", lambda: [])
    else:
        def kaputt():
            raise mk.ModellkarteError("defekte Testkarte")
        monkeypatch.setattr(mk, "kategorie_quelle", kaputt)
    if lage == "karte-unlesbar":
        # 4b: technische Kartenfehler sind keine leere Kandidatenmenge.
        with pytest.raises(mk.ModellkarteError, match="Modellkarte unlesbar"):
            es.waehle("worker")
        assert "unlesbar" in capsys.readouterr().err
    else:
        wahl = es.waehle("worker")
        assert wahl.cli is wahl.model is wahl.startname is None
        assert wahl.grund and wahl.kontingent_bis is None
        assert "Zugangsliste" in capsys.readouterr().err


def test_grund_hat_eine_feste_form(welt):
    paare, _, _ = welt
    wahl = es.waehle("worker")
    erwartet = (r"Wahl worker: .+/.+ · Konto .+ · Denkstufe Vorgabe · weil routing, "
                r"Platz 1 von \d+, \d+ übersprungen \(.+\) · Rest unbekannt; statt .+/.+, weil .+"
                r" · Für Aufgabenbearbeitung ist kein freies Modell belegt"
                r"; Einstufung von Hand ist nur ungemessener Ersatz, kein Eignungsnachweis")
    assert re.fullmatch(erwartet, wahl.grund)
    assert wahl.grund == mk.wahl_grund("worker", wahl.cli, wahl.model, wahl.konto,
        wahl.denkstufe, freigabe="routing", platz=1, gesamt=3,
        ausgeschlossen=wahl.ausgeschlossen, rest={},
        zweiter=dict(zip(("cli", "model"), paare[0])),
        unterschied="Pi direkt vor OpenCode / Programmname")
    # 6a/Audit eddb29bc: Auswahl nennt auch den fehlenden Eignungsnachweis;
    # feste Wahlen behalten ihren Text. Keine Lockerung des Praefixvertrags.
    # 6a: Auswahl nennt Rest und Zweiten; feste Wahlen ohne Auswahl bleiben
    # textgleich. Beide Textvertraege mit ihren jeweiligen Eingaben pruefen.
    fest = mk.wahl_grund("worker", wahl.cli, wahl.model, wahl.konto,
        wahl.denkstufe, freigabe="routing", platz=1, gesamt=3,
        ausgeschlossen=wahl.ausgeschlossen)
    assert wahl.grund == fest + (
        " · Rest unbekannt; statt pi/openai/a, weil Pi direkt vor OpenCode / Programmname"
        " · Für Aufgabenbearbeitung ist kein freies Modell belegt"
        "; Einstufung von Hand ist nur ungemessener Ersatz, kein Eignungsnachweis")


def test_dauerhaft_ignoriert_stand_und_merker(welt, monkeypatch):
    paare, _, pfad = welt
    normal = es.waehle("worker", dauerhaft=True)
    pfad.write_text(json.dumps(dict(schema=pr.SCHEMA, achse=pr.ACHSE_KONTO,
        zuletzt={}, gesperrt={"konto-pi": dict(bis=4102444800)})), encoding="utf-8")
    monkeypatch.setattr(ks, "bewerte", lambda *a, **kw: pytest.fail("dauerhaft liest keinen Stand"))
    jetzt = es.waehle("worker", dauerhaft=True, kontingent={"lesbar": True},
                       rotation_pfad=pfad)
    assert jetzt == normal
    # 6a: prozess normal nutzt keine Hand-Einstufung; hier entscheidet Name.
    assert (jetzt.cli, jetzt.model) == paare[2]


def test_kandidaten_genau_einmal(welt, monkeypatch):
    original = es.kandidaten
    aufrufe = []
    def zaehlen(*a, **kw):
        aufrufe.append(a)
        return original(*a, **kw)
    monkeypatch.setattr(es, "kandidaten", zaehlen)
    assert es.waehle("bauer").model
    assert len(aufrufe) == 1


def test_wunsch_ohne_erlaubnis_wird_nicht_ersetzt(welt):
    paare, _, _ = welt
    wahl = es.waehle("bauer", wunsch=paare[-1])
    assert wahl.model is None and "wird nicht ersetzt" in wahl.grund
    assert any("Freigabe" in grund for _, _, grund in wahl.ausgeschlossen)


def test_filter_familie_basis_konto_und_benutzt(welt):
    paare, karte, _ = welt
    karte[paare[1]]["basismodell"] = karte[paare[0]]["basismodell"]
    wahl = es.waehle("pruefer", bau_modell=paare[0][1])
    assert (wahl.cli, wahl.model) == paare[2]
    assert es.waehle("worker", ausschluss_familien=("anthropic",),
        gesperrte_konten=("konto-pi",), konten_hart=True,
        benutzt=(paare[1],)).model is None
    # 6a: ohne Rest entscheidet bei prozess normal der Name, nicht Hand-Rang.
    assert es.waehle("worker", gesperrte_konten=("konto-pi",)).cli == "claude"
    # 6a: Pi meiden stellt nur Pi zurueck; unter den anderen entscheidet
    # bei prozess/normal ohne bekannten Rest der Name, nicht der Hand-Rang.
    assert es.waehle("worker", bevorzugte_cli_nicht="pi").cli == "claude"
    assert es.waehle("worker", erlaubte_programme=("claude",),
                      zusaetzliche_freigabe={"code-review"}).model is None


def test_kontingent_bis_nur_fuer_zulaessige(welt, monkeypatch):
    bis = datetime(2030, 1, 1, tzinfo=timezone.utc)
    def bewerten(stand, cli, model, kto, **kw):
        return dict(status="leer", bis=bis.isoformat(), konto=kto, quelle="Test",
                    stand=bis.isoformat(), hinten=False)
    monkeypatch.setattr(ks, "bewerte", bewerten)
    wahl = es.waehle("worker", kontingent={"lesbar": True})
    assert wahl.model is None and wahl.kontingent_bis == bis
    assert es.waehle("worker", kontingent={"lesbar": True},
                      erlaubte_programme=()).kontingent_bis is None


def test_pruef_denkstufe_und_beleg(welt):
    wahl = es.waehle("go_nachpruefung", pruef_art="go_nachpruefung")
    assert wahl.denkstufe == es.regel_denkstufe(wahl.cli, wahl.model)
    assert es.waehle("bauer").denkstufe is None
    wahl = es.waehle("pruefer", pruef_art="plan", freigabe_fn=lambda *a: (False, "Beleg fehlt"))
    assert wahl.model is None
    assert any(grund == "Beleg fehlt" for _, _, grund in wahl.ausgeschlossen)
