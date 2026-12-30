"""Alte Funktionen gegen waehle, keine echten Starts oder Rotations-Schreiber.

Die absichtlich gebauten Zustaende liegen nur unter tmp_path. Laufzeiten sind
Vergleichswerte im selben Prozess, kein Leistungstor und keine Live-Messung.
V5: maximal vier unabhaengige Dateien parallel laut Bau-Auftrag statt xdist.
"""
from datetime import datetime, timezone
import json
from time import perf_counter

import pytest
import eskalation as es
import gegencheck as gc
import kontingent_stand as ks
import model_registry as mr
import modellkarte as mk
import pruefer_rotation as pr
import worker_automationen as wa

PAARE = (("pi", "openai/test-a"), ("opencode", "deepseek/test-b"),
         ("claude", "claude-haiku-999"), ("claude", "claude-sonnet-999"),
         ("claude", "claude-opus-999"))
FAELLE = ("normal", "leer-pi", "leer-opencode", "leer-claude", "alle-leer",
          "merker", "zuletzt", "karte-unlesbar", "registry-leer",
          "alle-leer-merker", "hart-konto", "alle-nur-merker", "eines-benutzt-eines-leer")


# 4b: Bau/Worker/Nachpruefer wurden vor dem Umschalten gruen verglichen.
@pytest.mark.parametrize("weg", ("pruefung", "smoke", "bot-wecker"))
@pytest.mark.parametrize("fall", FAELLE)
def test_alt_gleich_neu(monkeypatch, tmp_path, record_property, weg, fall):
    # Runde 6 / Fund 4: unterschiedliche Freigaben machen Rollenfehler sichtbar.
    # Zwei Claude-Routing-Modelle trennen Kartenfolge von gemeinsamer Rangfolge.
    freigaben = ({"bau", "pruefung", "recon"},
                 {"bau-aufsicht", "pruefung", "routing", "recon"},
                 {"routing"}, {"routing", "pruefung"}, {"code-review"})
    karte = {p: dict(freigabe=f, basismodell=p[1], rang=r,
                     einsatz=None, abgestellt=False)
             for p, r, f in zip(PAARE, (2, 1, 0, 1, 3), freigaben)}
    familie = dict(zip((p[1] for p in PAARE),
                       ("openai", "deepseek", "anthropic", "anthropic", "anthropic")))
    stand = {"lesbar": True}
    pfad = tmp_path / "rotation.json"
    zuletzt = [pr.schluessel(*PAARE[0])] if fall == "zuletzt" else []
    jetzt = datetime(2030, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(pr.time, "time", lambda: jetzt.timestamp())
    sperren = {"konto-pi": dict(bis=4102444800, grund="Test", beleg="Test")} if fall == "merker" else {}
    if fall in ("alle-leer-merker", "alle-nur-merker"):
        sperren = {"konto-" + c: dict(bis=jetzt.timestamp() + 3 * 3600) for c, _ in PAARE}
    elif fall == "hart-konto":
        sperren = {"konto-opencode": dict(bis=jetzt.timestamp() + 3600)}
    pfad.write_text(json.dumps(dict(schema=pr.SCHEMA, achse=pr.ACHSE_KONTO,
        gesperrt=sperren, zuletzt={"bauer": zuletzt, "claude": zuletzt})), encoding="utf-8")
    vorher = pfad.read_bytes()
    dateien = set(tmp_path.iterdir())

    def kartenquelle():
        if fall == "karte-unlesbar":
            raise mk.ModellkarteError("defekte Vergleichskarte")
        return karte

    def registry():
        pool = PAARE[:2] if fall == "eines-benutzt-eines-leer" and weg != "bot-wecker" else PAARE
        return [] if fall == "registry-leer" else [dict(cli=c, model=m) for c, m in pool]

    bis = datetime(2030, 1, 1, 3 if fall == "hart-konto" else 1, tzinfo=timezone.utc)
    def bewerten(s, c, m, kto):
        leer = (fall in ("alle-leer", "alle-leer-merker") or fall == "leer-" + c
                or (fall == "hart-konto" and c != "opencode")
                or (fall == "eines-benutzt-eines-leer" and c == "opencode"))
        return dict(status="leer" if leer else "ungewiss", bis=bis.isoformat(),
                    konto=kto, quelle="Test", stand=bis.isoformat(), hinten=False)

    monkeypatch.setattr(mk, "kategorie_quelle", kartenquelle)
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: kartenquelle())
    monkeypatch.setattr(es, "_bau_freigabe_quelle",
                        lambda: {p: u["freigabe"] for p, u in kartenquelle().items()})
    monkeypatch.setattr(pr, "_kategorie_quelle", kartenquelle)
    monkeypatch.setattr(pr, "speicher_pfad", lambda: str(pfad))
    monkeypatch.setattr(mr, "alle_kandidaten", registry)
    monkeypatch.setattr(gc, "familie", lambda m: familie.get(m))
    monkeypatch.setattr(gc, "konto", lambda m, cli=None: "konto-" + cli)
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda c: None)
    monkeypatch.setattr(gc, "treue_faehig", lambda *a: (True, "Test"))
    monkeypatch.setattr(ks, "lies", lambda **kw: stand)
    monkeypatch.setattr(ks, "bewerte", bewerten)
    monkeypatch.setattr(mr, "hersteller", lambda m: (familie.get(m), "Testkarte"))
    # Nur die Persistenz-Grenze ersetzen; die echte alte Wahlfunktion laeuft.
    def nicht_fortschreiben(key, waehle_fn, **kw):
        return waehle_fn(zuletzt)
    monkeypatch.setattr(pr, "zieh", nicht_fortschreiben)

    rolle = {"pruefung": "pruefer", "smoke": "smoke", "bot-wecker": "worker"}[weg]
    kw = dict(kontingent=stand, rotation_pfad=pfad)
    pruef_statistik = {}
    if weg in ("pruefung", "smoke"):
        alt_fn = lambda: gc.kandidaten_pruefer("claude", zuletzt=zuletzt,
            rotation_pfad=pfad, kontingent=stand,
            pruef_art="smoke" if weg == "smoke" else "audit", statistik=pruef_statistik)
        kw.update(pruef_art="smoke" if weg == "smoke" else "audit", zuletzt=zuletzt)
    else:
        alt_fn = wa.modell_waehlen
        kw.update(dauerhaft=True, erlaubte_programme=tuple(wa.GEMESSENE_AGENTEN))

    alt_bis = None
    start = perf_counter()
    try:
        alt = alt_fn()
        if weg in ("pruefung", "smoke"):
            if not alt:
                zeit = ks.frueheste_rueckkehr(
                    pruef_statistik.get("kontingent_leer", []) +
                    pruef_statistik.get("kontingent_ausgeschlossen", []), lambda e: True)
                alt_bis = ks.bis_kurz(zeit) if zeit is not None else None
            alt = (alt[0]["cli"], alt[0]["model"]) if alt else None
        elif isinstance(alt, dict):
            alt = (alt["cli"], alt["model"])
    except (ValueError, mk.ModellkarteError, wa.WorkerFehler):
        alt = None
    alt_dauer = perf_counter() - start
    start = perf_counter()
    if fall == "karte-unlesbar":
        # Wie die alten Aufrufer jetzt ein technischer Fehler, kein Wahl-Ergebnis.
        with pytest.raises(mk.ModellkarteError, match="Modellkarte unlesbar"):
            es.waehle(rolle, **kw)
        neu = None
        paar = neu_bis = None
    else:
        neu = es.waehle(rolle, **kw)
        paar = (neu.cli, neu.startname) if neu.model is not None else None
        neu_bis = ks.bis_kurz(neu.kontingent_bis) if neu.kontingent_bis is not None else None
    neu_dauer = perf_counter() - start
    record_property("vergleich", dict(weg=weg, fall=fall, alt=alt, neu=paar,
                    alt_bis=alt_bis, neu_bis=neu_bis, alt_s=alt_dauer, neu_s=neu_dauer))
    print("VERGLEICH " + json.dumps(dict(weg=weg, fall=fall, alt=alt, neu=paar,
                    alt_bis=alt_bis, neu_bis=neu_bis, alt_s=alt_dauer, neu_s=neu_dauer)))
    # Auch eine neu hinzugekommene Zeit ohne alte Zeit ist eine Abweichung.
    assert neu_bis == alt_bis, (weg, fall, alt_bis, neu_bis)
    assert pfad.read_bytes() == vorher
    assert set(tmp_path.iterdir()) == dateien
    if (fall, weg) == ("registry-leer", "bot-wecker"):
        # Plan 4a, erklaerter Unterschied (2): alt liest nur die Karte;
        # neu verlangt auch fuer dauerhafte Wahlen einen Registry-Kandidaten.
        assert alt == PAARE[2]
        assert neu.model is None
        assert paar is None
        assert neu.grund.strip()
    elif weg == "bot-wecker" and fall != "karte-unlesbar":
        # Plan 4a, erklaerter Unterschied (4): alt Kartenfolge (Haiku),
        # neu gemeinsame Rangfolge (Sonnet), beide ausdruecklich pruefen.
        assert alt == PAARE[2]
        assert paar == PAARE[3]
    else:
        assert alt == paar, (weg, fall, alt, neu)
