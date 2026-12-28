#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Liest die Hand-Kategorisierung REFERENZ_Modell-Kategorien-v0.md als Wertungs-Quelle.

Laien-Ebene: Dieses Programm liest die von Hand gepflegte Modell-Liste (zwei
Tabellen in einer Markdown-Datei) und liefert fuer jeden Abrufnamen, wie stark
das Modell ist, wofuer es taugt und ob es aufs Abstellgleis gehoert. Es misst
nichts selbst, es gibt nur wieder, was in der Referenz-Datei steht.

SYS-MODELLKARTE-01 Welle 1 (reiner Leser): Es liest die zwei Markdown-Tabellen
und verbindet sie ueber die Spalte `basismodell`. Das Verdrahten dieser Werte in
die Pruefer-/Bauer-Sortierung ist NICHT Teil dieser Welle.

Datenvertrag (Referenz-Datei ist die Wahrheit):
- Tabelle A: `basismodell · hersteller · staerke · klein · einsatz_primaer · einsatz_zweit
  · quelle · beleg/ableitung · freigabe` — das Urteil je echtem Modell.
- Tabelle B: `cli · model · basismodell · abo · denkstufe · speed_variante ·
  abstellgleis` — alle Abrufnamen; Join-Schluessel ist `basismodell`.

