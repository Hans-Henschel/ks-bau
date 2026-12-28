#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modellkarte-Waechter (SYS-MODELLKARTE-01 Welle 6, reiner Pruef-Lauf).

Laien-Ebene: Ein kleiner Kontroll-Lauf, der EINMALIG fragt: steht in der von
Hand gepflegten Modell-Liste noch etwas, das es live nicht mehr gibt — und gibt
es Live-Zugaenge, die noch keiner in die Liste einsortiert hat? Er meldet beides,
aendert aber NICHTS von selbst (keine Selbst-Pflege, kein Schreiben).

Tech-Ebene: Zwei-Wege-Mengen-Diff zwischen den GELISTETEN Abrufnamen (Tabelle B
der Referenz, gelesen ueber `modellkarte.kategorie_quelle()`) und den LIVE-Zugaengen
(`model_registry.bekannte_namen()`, fuer Claude unabhaengig
`model_registry.claude_katalog_modelle()` aus `anthropic.models`). Beide Richtungen:
  1. Toter Zugang     : (cli, model) in Tabelle B, aber live nicht vorhanden.
     Claude-Ausnahme: Kurznamen werden nicht mit Katalog-IDs verglichen;
     nur gemessene Namen aus Tabelle D melden Katalog-Verzug (#5277).
  2. Uneingeordneter  : (cli, model) live vorhanden, aber nicht in Tabelle B.

INVENTAR statt gefilterter Auswahl (SYS-MODELLWAHL-01 E0): der Live-Read zieht
das reine ZUGANGS-Inventar aus `model_registry.bekannte_namen()` — NICHT die
governance-gefilterte `alle_kandidaten()`. Grund (Bauart 24,
Befund-Akte MEMO_Bau-Fehlerbilder): `alle_kandidaten()` wirft `GESPERRT`-/
`KONTO_ALLOWLIST`-/Zen-gefilterte, real EXISTIERENDE Modelle heraus und meldet
das nur als Governance-HINWEIS (kein AUSFALL). Der Waechter unterdrueckt aber nur
AUSFALL, nicht HINWEIS -> jedes bewusst gefilterte Modell erschiene faelschlich
als `tot` (Fehlalarm). `bekannte_namen()` ist die ungefilterte Existenz-Frage
("welche Modelle GIBT es?") und faengt genau diesen Fehlalarm ab, ohne die
existenz-bedingte Erkennung eines wirklich verschwundenen Modells zu verlieren.

Datenquellen werden WIEDERVERWENDET, nicht neu geparst:
  - GELISTET: `modellkarte.kategorie_quelle()` -> {(cli, model): {...}}. Die
    Schluessel sind die gelisteten (cli, model)-Paare (W1, scripts/modellkarte.py).
  - LIVE:     `model_registry.bekannte_namen()` -> {cli: [modellname, ...]}.
    Claude wird durch `claude_katalog_modelle()` ersetzt, weil die Wahl-Namen
    seit #5536 aus der Karte kommen. Ohne Katalog ist Claude nicht pruefbar.

Disziplin (Anti-Pflaster, keine stillen Limits): faellt ein Leser aus (Exception),
ist das ein EXPLIZITER Befund in der Ausgabe — kein stiller `{}`/Absturz, und der
Diff der ausgefallenen Seite wird unterdrueckt statt irrefuehrend halb berechnet.

Meldet statt zu raten: KEINE Auto-Korrektur, KEIN Schreiben in die Referenz,
keine Selbst-Pflege der Liste. „Read-only" gilt praezise fuer die Referenz-Datei
(sie wird nur gelesen, nie veraendert). Der LIVE-Leser dagegen ruft die
registrierten CLIs real ab — `model_registry.bekannte_namen()` startet
`opencode`/`agy models`-Prozesse; `claude_katalog_modelle()` liest den
Claude-Katalog. Kein Netz-/Datei-SCHREIB-Zugriff.

Exit-Konvention: 0 = deckungsgleich & fehlerfrei · 1 = Drift ODER Leser-Ausfall.
    (Bewusst abweichend von `owner_drift_check.py`, das als reiner Hygiene-Report
     IMMER 0 zurueckgibt: hier soll der Pruef-Lauf CI-tauglich ein Signal geben.)

Aufruf:
    python scripts/modellkarte_waechter.py            -> Report nach stdout
    python scripts/modellkarte_waechter.py --nur-drift -> nur die beiden Drift-Listen
"""

from __future__ import annotations

import argparse
import os
import sys

# scripts/ als Import-Wurzel verankern (CWD-unabhaengig), wie die Nachbardateien
# (eskalation.py:52-57). Beide Haus-Module liegen in scripts/.
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_HERE)
for _p in (_HERE, _REPO_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# --- Leser (fail-soft, aber laut) ------------------------------------------
def _lade_gelistet(kategorie_fn, fehler):
    """Gelistete (cli, model)-Schluessel aus Tabelle B. Ausfall -> Befund + leere Menge."""
    try:
        if kategorie_fn is None:
            import modellkarte  # noqa: PLC0415 (lazy: Test kann injizieren)
            kategorie_fn = modellkarte.kategorie_quelle
        quelle = kategorie_fn() or {}
        return set(quelle.keys()), True
    except Exception as e:  # noqa: BLE001 — jeder Ausfall wird sichtbarer Befund
        fehler.append({
            "quelle": "gelistet",
            "text": "modellkarte.kategorie_quelle() ausgefallen: %r" % (e,),
        })
        return set(), False


def _lade_live(namen_fn, fehler):
    """Live (cli, model)-Paare aus dem ZUGANGS-INVENTAR. Ausfall -> Befund + leere Menge.

    SYS-MODELLWAHL-01 E0: Inventar-Quelle ist `model_registry.bekannte_namen()`
    ({cli: [modellname, ...]}), NICHT `alle_kandidaten()`. `bekannte_namen()` ist
    die reine Existenz-Frage ohne die Governance-Verengung (GESPERRT /
    KONTO_ALLOWLIST / Zen-Ausschluss). So faerbt ein bewusst gefiltertes, real
    existierendes Modell den Waechter NICHT mehr falsch-rot (Bauart 24).

    ZWEI Ausfallmodi werden BEIDE laut behandelt:
      (a) Exception (harter Bruch) -> Befund + leere Menge, live_ok=False.
      (b) STILLE Degradation: `model_registry.bekannte_namen()` wirft bei
          CLI-Ausfall KEINE Exception — `_namen_fuer_cli` reicht den `melder` an
          `opencode_modelle`/`agy_modelle`/`claude_modelle` durch
          (model_registry.py:739-757), die intern abfangen, eine TEILliste (leere
          Liste = Ausfall) zurueckgeben UND `melder("...AUSFALL...")` rufen. Faellt
          z.B. opencode aus, kaeme nur Claudes Teilliste zurueck und
          `gelistet - live` meldete FALSCHE tote Zugaenge. Der AUSFALL-Halb-Diff-
          Schutz bleibt darum UNVERAENDERT erhalten: `bekannte_namen` transportiert
          das AUSFALL-Signal ueber DENSELBEN `melder`-Sammler wie `alle_kandidaten`
          zuvor — fing er eine AUSFALL-Zeile ein, wird der Live-Read wie ein
          Leser-Ausfall behandelt (live_ok=False, AUSFALL-Zeilen als Befunde) — der
          Guard in `pruefe` unterdrueckt dann BEIDE Diffs. Kein Halb-Diff aus einer
          still degradierten Teilliste.

    Injektions-Naht (Tests): der Live-Leser wird IMMER mit `melder=<sammler>`
    aufgerufen (wie das echte `bekannte_namen(melder=...)`). Ein injiziertes
    `namen_fn` MUSS daher das Keyword `melder` annehmen UND ein
    {cli: [modellname, ...]}-dict liefern — so kann ein Test den realen
    Degrade-Fall (Teilliste + AUSFALL-Signal OHNE Exception) treiben.
    """
    ausfall_zeilen = []

    def _sammler(text):
        # Beide Degrade-Signale tragen "AUSFALL" (REGISTRY-AUSFALL/KATALOG-AUSFALL).
        if "AUSFALL" in (text or ""):
            ausfall_zeilen.append(text)

    try:
        if namen_fn is None:
            import model_registry  # noqa: PLC0415 (lazy: Test kann injizieren)
            # FRISCHER READ ERZWINGEN (schliesst die gecachte-Ausfall-Luecke):
            # `model_registry` cached die Modell-Listen (`_CACHE`). Bei Cache-
            # Treffer gibt `opencode_modelle`/agy/claude/katalog die gecachte —
            # evtl. degradierte — Liste zurueck, BEVOR der melder gebunden/gerufen
            # wird (model_registry.py:467-469). Ein VORHER gecachter Ausfall kaeme
            # dann als stille Teilliste OHNE AUSFALL-Zeile durch -> falscher Diff.
            # Ein Drift-Waechter MUSS ohnehin frisch lesen (alter Cache verfaelscht
            # den Abgleich); `cache_leeren()` re-executed den Read, sodass der
            # melder bei echtem Ausfall zuverlaessig feuert. NUR im echten
            # Registry-Pfad — bei injiziertem `namen_fn` nicht (Tests
            # brauchen das Modul dann nicht).
            model_registry.cache_leeren()
            namen = model_registry.bekannte_namen(melder=_sammler)
            # Die Wahl liest Claude aus der Karte. Drift braucht dagegen eine
            # unabhaengige Quelle, sonst vergliche die Karte sich selbst.
            namen["claude"] = model_registry.claude_katalog_modelle(melder=_sammler) or []
        else:
            namen = namen_fn(melder=_sammler) or {}
        live = {(cli, model)
                for cli, modelle in namen.items()
                for model in (modelle or [])}
    except Exception as e:  # noqa: BLE001 — harter Bruch wird sichtbarer Befund
        fehler.append({
            "quelle": "live",
            "text": "model_registry.bekannte_namen() ausgefallen: %r" % (e,),
        })
        return set(), False

    if ausfall_zeilen:
        # Still degradierter Live-Read: Teilliste ist unvollstaendig -> NICHT
        # diffen. Jede AUSFALL-Zeile als eigener Befund (nicht still schlucken).
        for z in ausfall_zeilen:
            fehler.append({
                "quelle": "live",
                "text": "still degradierter Live-Read (Teilliste unvollstaendig): %s" % z,
            })
        return live, False

    return live, True


# --- Kern-Abgleich ----------------------------------------------------------
def pruefe(kategorie_fn=None, namen_fn=None):
    """Zwei-Wege-Abgleich Tabelle B <-> Live. Gibt DATEN zurueck (kein Print).

    Parameter (fuer Tests injizierbar; Default = die echten Haus-Leser):
        kategorie_fn : () -> {(cli, model): {...}}   (Default modellkarte.kategorie_quelle)
        namen_fn     : () -> {cli: [modellname, ...]} (Default model_registry.bekannte_namen)

    Rueckgabe (dict):
        tot            : sortierte Liste (cli, model) — gelistet, aber live weg.
        uneingeordnet  : sortierte Liste (cli, model) — live, aber nicht gelistet.
        nicht_gefuehrt : sortierte Claude-Paare — nur im Katalog fehlend, kein Drift.
        ausgeschlossen : sortierte Liste (cli, model) — bewusst gesperrtes Konto.
        fehler         : Liste von {quelle, text} — ausgefallene Leser (leer = clean).
        n_gelistet     : Anzahl gelisteter Paare.
        n_live         : Anzahl Live-Paare.
        gelistet_ok    : bool — Gelistet-Leser fehlerfrei geladen.
        live_ok        : bool — Live-Leser fehlerfrei geladen.

    Fail-soft laut: faellt ein Leser aus, bleibt `fehler` gefuellt UND der Diff
    wird unterdrueckt (tot/uneingeordnet leer) — statt aus einer halb geladenen
    Seite falschen Drift zu behaupten. Der Befund traegt das Signal, nicht der Diff.
    """
    fehler = []
    gelistet, gelistet_ok = _lade_gelistet(kategorie_fn, fehler)
    live, live_ok = _lade_live(namen_fn, fehler)

    nicht_gefuehrt = []
    if gelistet_ok and live_ok:
        import model_registry  # lazy: Kartenfehler werden oben als Befund gefangen
        # Kurznamen sind CLI-Aliasse, keine Katalog-Kennungen. Nur Tabelle D
        # belegt Katalog-Verzug; sonst ist ein fehlender voller Name Drift.
        aliase = {("claude", name) for name in model_registry.CLAUDE_ALIASE}
        gelistet = gelistet - aliase
        live = live - aliase
        fehlend = gelistet - live
        gemessen = model_registry._kartenbestand()[2]
        nicht_gefuehrt = sorted(paar for paar in fehlend
                                if paar[0] == "claude" and paar[1] in gemessen)
        tot = sorted(fehlend - set(nicht_gefuehrt))
        ausgeschlossen = sorted(
            (cli, model) for cli, model in live - gelistet
            if model_registry.konto(model) in model_registry.CLI_KONTO_AUSSCHLUSS.get(cli, ()))
        uneingeordnet = sorted(live - gelistet - set(ausgeschlossen))
    else:
        # Mindestens ein Leser aus -> kein irrefuehrender Halb-Diff.
        tot = []
        uneingeordnet = []
        ausgeschlossen = []

    return {
        "tot": tot,
        "nicht_gefuehrt": nicht_gefuehrt,
        "uneingeordnet": uneingeordnet,
        "ausgeschlossen": ausgeschlossen,
        "fehler": fehler,
        "n_gelistet": len(gelistet),
        "n_live": len(live),
        "gelistet_ok": gelistet_ok,
        "live_ok": live_ok,
    }


# --- Report (UTF-8 ueber stdout.buffer, auch bei Windows-Konsole) ----------
def _fmt_paar(paar):
    cli, model = paar
    return "%s/%s" % (cli, model)


def render_report(ergebnis):
    """Mensch-Ausgabe: Drift und Katalog-Hinweise getrennt, mit Anzahl."""
    L = []
    L.append("# Modellkarte-Waechter -- Tabelle B vs. Live-Zugaenge")
    L.append("")
    L.append("> Read-only Pruef-Lauf (SYS-MODELLKARTE-01 W6). Meldet Drift, "
             "heilt nichts. Gelistet=%d  Live=%d"
             % (ergebnis["n_gelistet"], ergebnis["n_live"]))
    L.append("")

    fehler = ergebnis["fehler"]
    if fehler:
        L.append("## FEHLER -- Leser ausgefallen (%d)" % len(fehler))
        L.append("")
        for f in fehler:
            L.append("- [%s] %s" % (f["quelle"], f["text"]))
        L.append("")
        L.append("> Diff der ausgefallenen Seite UNTERDRUECKT (kein Halb-Urteil).")
        L.append("")

    tot = ergebnis["tot"]
    uneingeordnet = ergebnis["uneingeordnet"]

    L.append("## Toter Zugang -- gelistet, live weg (%d)" % len(tot))
    L.append("")
    if not tot:
        L.append("_-- keiner._")
    else:
        for paar in tot:
            L.append("- %s" % _fmt_paar(paar))
    L.append("")

    L.append("## Claude -- im Katalog nicht geführt (%d)" % len(ergebnis["nicht_gefuehrt"]))
    L.append("")
    for paar in ergebnis["nicht_gefuehrt"]:
        L.append("- %s (im Katalog nicht geführt; kein Beleg fuer toten Zugang)" % _fmt_paar(paar))
    L.append("")

    L.append("## Uneingeordneter Zugang -- live, nicht in Tabelle B (%d)"
             % len(uneingeordnet))
    L.append("")
    if not uneingeordnet:
        L.append("_-- keiner._")
    else:
        for paar in uneingeordnet:
            L.append("- %s" % _fmt_paar(paar))
    L.append("")

    ausgeschlossen = ergebnis["ausgeschlossen"]
    L.append("## Bewusst ausgeschlossen -- Konto-Ausschluss, kein Drift (%d)"
             % len(ausgeschlossen))
    L.append("")
    if not ausgeschlossen:
        L.append("_-- keiner._")
    else:
        for paar in ausgeschlossen:
            L.append("- %s" % _fmt_paar(paar))
    L.append("")

    if not fehler and not tot and not uneingeordnet:
        if ergebnis["nicht_gefuehrt"]:
            L.append("**OK: kein Zugangsausfall belegt** -- Claude-Katalog unvollstaendig.")
        else:
            L.append("**OK: deckungsgleich** -- Tabelle B und Live-Zugaenge decken sich.")
        L.append("")

    return "\n".join(L) + "\n"


def _hat_drift(ergebnis):
    """True wenn Drift ODER Leser-Ausfall -> Exit 1."""
    return bool(ergebnis["tot"] or ergebnis["uneingeordnet"] or ergebnis["fehler"])


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Modellkarte-Waechter (SYS-MODELLKARTE-01 W6): "
                    "read-only Zwei-Wege-Abgleich Tabelle B <-> Live-Zugaenge.")
    ap.add_argument("--nur-drift", action="store_true",
                    help="Nur die beiden Drift-Listen zeigen (ohne OK-/Kopf-Deko).")
    args = ap.parse_args(argv)

    ergebnis = pruefe()
    text = render_report(ergebnis)

    if args.nur_drift:
        # Kompakte Sicht: nur die Drift-/Fehler-Zeilen (Zeilen mit '- ').
        zeilen = [z for z in text.splitlines()
                  if z.startswith("- ") or z.startswith("## ")]
        text = "\n".join(zeilen) + "\n"

    # Konsole kann cp1252 sein (Windows): UTF-8-Bytes in den Buffer wie
    # owner_drift_check; StringIO und andere bufferlose Senken bekommen Text.
    try:
        sys.stdout.buffer.write(text.encode("utf-8"))
    except (AttributeError, ValueError):
        sys.stdout.write(text)

    return 1 if _hat_drift(ergebnis) else 0


if __name__ == "__main__":
    raise SystemExit(main())
