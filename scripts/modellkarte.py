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
- Tabelle E (optional): `basismodell · aufgabe · startet_als · beleg` —
  Aufgaben-Startnamen; wird am gemeinsamen Tabellen-Tor mitgeprueft.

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
import sys
from typing import NamedTuple, Optional

_HIER = os.path.dirname(os.path.abspath(__file__))
if _HIER not in sys.path:
    sys.path.insert(0, _HIER)
import modellkarte_tabellen as _tabellen
from modellkarte_tabellen import (
    _REFERENZ_PFAD,
    _parse_tabelle, _finde_header, ModellkarteError, lese_zeilen,
)

import model_registry

# Bestehende Konsumenten (pruef_freigabe) und Test-Naht bleiben wirksam.
_REPO_ROOT = _tabellen._REPO_ROOT
# Bestehende Konsumenten lesen denselben Token-Satz, keine zweite Definition.
_FREIGABEN = _tabellen._FREIGABEN

# Staerke-Label -> Rang. frontier stark, leicht-schnell schwach.
_RANG_MAP = {
    "frontier": 2,
    "stark": 1,
    "leicht-schnell": 0,
}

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

    rohe_a, rohe_b = _tabellen.pruefe_tabellen(zeilen, _REFERENZ_PFAD)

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
        freigabe = _tabellen.freigaben(satz["freigabe"])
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

#: Einzige Definition der Tokens, die ein Modell zum Bauen freigeben.
BAU_FREIGABEN = frozenset({"bau", "bau-aufsicht"})


def hat_bau_freigabe(freigabe):
    """Menge, Liste oder None aus der Karte: nur ausdrueckliche Bau-Tokens."""
    return bool(BAU_FREIGABEN.intersection(freigabe if freigabe is not None else ()))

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
    return hat_bau_freigabe(urteil["freigabe"])


def bau_freigegebene() -> list:
    """Alle Bauer als [(cli, model)] in der Reihenfolge der Karte."""
    return [(cli, model)
            for (cli, model), urteil in kategorie_quelle().items()
            if hat_bau_freigabe(urteil["freigabe"])]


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


def agent_alias(name: str, *, karte=None) -> str:
    """Claude-Kurzname -> erster voller Claude-Abrufname derselben Tabellen-B-Basis.

    Nur `model_registry.CLAUDE_ALIASE` werden aufgeloest. Andere Namen und
    Kurznamen ohne vollen Claude-Zugang bleiben unveraendert. Auch das
    ungemessene `fable` folgt seinem vorhandenen Tabellen-B-Eintrag.
    Eine unlesbare Karte wirft ModellkarteError, damit der Waechter den Ausfall meldet.
    """
    if name not in model_registry.CLAUDE_ALIASE:
        return name
    try:
        quelle = kategorie_quelle() if karte is None else karte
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


# W-MW-4a: die einzige Zuordnung von Lauf-Rollen zu erlaubenden Tokens.
# Eine Menge bedeutet ODER; weitere Anforderungen der Wahl bedeuten UND.
LAUF_ROLLEN_FREIGABEN = {
    **dict.fromkeys(("bauer", "planer", "test-schreiber"), BAU_FREIGABEN),
    **dict.fromkeys(("pruefer", "pruefer-audit", "pruefer-plan", "pruefer-beispiel",
                     "kontra", "treue", "go_nachpruefung", "go_sichtung"),
                    frozenset({"pruefung"})),
    "spaeher": frozenset({"recon"}),
    **dict.fromkeys(("klassifikator", "worker", "abnahme", "hauptsitzung"),
                    frozenset({"routing"})),
    "helfer": BAU_FREIGABEN | {"recon", "routing"},
    **dict.fromkeys(("messung", "smoke"), frozenset(_FREIGABEN)),
}


class StartFreigabe(NamedTuple):
    """Urteil samt aufgeloestem Namen und Liste fuer einen spaeteren Riegel."""

    erlaubt: bool
    meldung: str
    model: str
    freigegebene: tuple[tuple[str, str], ...]


def darf_starten(lauf_rolle, cli, model, *, claude_code_review=False,
                 freigabe_ausnahme=None, karte=None):
    """Nur Erlaubnis, kein Start. Unlesbare Karte wirft laut statt zu erlauben.

    `karte` ist eine optional hineingereichte, bereits gelesene Kategorie-Quelle.
    Die Ausnahme ist ein ausdruecklicher Zweck, nie eine Pruef-Erlaubnis.
    """
    if karte is None:
        karte = kategorie_quelle()
    if cli == "claude":
        model = agent_alias(model, karte=karte)
    if lauf_rolle not in LAUF_ROLLEN_FREIGABEN:
        return StartFreigabe(False, f"Rolle {lauf_rolle}: {cli}/{model} abgelehnt; "
                             "unbekannte Rolle; freigegebene Modelle: keine", model, ())
    noetig = LAUF_ROLLEN_FREIGABEN[lauf_rolle]
    pruef_rolle = noetig == frozenset({"pruefung"})
    if claude_code_review:
        noetig = frozenset({"code-review"})
    frei = tuple((c, m) for (c, m), u in karte.items()
                 if noetig.intersection(u["freigabe"])
                 and (not claude_code_review or lauf_rolle == "pruefer-audit"))
    erlaubt = (cli, model) in frei
    grund = "Freigabe " + "/".join(sorted(noetig))
    if claude_code_review and lauf_rolle != "pruefer-audit":
        erlaubt, grund = False, "Code-Review nur als pruefer-audit"
    if freigabe_ausnahme is not None:
        if not isinstance(freigabe_ausnahme, str) or not freigabe_ausnahme.strip():
            erlaubt, grund = False, "Pflicht-Grund leer"
        elif pruef_rolle:
            erlaubt, grund = False, "keine Freigabe-Ausnahme in Pruef-Rolle"
        elif claude_code_review:
            erlaubt, grund = False, "Code-Review braucht sein Merkmal, keine Ausnahme"
        else:
            erlaubt, grund = True, "FREIGABE-AUSNAHME: " + freigabe_ausnahme.strip()
    liste = ", ".join(f"{c}/{m}" for c, m in frei) if frei else "keine"
    meldung = (f"Rolle {lauf_rolle}: {cli}/{model} "
               f"{'erlaubt' if erlaubt else 'abgelehnt'} ({grund}); "
               f"freigegebene Modelle: {liste}")
    return StartFreigabe(erlaubt, meldung, model, frei)


