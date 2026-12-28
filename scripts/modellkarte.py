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
- Tabelle A: `basismodell · hersteller · staerke · einsatz_primaer · einsatz_zweit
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

import os
from typing import Optional

import model_registry

# Referenz-Pfad CWD-unabhaengig auf __file__ ankern: scripts/ liegt unter
# Repo-Root, die Referenz unter docs/referenz/ (SYS-SCHLANK-01 E4, #1398).
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REFERENZ_PFAD = os.path.join(
    _REPO_ROOT, "docs", "referenz", "REFERENZ_Modell-Kategorien-v0.md"
)

# Staerke-Label -> Rang. frontier stark, leicht-schnell schwach.
_RANG_MAP = {
    "frontier": 2,
    "stark": 1,
    "leicht-schnell": 0,
}

_FREIGABEN = frozenset({"pruefung", "bau", "bau-aufsicht", "recon", "routing", "code-review"})


class ModellkarteError(Exception):
    """Daten-Drift in der Referenz-Datei (z.B. Join-Schluessel ohne Tabelle-A-Zeile)."""


def _leere(zelle: str) -> Optional[str]:
    """`—` oder leer -> None; sonst der ge-strippte Wert."""
    wert = zelle.strip()
    if wert == "" or wert == "—":
        return None
    return wert


def _split_zeile(zeile: str) -> list[str]:
    """Eine Markdown-Tabellenzeile in ihre Zellen zerlegen (aeussere Pipes weg)."""
    roh = zeile.strip()
    # Fuehrende/abschliessende Pipe entfernen, dann an `|` splitten.
    if roh.startswith("|"):
        roh = roh[1:]
    if roh.endswith("|"):
        roh = roh[:-1]
    return [z.strip() for z in roh.split("|")]


def _ist_trennzeile(zeile: str) -> bool:
    """Trennzeile unter dem Header (`|---|---|`) — nur Pipes, Striche, Doppelpunkte."""
    kern = (
        zeile.strip()
        .replace("|", "")
        .replace("-", "")
        .replace(":", "")
        .replace(" ", "")
    )
    return kern == "" and "-" in zeile


def _parse_tabelle(zeilen: list[str], start_idx: int) -> list[dict]:
    """Liest die Datenzeilen einer Markdown-Tabelle ab dem Header-Index.

    Erwartet, dass `zeilen[start_idx]` die Header-Zeile ist. Liest Header,
    ueberspringt die Trennzeile und sammelt die Datenzeilen bis zur naechsten
    Leerzeile / `---`-Trennung / `##`-Ueberschrift / Nicht-Tabellen-Zeile.
    Gibt je Datenzeile ein dict {header_spalte: wert} zurueck.
    """
    header = _split_zeile(zeilen[start_idx])
    zeilen_out: list[dict] = []
    i = start_idx + 1
    # Trennzeile ueberspringen.
    if i < len(zeilen) and _ist_trennzeile(zeilen[i]):
        i += 1
    while i < len(zeilen):
        roh = zeilen[i].strip()
        if roh == "" or roh.startswith("---") or roh.startswith("##"):
            break
        if not roh.startswith("|"):
            break
        zellen = _split_zeile(zeilen[i])
        # Header und Datenzeile per Spaltenposition verheiraten.
        satz = {}
        for spalte, zelle in zip(header, zellen):
            satz[spalte] = zelle
        zeilen_out.append(satz)
        i += 1
    return zeilen_out


def _finde_header(zeilen: list[str], erste_spalte: str, zweite_spalte: str) -> int:
    """Index der Header-Zeile finden, deren erste zwei Spalten passen."""
    for idx, zeile in enumerate(zeilen):
        roh = zeile.strip()
        if not roh.startswith("|"):
            continue
        zellen = _split_zeile(zeile)
        if len(zellen) >= 2 and zellen[0] == erste_spalte and zellen[1] == zweite_spalte:
            return idx
    raise ModellkarteError(
        f"Tabellen-Header nicht gefunden (erwartet Spalten '{erste_spalte}' | '{zweite_spalte}')"
    )


def kategorie_quelle() -> dict:
    """Liest die Referenz-Datei und liefert je Abrufname (cli, model) das Urteil.

    Rueckgabe:
        {(cli, model): {"rang": int, "einsatz": str|None, "abgestellt": bool,
                         "freigabe": frozenset[str],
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
    with open(_REFERENZ_PFAD, encoding="utf-8") as f:
        zeilen = f.read().splitlines()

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
        urteil_je_basis[basis] = {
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
            "rang": urteil["rang"],
            "einsatz": urteil["einsatz"],
            "abgestellt": abgestellt,
            "freigabe": freigabe,
            "basismodell": basis,
        }
    return ergebnis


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
