#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer scripts/modellkarte_waechter.py (SYS-MODELLKARTE-01 Welle 6).

Deterministisch, OHNE echte Live-Abfrage — die zwei Leser werden als Funktionen
injiziert (kategorie_fn / namen_fn). Der Live-Leser zieht seit SYS-MODELLWAHL-01
E0 sein Inventar aus `model_registry.bekannte_namen()` ({cli: [modellname, ...]})
statt aus der governance-gefilterten `alle_kandidaten()`. Geprueft:
  · Toter Zugang erkannt (gelistet, live weg) -> nur in `tot`.
  · Uneingeordneter Zugang erkannt (live, nicht gelistet) -> nur in `uneingeordnet`.
  · Deckungsgleich -> beide Listen leer, Report zeigt OK, Exit 0.
  · Beide Richtungen zugleich -> je ein toter + ein uneingeordneter, getrennt.
  · Fail-soft laut (Exception) -> Befund gemeldet, Diff unterdrueckt.
  · Live-Degrade OHNE Exception (Teilliste + AUSFALL-melder) -> live_ok=False,
    BEIDE Diffs leer, kein falscher toter Zugang (Audit R1, gemessen).
  · main([...]) real aufgerufen: clean->0, Drift->1, Ausfall->1 (Audit C1).

