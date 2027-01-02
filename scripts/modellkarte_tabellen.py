#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reiner Markdown-Tabellen-Leser der Modellkarte, ohne Registry-Abhaengigkeit."""
import os
import re
from datetime import date

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REFERENZ_PFAD = os.path.join(
    _REPO_ROOT, "docs", "referenz", "REFERENZ_Modell-Kategorien-v0.md"
)


_FREIGABEN = frozenset({"pruefung", "bau", "bau-aufsicht", "recon", "routing", "code-review"})
_HERSTELLER_PLATZHALTER = frozenset({
    "unknown", "unbekannt", "unbelegt", "tbd", "offen", "none", "null",
    "na", "n-a", "stealth", "test",
})


def hersteller_belegt(wert):
    """Kanonische Herstellerkennung, kein Platzhalter; kein Sachbeweis der Herkunft."""
    return (isinstance(wert, str) and re.fullmatch(r"[a-z][a-z0-9-]*", wert) is not None
            and wert not in _HERSTELLER_PLATZHALTER)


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


def gemessene_claude_namen(zeilen, tabelle_b):
    """Tabelle D: dokumentierter Katalog-Verzug, niemals eine Freigabe.

    Eine Karte ohne Tabelle D hat keine gemessenen Ausnahmen. Ist D vorhanden,
    sind Header, Datum, Beleg und der Claude-Abrufname in B verpflichtend.
    """
    vorhanden = any(z.startswith("## Tabelle D") or
                     (z.strip().startswith("|") and
                      _split_zeile(z)[:2] == ["model", "gemessen_am"])
                     for z in zeilen)
    if not vorhanden:
        return frozenset()
    idx = _finde_header(zeilen, "model", "gemessen_am")
    if _split_zeile(zeilen[idx]) != ["model", "gemessen_am", "beleg"]:
        raise ModellkarteError("Tabelle D: erwartet model | gemessen_am | beleg")
    abrufnamen = {s["model"] for s in tabelle_b if s["cli"] == "claude"}
    namen = set()
    for satz in _parse_tabelle(zeilen, idx):
        name = satz["model"]
        if not name.startswith("claude-") or name not in abrufnamen:
            raise ModellkarteError(f"Tabelle D: '{name}' fehlt als voller Claude-Name in Tabelle B")
        if name in namen or not satz["beleg"].strip() or satz["beleg"] == "—":
            raise ModellkarteError(f"Tabelle D: doppelter Name oder fehlender Beleg bei '{name}'")
        try:
            datum = date.fromisoformat(satz["gemessen_am"])
        except ValueError as exc:
            raise ModellkarteError(f"Tabelle D: ungueltiges gemessen_am bei '{name}'") from exc
        if datum.isoformat() != satz["gemessen_am"]:
            raise ModellkarteError(f"Tabelle D: gemessen_am muss YYYY-MM-DD sein bei '{name}'")
        namen.add(name)
    return frozenset(namen)