# Aufgabenarten in Worten fuer den Grund-Satz, unabhaengig vom Sortierglied.
LAUF_ROLLEN_AUFGABEN = {
    "bauer": "Bauen",
    "planer": "Planung",
    "test-schreiber": "Tests schreiben",
    **dict.fromkeys(("pruefer", "pruefer-audit", "pruefer-plan", "pruefer-beispiel"),
                    "Prüfung"),
    "kontra": "Gegenprüfung",
    "treue": "Treueprüfung",
    "go_nachpruefung": "Nachprüfung",
    "go_sichtung": "Sichtung",
    "spaeher": "Recherche",
    "klassifikator": "Einordnung",
    "worker": "Aufgabenbearbeitung",
    "abnahme": "Abnahme",
    "hauptsitzung": "Hauptsitzung",
    "helfer": "Mithilfe",
    "messung": "Messung",
    "smoke": "Kurzprüfung",
}


def ausnahme_argumente(lauf_rolle, cli, model, grund):
    """Fester Zweck eines Mess-/Sonder-Aufrufers, nur bei fehlender Freigabe.

    Keine zweite Erlaubnis-Regel: das Urteil bleibt allein bei darf_starten().
    Auch die Ausnahme wird dort erst am Adapter-Eingang geprueft.
    """
    urteil = darf_starten(lauf_rolle, cli, model)
    return [] if urteil.erlaubt else ["--freigabe-ausnahme", grund]


def wahl_grund(lauf_rolle, cli, model, konto, denkstufe, *, freigabe,
               platz, gesamt, ausgeschlossen, rest=None, zweiter=None, unterschied=None):
    """Ein Textvertrag auch fuer feste Wahlen ohne eigene Auswahl (4e)."""
    from collections import Counter
    # Nur feste Kategorien gelangen in die Spur. Diagnose-Texte bleiben beim
    # Melder und in Wahl.ausgeschlossen, auch unbekannte neue Fehlertexte.
    feste_gruende = {
        "Hersteller unbelegt", "Programm nicht erlaubt",
        "Hersteller unbekannt oder Familie ausgeschlossen", "Basismodell ausgeschlossen",
        "Modell ausgeschlossen", "Konto im Aufruf ausgeschlossen", "Paar bereits benutzt",
        "Bau-Basismodell prueft nicht mit", "Basismodell schon vertreten",
        "Kontingent-Sperr-Merker", "nur opencode/pi fuer Nachpruefung gemessen",
        "nicht das Wunschmodell", "smoke-Wahl verlangt Freigabe pruefung",
    }
    def kurzgrund(grund):
        if grund in feste_gruende:
            return grund
        for prefix, kurz in (
                ("Familie ausgeschlossen:", "Familie ausgeschlossen"),
                ("keine Freigabe ", "Freigabe fehlt"),
                ("zusaetzliche Freigabe fehlt:", "Zusaetzliche Freigabe fehlt"),
                ("Kontingent bis ", "Kontingent leer"),
                ("Modellkarte unlesbar:", "Modellkarte unlesbar")):
            if grund.startswith(prefix):
                return kurz
        return "Pruefung oder Zugang nicht verfuegbar"
    anzahl = Counter(kurzgrund(g) for _c, _m, g in ausgeschlossen)
    gruende = "; ".join(f"{g}: {n}" for g, n in sorted(anzahl.items()))
    if not gruende:
        gruende = "keine"
    zusatz = ""
    if rest is not None:
        from kontingent_stand import rest_text
        if rest.get("rest_je_stunde") is None:
            zusatz = " · Rest unbekannt"
            if rest.get("hinweis"):
                zusatz += " · " + rest["hinweis"]
        else:
            zusatz = " · " + rest_text(rest)
    if platz == 1 and zweiter is not None:
        zusatz += f'; statt {zweiter["cli"]}/{zweiter["model"]}, weil {unterschied}'
    if rest is not None and platz >= 1:
        # Vor 6c gibt es keine Eignungsnachweise. Auch Folgeplaetze und Wahlen,
        # die nicht durch die Hand-Einstufung entschieden werden, sagen das.
        zusatz += (f" · Für {LAUF_ROLLEN_AUFGABEN[lauf_rolle]} ist kein freies Modell belegt"
                   "; Einstufung von Hand ist nur ungemessener Ersatz, kein Eignungsnachweis")
    return (f"Wahl {lauf_rolle}: {cli}/{model} · Konto {konto} · "
            f"Denkstufe {denkstufe if denkstufe is not None else 'Vorgabe'} · "
            f"weil {freigabe}, Platz {platz} von {gesamt}, "
            f"{len(ausgeschlossen)} übersprungen ({gruende}){zusatz}")


if __name__ == "__main__":
    quelle = kategorie_quelle()
    print(f"{len(quelle)} Abrufnamen gelesen.")
    for (cli, model), urteil in list(quelle.items())[:5]:
        print(f"  ({cli}, {model}) -> {urteil}")
