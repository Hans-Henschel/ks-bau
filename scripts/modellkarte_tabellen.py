#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reiner Markdown-Tabellen-Leser der Modellkarte, ohne Registry-Abhaengigkeit."""
import os

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REFERENZ_PFAD = os.path.join(
    _REPO_ROOT, "docs", "referenz", "REFERENZ_Modell-Kategorien-v0.md"
)


_FREIGABEN = frozenset({"pruefung", "bau", "bau-aufsicht", "recon", "routing", "code-review"})


class ModellkarteError(RuntimeError):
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
        zellen = _split_zeile(zeilen[i])
        if len(zellen) != len(header):
            raise ModellkarteError(
                f"Abgeschnittene/falsche Tabellenzeile {i + 1}: "
                f"{len(zellen)} statt {len(header)} Spalten")
        ergebnis.append(dict(zip(header, zellen)))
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
    try:
        with open(ziel, encoding="utf-8") as datei:
            return datei.read().splitlines()
    except (OSError, UnicodeError) as exc:
        raise ModellkarteError(f"{ziel}: Karte nicht lesbar: {exc}") from exc


def freigaben(wert):
    """Einzige Token-Pruefung fuer beide Kartenleser."""
    tokens = frozenset(t.strip() for t in wert.split(",")) if wert not in {"", "—"} else frozenset()
    unbekannt = tokens - _FREIGABEN
    if unbekannt:
        raise ModellkarteError(f"Unbekanntes Freigabe-Token {sorted(unbekannt)}")
    return tokens


def pruefe_tabellen(zeilen, pfad=None):
    """Gemeinsamer Datenvertrag A/B; ungueltig ist nie eine leere Freigabeliste.

    Liefert die geprueften Rohzeilen ohne Registry-Import. Die Registry wendet
    diesen Vertrag beim ersten Zugriff auf die Kartenliste an, nicht beim Import.
    """
    ziel = _REFERENZ_PFAD if pfad is None else pfad
    try:
        a, b = [
            _parse_tabelle(zeilen, _finde_header(zeilen, *anfang))
            for anfang in (("basismodell", "hersteller"), ("cli", "model"))
        ]
        for name, saetze, pflicht in (
            ("A", a, {"basismodell", "hersteller", "stärke", "klein", "freigabe"}),
            ("B", b, {"cli", "model", "basismodell", "abstellgleis"}),
        ):
            if not saetze:
                raise ModellkarteError(f"Tabelle {name} ist leer")
            for satz in saetze:
                fehlt = pflicht - satz.keys()
                if fehlt:
                    raise ModellkarteError(f"Tabelle {name}: Pflichtspalten fehlen: {sorted(fehlt)}")
        basis = {}
        for satz in a:
            name = satz["basismodell"]
            if not name or not satz["hersteller"] or name in basis:
                raise ModellkarteError(f"Leeres/doppeltes Basismodell oder Hersteller: '{name}'")
            try:
                freigaben(satz["freigabe"])
            except ModellkarteError as exc:
                raise ModellkarteError(f"{exc} bei basismodell '{name}'") from exc
            if satz["stärke"] not in {"frontier", "stark", "leicht-schnell"}:
                raise ModellkarteError(f"Unbekanntes Stärke-Label '{satz['stärke']}' bei '{name}'")
            if satz["klein"] not in {"ja", "—"}:
                raise ModellkarteError(f"Unbekanntes klein-Kennzeichen '{satz['klein']}' bei '{name}'")
            basis[name] = satz
        gesehen = set()
        for satz in b:
            name = satz["basismodell"]
            if name not in basis:
                raise ModellkarteError(f"Daten-Drift: basismodell '{name}' aus Tabelle B fehlt in Tabelle A")
            paar = (satz["cli"], satz["model"])
            if not all(paar) or paar in gesehen:
                raise ModellkarteError(f"Leerer/doppelter Abrufname: {paar}")
            gesehen.add(paar)
        if not any(freigaben(basis[s["basismodell"]]["freigabe"]) for s in b):
            raise ModellkarteError("Abgeleitete Freigabeliste ist leer; kein Abschalten des Filters")
        return a, b
    except ModellkarteError as exc:
        raise ModellkarteError(f"{ziel}: {exc}") from exc