`freigabe` ist `—` (keine Erlaubnis) oder eine Komma-Liste aus `pruefung`,
`bau`, `bau-aufsicht`, `recon`, `routing`, `code-review`. `code-review` erlaubt
nur den festen Code-Review, weder allgemeine Pruefung noch Bau. Unbekannte Tokens brechen
laut ab; eine leere Zelle gibt keine Erlaubnis. `routing` ist eine
Hans-Zuweisung, keine Messung und noch ohne Verbraucher in dieser Welle.
Alle Pruef-Arten, auch `treue`, ziehen Pruefer und Ersatz aus `pruefung`
(Hans-Entscheid 2026-11-04, Ticket #1195); die fruehere Freigabe `treue` ist
entfallen — ein uebrig gebliebenes Token bricht laut ab.
"""

from __future__ import annotations

from typing import Optional

import modellkarte_tabellen as _tabellen
from modellkarte_tabellen import (
    _REFERENZ_PFAD,
    _parse_tabelle, _finde_header, ModellkarteError, lese_zeilen,
)

import model_registry

# Bestehende Konsumenten (pruef_freigabe) und Test-Naht bleiben wirksam.
_REPO_ROOT = _tabellen._REPO_ROOT

# Staerke-Label -> Rang. frontier stark, leicht-schnell schwach.
_RANG_MAP = {
    "frontier": 2,
    "stark": 1,
    "leicht-schnell": 0,
}

_FREIGABEN = frozenset({"pruefung", "bau", "bau-aufsicht", "recon", "routing", "code-review"})


def _leere(zelle: str) -> Optional[str]:
    """`—` oder leer -> None; sonst der ge-strippte Wert."""
    wert = zelle.strip()
    if wert == "" or wert == "—":
        return None
    return wert


def kategorie_quelle() -> dict:
    """Liest die Referenz-Datei und liefert je Abrufname (cli, model) das Urteil.

    Rueckgabe:
        {(cli, model): {"rang": int, "einsatz": str|None, "abgestellt": bool,
                         "freigabe": frozenset[str], "klein": bool,
                         "basismodell": str}}
        - rang: aus Tabelle-A-`staerke` (frontier=2, stark=1, leicht-schnell=0)
        - einsatz: aus Tabelle-A-`einsatz_primaer` (String oder None)
        - abgestellt: True wenn Tabelle-B-`abstellgleis` == "ja"
        - freigabe: Tokens aus Tabelle A; `—`, leere Zelle, Pilot-CLI oder Claude-Kurzname = leere Menge
        - basismodell: der Join-Schluessel (Tabelle-A-`basismodell`), damit ein
          Aufrufer pro echtem Modell entdupeln kann (mehrere Abrufnamen -> ein Basis)

    Wirft ModellkarteError, wenn ein Tabelle-B-`basismodell` in Tabelle A fehlt
    (Daten-Drift), ein Staerke-Label oder ein Freigabe-Token unbekannt ist.
    """
    zeilen = lese_zeilen(_REFERENZ_PFAD)

    # Tabelle A: Header beginnt mit `basismodell | hersteller`.
    idx_a = _finde_header(zeilen, "basismodell", "hersteller")
    rohe_a = _parse_tabelle(zeilen, idx_a)

    # Tabelle B: Header beginnt mit `cli | model`.
    idx_b = _finde_header(zeilen, "cli", "model")
    rohe_b = _parse_tabelle(zeilen, idx_b)

    # Tabelle A nach basismodell indizieren.
    urteil_je_basis: dict[str, dict] = {}
    for satz in rohe_a:
        basis = satz.get("basismodell", "").strip()
        if not basis:
            continue
        staerke = satz.get("stärke", "").strip()
        if staerke not in _RANG_MAP:
            raise ModellkarteError(
                f"Unbekanntes Stärke-Label '{staerke}' bei basismodell '{basis}' "
                f"(erlaubt: {sorted(_RANG_MAP)})"
            )
        roh_freigabe = satz.get("freigabe", "").strip()
        freigabe = frozenset(
            token.strip() for token in roh_freigabe.split(",")
        ) if roh_freigabe and roh_freigabe != "—" else frozenset()
        unbekannt = freigabe - _FREIGABEN
        if unbekannt:
            raise ModellkarteError(
                f"Unbekanntes Freigabe-Token {sorted(unbekannt)} bei basismodell "
                f"'{basis}' (erlaubt: {sorted(_FREIGABEN)})"
            )
        klein_wert = satz["klein"].strip()
        if klein_wert not in {"ja", "—"}:
            raise ModellkarteError(f"Unbekanntes klein-Kennzeichen '{klein_wert}' bei '{basis}'")
        urteil_je_basis[basis] = {
            "klein": klein_wert == "ja",
            "rang": _RANG_MAP[staerke],
            "einsatz": _leere(satz.get("einsatz_primär", "")),
            "freigabe": freigabe,
        }

    # Tabelle B ueber basismodell an Tabelle A joinen.
    ergebnis: dict = {}
    for satz in rohe_b:
        cli = satz.get("cli", "").strip()
        model = satz.get("model", "").strip()
        basis = satz.get("basismodell", "").strip()
        if basis not in urteil_je_basis:
            raise ModellkarteError(
                f"Daten-Drift: basismodell '{basis}' (Abrufname '{cli}/{model}') "
                f"aus Tabelle B fehlt in Tabelle A — kein Urteil ableitbar."
            )
        urteil = urteil_je_basis[basis]
        abgestellt = satz.get("abstellgleis", "").strip() == "ja"
        # Plan Ec / W-PI-FREI-1 F1: CLIs in PILOT_CLIS (heute kein einziger)
        # erben ihre Freigabe nicht — die Sperre haengt an der einzigen Quelle
        # model_registry.PILOT_CLIS; Claude-Kurznamen tragen wegen wanderndem
        # Ziel ebenfalls keine Freigabe, volle Kennungen erben ueber `basismodell`.
        ohne_freigabe = (cli in model_registry.PILOT_CLIS
                         or (cli == "claude" and model in model_registry.CLAUDE_ALIASE))
        freigabe = frozenset() if ohne_freigabe else urteil["freigabe"]
        ergebnis[(cli, model)] = {
            "klein": urteil["klein"],
            "rang": urteil["rang"],
            "einsatz": urteil["einsatz"],
            "abgestellt": abgestellt,
            "freigabe": freigabe,
            "basismodell": basis,
        }
    return ergebnis


def klein(cli: str, model: str) -> bool:
    """Kleinliste laut Tabelle A; unabhaengig von Staerke und Freigabe."""
    urteil = kategorie_quelle().get((cli, model))
    return urteil is not None and urteil["klein"]


def einzweck_modelle() -> list[dict]:
    """Feste Wahlen aus Tabelle C, keine Freigabe und keine Skript-Umschaltung."""
    zeilen = lese_zeilen(_REFERENZ_PFAD)
    return _parse_tabelle(zeilen, _finde_header(zeilen, "zweck", "fundstelle"))


# --------------------------------------------------------------------------- #
# Bau-Freigabe (SYS-HELFER-FREIGABE-01 B.1/B.2) — Leser, keine neue Freigabe
# --------------------------------------------------------------------------- #

#: Tokens, die ein Modell zum Bauen freigeben. Dieselbe Menge wie
#: eskalation.BAU_FREIGABEN und build._hat_bau_freigabe.
_BAU_FREIGABEN = frozenset({"bau", "bau-aufsicht"})

#: Messfakt, keine Freigabe: Alias-Ziele stehen ausschliesslich in Tabelle B.
#: Gemessen auf zwei Wegen: Helfer-Laufprotokoll und CLI-`modelUsage` (#5536).
AGENT_ALIAS_STAND = "2026-12-25, Claude Code 2.1.356; sonnet/opus: 5.6, haiku: 5.5; fable ungemessen (#5536)"


def bau_freigegeben(cli, model) -> bool:
    """Darf (cli, model) bauen? Nur {"bau","bau-aufsicht"} zaehlen.

    Wirft bei unlesbarer Karte (kategorie_quelle), damit ein Lese-Ausfall nicht
    als "niemand freigegeben" erscheint.
    """
    urteil = kategorie_quelle().get((cli, model))
    if urteil is None:
        return False
    return bool(urteil["freigabe"] & _BAU_FREIGABEN)


def bau_freigegebene() -> list:
    """Alle Bauer als [(cli, model)] in der Reihenfolge der Karte."""
    return [(cli, model)
            for (cli, model), urteil in kategorie_quelle().items()
            if urteil["freigabe"] & _BAU_FREIGABEN]


def routing_freigegebene() -> list:
    """Alle Modelle mit Freigabe `routing` als [(cli, model)] in der Reihenfolge der Karte.

    SYS-WORKER-01 W1-E2b: Quelle fuer den Worker-Starter (`scripts/worker_start.py`).
    Wie `bau_freigegebene` ohne Ersatz: wirft `ModellkarteError` bei unlesbarer
    Karte (kategorie_quelle), damit ein Lese-Ausfall nicht als "niemand
    freigegeben" erscheint.
    """
    return [(cli, model)
            for (cli, model), urteil in kategorie_quelle().items()
            if "routing" in urteil["freigabe"]]


def agent_alias(name: str) -> str:
    """Claude-Kurzname -> erster voller Claude-Abrufname derselben Tabellen-B-Basis.

    Nur `model_registry.CLAUDE_ALIASE` werden aufgeloest. Andere Namen und
    Kurznamen ohne vollen Claude-Zugang bleiben unveraendert. Auch das
    ungemessene `fable` folgt seinem vorhandenen Tabellen-B-Eintrag.
    Eine unlesbare Karte wirft ModellkarteError, damit der Waechter sperrt.
    """
    if name not in model_registry.CLAUDE_ALIASE:
        return name
    try:
        quelle = kategorie_quelle()
    except (OSError, UnicodeError) as exc:
        raise ModellkarteError(f"Alias-Karte unlesbar: {exc}") from exc
    alias = quelle.get(("claude", name))
    if alias is None:
        return name
    for (cli, model), urteil in quelle.items():
        if (cli == "claude" and model not in model_registry.CLAUDE_ALIASE
                and urteil["basismodell"] == alias["basismodell"]):
            return model
    return name


if __name__ == "__main__":
    quelle = kategorie_quelle()
    print(f"{len(quelle)} Abrufnamen gelesen.")
    for (cli, model), urteil in list(quelle.items())[:5]:
        print(f"  ({cli}, {model}) -> {urteil}")
