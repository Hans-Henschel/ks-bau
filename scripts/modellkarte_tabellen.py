#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reiner Markdown-Tabellen-Leser der Modellkarte, ohne Registry-Abhaengigkeit."""
import os

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REFERENZ_PFAD = os.path.join(
    _REPO_ROOT, "docs", "referenz", "REFERENZ_Modell-Kategorien-v0.md"
)


class ModellkarteError(Exception):
    """Daten-Drift in der Referenz-Datei."""


def _split_zeile(zeile: str) -> list[str]:
    """Markdown-Zellen ohne aeussere Pipes."""
    roh = zeile.strip()
    if roh.startswith("|"):
        roh = roh[1:]
    if roh.endswith("|"):
        roh = roh[:-1]
    return [z.strip() for z in roh.split("|")]


def _ist_trennzeile(zeile: str) -> bool:
    kern = zeile.strip().replace("|", "").replace("-", "").replace(":", "").replace(" ", "")
    return kern == "" and "-" in zeile


def _parse_tabelle(zeilen: list[str], start_idx: int) -> list[dict]:
    """Zeilen ab Header bis zum Ende der Markdown-Tabelle, nach Spaltenname."""
    header = _split_zeile(zeilen[start_idx])
    ergebnis = []
    i = start_idx + 1
    if i < len(zeilen) and _ist_trennzeile(zeilen[i]):
        i += 1
    while i < len(zeilen):
        roh = zeilen[i].strip()
        if not roh.startswith("|"):
            break
        ergebnis.append(dict(zip(header, _split_zeile(zeilen[i]))))
        i += 1
    return ergebnis


def _finde_header(zeilen: list[str], erste_spalte: str, zweite_spalte: str) -> int:
    """Index der Header-Zeile mit den gesuchten ersten beiden Spalten."""
    for idx, zeile in enumerate(zeilen):
        if zeile.strip().startswith("|"):
            zellen = _split_zeile(zeile)
            if len(zellen) >= 2 and zellen[:2] == [erste_spalte, zweite_spalte]:
                return idx
    raise ModellkarteError(
        f"Tabellen-Header nicht gefunden (erwartet Spalten '{erste_spalte}' | '{zweite_spalte}')"
    )


def lese_zeilen(pfad=None) -> list[str]:
    """Unlesbare Quelle wirft laut; kein Ersatz fuer die einzige Eintragsstelle."""
    ziel = _REFERENZ_PFAD if pfad is None else pfad
    with open(ziel, encoding="utf-8") as datei:
        return datei.read().splitlines()