def aufgaben_startnamen(zeilen, tabelle_a, tabelle_b):
    """Optionale Tabelle E: Startname und Beleg je Abrufname und Aufgabe.

    Die ganze Tabelle wird geprueft, auch wenn gerade keine Ausnahme gebraucht
    wird. Eine fehlende Tabelle oder Zeile bedeutet keine Umschreibung.
    """
    anfaenge = [i for i, z in enumerate(zeilen)
                if re.fullmatch(r"## Tabelle E(?: — .+)?", z)]
    koepfe = [i for i, z in enumerate(zeilen)
              if "|" in z and _split_zeile(z)[:2] == ["basismodell", "aufgabe"]]
    if not anfaenge:
        if koepfe:
            raise ModellkarteError("Tabelle E: Header ohne Ueberschrift '## Tabelle E'")
        return {}
    if len(anfaenge) != 1:
        raise ModellkarteError("Tabelle E: mehrfache Ueberschrift")
    start = anfaenge[0] + 1
    ende = next((i for i in range(start, len(zeilen))
                 if zeilen[i].startswith("## ")), len(zeilen))
    if len(koepfe) != 1 or not start <= koepfe[0] < ende:
        raise ModellkarteError("Tabelle E: genau ein Aufgaben-Header im Abschnitt E erforderlich")
    abschnitt = zeilen[start:ende]
    idx = _finde_header(abschnitt, "basismodell", "aufgabe")
    if _split_zeile(abschnitt[idx]) != ["basismodell", "aufgabe", "startet_als", "beleg"]:
        raise ModellkarteError("Tabelle E: erwartet basismodell | aufgabe | startet_als | beleg")
    tabellenende = idx + 1
    if tabellenende < len(abschnitt) and _ist_trennzeile(abschnitt[tabellenende]):
        tabellenende += 1
    while tabellenende < len(abschnitt) and abschnitt[tabellenende].strip().startswith("|"):
        tabellenende += 1
    if any("|" in z for z in abschnitt[:idx] + abschnitt[tabellenende:]):
        raise ModellkarteError("Tabelle E: Tabellenzeile ausserhalb der einen Tabelle")
    basis = {s["basismodell"] for s in tabelle_a}
    gesehen = set()
    ergebnis = {}
    for satz in _parse_tabelle(abschnitt, idx):
        name, aufgabe = satz["basismodell"], satz["aufgabe"]
        schluessel = (name, aufgabe)
        if name not in basis or aufgabe != "pruefung":
            raise ModellkarteError(f"Tabelle E: unbekanntes Basismodell oder Aufgabe: {schluessel}")
        if schluessel in gesehen or satz["beleg"] in {"", "—"}:
            raise ModellkarteError(f"Tabelle E: doppelter Schluessel oder fehlender Beleg: {schluessel}")
        gesehen.add(schluessel)
        abrufe = [s for s in tabelle_b if s["basismodell"] == name]
        zielzugaenge = {(s["cli"], s["abo"]) for s in abrufe
                       if s["model"] == satz["startet_als"]}
        if not zielzugaenge:
            raise ModellkarteError(
                f"Tabelle E: '{satz['startet_als']}' fehlt in Tabelle B fuer '{name}'")
        # startname() bekommt keinen Zugang: jeder gleich geschriebene Name
        # muss deshalb in allen seinen Zugaengen sicher umschreibbar sein.
        umzuschreiben = {s["model"].casefold() for s in abrufe
                        if (s["cli"], s["abo"]) in zielzugaenge}
        for abruf in tabelle_b:
            zugang = (abruf["cli"], abruf["abo"])
            if abruf["model"].casefold() in umzuschreiben and zugang not in zielzugaenge:
                raise ModellkarteError(
                    f"Tabelle E: '{abruf['model']}' kann nicht auf "
                    f"'{satz['startet_als']}' umgeschrieben werden: "
                    f"Ziel fehlt im Zugang {zugang}")
        for abruf in abrufe:
            if (abruf["cli"], abruf["abo"]) in zielzugaenge:
                ergebnis[(abruf["model"].casefold(), aufgabe)] = (satz["startet_als"], satz["beleg"])
    return ergebnis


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
            urteil = basis[name]
            if freigaben(urteil["freigabe"]) and not hersteller_belegt(urteil["hersteller"]):
                raise ModellkarteError(
                    f"Basismodell '{name}': Hersteller {urteil['hersteller']!r} nicht belegt; "
                    "bei Freigabe mit Abrufnamen verlangt: [a-z][a-z0-9-]* "
                    "(kleingeschriebene Kennung, kein Platzhalter)")
            paar = (satz["cli"], satz["model"])
            if not all(paar) or paar in gesehen:
                raise ModellkarteError(f"Leerer/doppelter Abrufname: {paar}")
            gesehen.add(paar)
        if not any(freigaben(basis[s["basismodell"]]["freigabe"]) for s in b):
            raise ModellkarteError("Abgeleitete Freigabeliste ist leer; kein Abschalten des Filters")
        gemessene_claude_namen(zeilen, b)
        aufgaben_startnamen(zeilen, a, b)
        return a, b
    except ModellkarteError as exc:
        raise ModellkarteError(f"{ziel}: {exc}") from exc