Lauffaehig ohne pytest:  python tests/test_modellkarte_waechter.py
"""

import os
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import modellkarte_waechter as mw  # noqa: E402


def test_pi_card_matches_classified_e0_inventory_both_directions():
    import modellkarte
    pi = {k: v for k, v in modellkarte.kategorie_quelle().items() if k[0] == "pi"}
    expected = {"openai/" + m for m in ("gpt-5.3-codex-spark", "gpt-5.4", "gpt-5.4-mini", "gpt-5.5",
        "gpt-5.6-luna", "gpt-5.6-sol", "gpt-5.6-terra", "gpt-6-luna", "gpt-6-sol", "gpt-6.1-sol", "gpt-6.1-terra")}
    expected |= {"commandcode/deepseek/deepseek-v4.1-flash", "commandcode/z-ai/glm-5.3-flash"}  # Ticket #867
    expected |= {"opencode/deepseek-v4.1-flash", "opencode/qwen3.8-flash",
                 "opencode-go/deepseek-v4.1-flash", "opencode-go/glm-5.3-flash"}
    assert {model for cli, model in pi} == expected
    result = mw.pruefe(kategorie_fn=lambda: pi, namen_fn=lambda melder=None: {"pi": sorted(expected)})
    assert not result["tot"] and not result["uneingeordnet"] and not result["fehler"]


def _assert_pi_opencode_paritaet(karte):
    """Nur Basismodelle mit mindestens einem Pi-/OpenCode-Zugang vergleichen;
    Claude-/Agy-eigene Konten fehlen nicht bei beiden (KONTO_ALLOWLIST).
    Freigabe erbt vom Basismodell, nicht von der Schreibweise der Route.
    """
    basis_je_cli = {
        cli: {u["basismodell"] for (c, _), u in karte.items()
              if c == cli and u["freigabe"]}
        for cli in ("pi", "opencode")
    }
    assert basis_je_cli["pi"] == basis_je_cli["opencode"], (
        "Ziel-Konflikt K3: fehlende Zugangszeilen: "
        f"pi={sorted(basis_je_cli['opencode'] - basis_je_cli['pi'])}; "
        f"opencode={sorted(basis_je_cli['pi'] - basis_je_cli['opencode'])}"
    )


def test_freigegebene_basismodelle_haben_pi_und_opencode_zugang():
    import modellkarte
    _assert_pi_opencode_paritaet(modellkarte.kategorie_quelle())


@contextmanager
def _paritaetskarte(clis):
    """Echter Leser mit Wegwerf-Karte; auch ohne pytest nutzbar, mit Rueckbau."""
    import modellkarte
    with TemporaryDirectory() as ordner:
        pfad = Path(ordner) / "karte.md"
        # #5536: Pflichtspalten klein/abstellgleis im Fixture nachziehen;
        # die Paritaetspruefung bleibt unveraendert (keine Abschwaechung).
        # #5536 verlangt bei Freigabe eine Hersteller-Kennung; `test` ist als Platzhalter gesperrt.
        pfad.write_text(
            "| basismodell | hersteller | stärke | klein | freigabe |\n"
            "|---|---|---|---|---|\n"
            "| Freies Modell | testhaus | stark | — | pruefung |\n"
            "| Ohne Freigabe | testhaus | stark | — | — |\n\n"
            "| cli | model | basismodell | abstellgleis |\n|---|---|---|---|\n"
            + "".join(f"| {cli} | {cli}/route | Freies Modell | — |\n" for cli in clis)
            + "| opencode | nur/opencode | Ohne Freigabe | — |\n",
            encoding="utf-8",
        )
        with patch.object(modellkarte, "_REFERENZ_PFAD", str(pfad)):
            yield modellkarte.kategorie_quelle()


def test_paritaetswaechter_akzeptiert_beide_mit_verschiedenen_abrufnamen():
    with _paritaetskarte(["pi", "opencode"]) as karte:
        _assert_pi_opencode_paritaet(karte)


def test_paritaetswaechter_verletzte_fixture_ohne_pi_ist_rot():
    with _paritaetskarte(["opencode"]) as karte:
        with TestCase().assertRaisesRegex(AssertionError, r"pi=\['Freies Modell'\]"):
            _assert_pi_opencode_paritaet(karte)


def test_paritaetswaechter_verletzte_fixture_ohne_opencode_ist_rot():
    with _paritaetskarte(["pi"]) as karte:
        with TestCase().assertRaisesRegex(AssertionError, r"opencode=\['Freies Modell'\]"):
            _assert_pi_opencode_paritaet(karte)


def test_pi_unclassified_inventory_not_hidden_by_pilot():
    result = mw.pruefe(kategorie_fn=lambda: {("pi", "openai/gpt-6-luna"): {}},
        namen_fn=lambda melder=None: {"pi": ["openai/gpt-6-luna", "openai/gpt-4"]})
    assert result["uneingeordnet"] == [("pi", "openai/gpt-4")]


# --- Fixtures (injizierbare Leser) -----------------------------------------
def _kategorie(paare):
    """Baut ein kategorie_quelle()-artiges dict aus (cli, model)-Paaren."""
    return {p: {"rang": 1, "einsatz": None, "abgestellt": False} for p in paare}


def _namen(paare):
    """Baut ein bekannte_namen()-artiges dict {cli: [model, ...]} aus (cli, model)-Paaren.

    E0-Achse: der Live-Leser liest das Inventar aus `bekannte_namen()`, nicht mehr
    die Liste von `alle_kandidaten()`. Die Naht speist darum das dict-Format.
    """
    out = {}
    for c, m in paare:
        out.setdefault(c, []).append(m)
    return out


def _live_fn(paare):
    """Injektions-Naht wie das echte bekannte_namen(melder=...): akzeptiert das
    `melder`-Keyword (hier ungenutzt = sauberer Live-Read, kein Ausfall)."""
    return lambda melder=None: _namen(paare)


# --- Tests ------------------------------------------------------------------
def test_toter_zugang_erkannt():
    gelistet = [("opencode", "laguna-s-2.1-free"), ("claude", "opus-4-8")]
    live = [("claude", "opus-4-8")]
    erg = mw.pruefe(kategorie_fn=lambda: _kategorie(gelistet),
                    namen_fn=_live_fn(live))
    assert ("opencode", "laguna-s-2.1-free") in erg["tot"]
    assert ("opencode", "laguna-s-2.1-free") not in erg["uneingeordnet"]
    assert erg["uneingeordnet"] == []
    assert erg["fehler"] == []


def test_uneingeordneter_zugang_erkannt():
    gelistet = [("claude", "opus-4-8")]
    live = [("claude", "opus-4-8"), ("opencode", "muse-spark-1.2-contributor-free")]
    erg = mw.pruefe(kategorie_fn=lambda: _kategorie(gelistet),
                    namen_fn=_live_fn(live))
    assert ("opencode", "muse-spark-1.2-contributor-free") in erg["uneingeordnet"]
    assert ("opencode", "muse-spark-1.2-contributor-free") not in erg["tot"]
    assert erg["tot"] == []
    assert erg["fehler"] == []


def test_deckungsgleich():
    paare = [("claude", "opus-4-8"), ("codex", "gpt-5-6")]
    erg = mw.pruefe(kategorie_fn=lambda: _kategorie(paare),
                    namen_fn=_live_fn(paare))
    assert erg["tot"] == []
    assert erg["uneingeordnet"] == []
    assert erg["fehler"] == []
    report = mw.render_report(erg)
    assert "OK: deckungsgleich" in report
    assert mw._hat_drift(erg) is False


def test_beide_richtungen_zugleich():
    gelistet = [("claude", "opus-4-8"), ("opencode", "laguna-s-2.1-free")]
    live = [("claude", "opus-4-8"), ("opencode-go", "muse-spark-1.2-contributor")]
    erg = mw.pruefe(kategorie_fn=lambda: _kategorie(gelistet),
                    namen_fn=_live_fn(live))
    assert erg["tot"] == [("opencode", "laguna-s-2.1-free")]
    assert erg["uneingeordnet"] == [("opencode-go", "muse-spark-1.2-contributor")]
    assert erg["fehler"] == []
    assert mw._hat_drift(erg) is True


def test_fail_soft_laut_bei_leser_ausfall():
    def kaputt():
        raise RuntimeError("Referenz-Datei nicht lesbar")
    live = [("claude", "opus-4-8")]
    erg = mw.pruefe(kategorie_fn=kaputt,
                    namen_fn=_live_fn(live))
    # Kein Absturz; Ausfall wird als Befund gemeldet.
    assert len(erg["fehler"]) == 1
    assert erg["fehler"][0]["quelle"] == "gelistet"
    assert erg["gelistet_ok"] is False
    assert erg["live_ok"] is True
    # Diff der ausgefallenen Seite unterdrueckt (kein Halb-Urteil).
    assert erg["tot"] == []
    assert erg["uneingeordnet"] == []
    # Report zeigt den Fehler laut.
    report = mw.render_report(erg)
    assert "FEHLER" in report
    assert "Referenz-Datei nicht lesbar" in report


def test_live_degrade_kein_halbdiff():
    """Realer Ausfallmodus (kein Exception): eine CLI faellt still aus, der
    Live-Leser gibt nur eine TEILliste zurueck UND feuert eine AUSFALL-Zeile
    ueber den melder. Erwartung: live_ok=False, fehler enthaelt AUSFALL,
    BEIDE Diffs leer (keine falschen toten Zugaenge), Exit 1."""
    # 5 gelistete Paare — bei still degradiertem Live-Read wuerden 3 davon
    # faelschlich als "tot" gemeldet, wenn der Guard nicht griffe.
    gelistet = [
        ("claude", "opus-4-8"), ("claude", "haiku-4-6"),
        ("opencode", "opencode/laguna-s-2.1-free"),
        ("opencode", "opencode/muse-spark-1.2"),
        ("agy", "agy/gpt-5-6"),
    ]

    def degradiert(melder=None):
        # opencode/agy still ausgefallen -> nur Claudes Teilliste + AUSFALL-Signal,
        # KEINE Exception (exakt model_registry.py:557/630-Verhalten, ueber den von
        # bekannte_namen durchgereichten melder).
        if melder is not None:
            melder("REGISTRY-AUSFALL: die Zugangsliste ist nicht lesbar (timeout). "
                   "Rueckfall auf die fest verdrahteten Tabellen.")
        return _namen([("claude", "opus-4-8"), ("claude", "haiku-4-6")])

    erg = mw.pruefe(kategorie_fn=lambda: _kategorie(gelistet),
                    namen_fn=degradiert)
    assert erg["live_ok"] is False
    assert erg["fehler"], "AUSFALL-Zeile muss als Befund erscheinen"
    assert any("AUSFALL" in f["text"] for f in erg["fehler"])
    # Kein Halb-Diff: BEIDE Richtungen leer trotz Teilliste.
    assert erg["tot"] == []
    assert erg["uneingeordnet"] == []
    report = mw.render_report(erg)
    assert "FEHLER" in report
    assert mw._hat_drift(erg) is True


def test_gecachter_ausfall_frischer_read():
    """Audit R2: ein VORHER gecachter Registry-Ausfall umgeht die melder-Erkennung,
    weil model_registry bei Cache-Treffer die (degradierte) Liste zurueckgibt BEVOR
    der melder gebunden/gerufen wird (model_registry.py:467-469). Der Waechter muss
    darum im Default-Pfad `cache_leeren()` VOR dem Read rufen -> frischer Read ->
    melder feuert -> AUSFALL wird erkannt.

    Hier wird der DEFAULT-Pfad (namen_fn=None) getrieben und `model_registry`
    monkeygepatcht: `cache_leeren` als Spy, `bekannte_namen` (E0-Inventar-Quelle)
    als Fake, das nur nach einem cache_leeren()-Aufruf den melder mit AUSFALL
    fuettert (simuliert: erst der frische Read deckt den Ausfall auf) und eine
    degradierte Teilliste liefert."""
    import model_registry as mr

    orig_clear = mr.cache_leeren
    orig_namen = mr.bekannte_namen
    zustand = {"cleared": False}

    def spy_cache_leeren():
        zustand["cleared"] = True

    def fake_bekannte_namen(runner=None, katalog_pfad=None, melder=None):
        # Nur der frische Read (nach cache_leeren) deckt den Ausfall auf.
        if zustand["cleared"] and melder is not None:
            melder("REGISTRY-AUSFALL: die Zugangsliste ist nicht lesbar (gecacht).")
        return _namen([("claude", "opus-4-8")])  # degradierte Teilliste

    gelistet = [("claude", "opus-4-8"),
                ("opencode", "opencode/laguna-s-2.1-free"),
                ("agy", "agy/gpt-5-6")]
    try:
        mr.cache_leeren = spy_cache_leeren
        mr.bekannte_namen = fake_bekannte_namen
        erg = mw.pruefe(kategorie_fn=lambda: _kategorie(gelistet),
                        namen_fn=None)  # DEFAULT-Pfad = echter Registry-Weg
    finally:
        mr.cache_leeren = orig_clear
        mr.bekannte_namen = orig_namen

    assert zustand["cleared"] is True, "cache_leeren() muss VOR dem Read laufen"
    assert erg["live_ok"] is False
    assert erg["fehler"]
    assert any("AUSFALL" in f["text"] for f in erg["fehler"])
    # Kein Halb-Diff aus der degradierten Teilliste.
    assert erg["tot"] == []
    assert erg["uneingeordnet"] == []


def test_live_leser_exception():
    """Harter-Bruch-Zweig des LIVE-Lesers (_lade_live except Exception): wirft der
    Live-Leser selbst (nicht kategorie_fn), muss der Ausfall als Befund erscheinen
    und beide Diffs unterdrueckt werden. Diskriminativ: Loeschen des Handlers -> rot."""
    def kaputt_live(melder=None):
        raise RuntimeError("opencode-Prozess abgestuerzt")
    gelistet = [("claude", "opus-4-8"), ("agy", "agy/gpt-5-6")]
    erg = mw.pruefe(kategorie_fn=lambda: _kategorie(gelistet),
                    namen_fn=kaputt_live)
    assert erg["live_ok"] is False
    assert erg["gelistet_ok"] is True
    assert len(erg["fehler"]) == 1
    assert erg["fehler"][0]["quelle"] == "live"
    assert "model_registry.bekannte_namen() ausgefallen" in erg["fehler"][0]["text"]
    assert erg["tot"] == []
    assert erg["uneingeordnet"] == []


def test_e0_governance_gefiltertes_modell_ist_kein_toter_zugang():
    """E0-Kern: der Live-Leser liest das UNGEFILTERTE Inventar (bekannte_namen).

    Ein Modell, das die Governance-Filter (GESPERRT / KONTO_ALLOWLIST / Zen) aus
    `alle_kandidaten()` werfen wuerden, das aber real EXISTIERT, steht im Inventar
    und darf NICHT als 'tot' erscheinen — genau der Fehlalarm, den E0 abschafft
    (Bauart 24). Ein wirklich verschwundenes Modell erscheint weiterhin als tot."""
    gelistet = [
        ("opencode", "opencode/mimo-v2.5-free"),   # existiert, aber GESPERRT
        ("claude", "claude-opus-4-8"),
        ("opencode", "zai-coding-plan/glm-4.7"),   # fehlt im Inventar -> tot
    ]
    inventar = [
        ("opencode", "opencode/mimo-v2.5-free"),
        ("claude", "claude-opus-4-8"),
    ]
    erg = mw.pruefe(kategorie_fn=lambda: _kategorie(gelistet),
                    namen_fn=_live_fn(inventar))
    # Governance-gefiltert, aber real vorhanden -> KEIN Fehlalarm.
    assert ("opencode", "opencode/mimo-v2.5-free") not in erg["tot"]
    # Real verschwunden -> weiterhin korrekt als tot erkannt.
    assert ("opencode", "zai-coding-plan/glm-4.7") in erg["tot"]
    assert erg["fehler"] == []


def _canned(tot=(), uneingeordnet=(), fehler=()):
    """Fertiges pruefe()-Ergebnis, um main()s Exit-Logik direkt zu testen."""
    return {
        "tot": list(tot), "uneingeordnet": list(uneingeordnet), "ausgeschlossen": [],
        "nicht_gefuehrt": [],
        "fehler": list(fehler), "n_gelistet": 1, "n_live": 1,
        "gelistet_ok": not fehler, "live_ok": not fehler,
    }


def test_main_exit_konvention():
    """C1: main([...]) WIRKLICH aufrufen — nicht nur die Exit-Formel nachbilden.
    So faengt der Test einen Defekt in main()s Exit-Logik (:214)."""
    orig = mw.pruefe
    try:
        mw.pruefe = lambda *a, **k: _canned()                       # clean
        assert mw.main([]) == 0
        mw.pruefe = lambda *a, **k: _canned(tot=[("a", "x")])       # Drift
        assert mw.main([]) == 1
        mw.pruefe = lambda *a, **k: _canned(                        # Ausfall
            fehler=[{"quelle": "live", "text": "REGISTRY-AUSFALL: x"}])
        assert mw.main([]) == 1
        # --nur-drift-Pfad laeuft ebenfalls durch main() (Exit unveraendert).
        mw.pruefe = lambda *a, **k: _canned(uneingeordnet=[("c", "z")])
        assert mw.main(["--nur-drift"]) == 1
    finally:
        mw.pruefe = orig


if __name__ == "__main__":
    import traceback
    fehler = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok   %s" % name)
            except Exception:  # noqa: BLE001
                fehler += 1
                print("FAIL %s" % name)
                traceback.print_exc()
    raise SystemExit(1 if fehler else 0)
