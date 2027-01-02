"""Teststufe fuer den GitHub-Testlauf waehlen (Karte E3b.3a, Quelle seit W-TESTGATE-KLASSEN-1).

In einfach: Eine Repo-Einstellung `KS_TESTSTUFE` bestimmt, wie viel der
GitHub-Testlauf pruefen soll: `voll` (alle laufenden Testdateien), `leicht` (ohne
die schweren Dateien aus `testgate.LEICHT_AUSSCHLUSS`) oder `aus`.
Dieses Skript schreibt die Testliste in eine Datei im KS-Temp und gibt deren Pfad
aus; der Workflow uebergibt ihn an `pytest @<pfad>`.

Quelle der Liste ist `testgate_klassen.bau_auswahl(ROOT)`: jede Testdatei unter
`tests/` ausser Datei-Zeilen der Ausnahme-Liste und Infra. Eine neue
Testdatei laeuft damit ohne Eintrag mit. Ist eine Liste unlesbar oder waere die
Auswahl leer, endet das Skript mit Exit 1 und Klartext (nie ein stiller Lauf).

WICHTIG: `aus` heisst "ausgelassen, nicht gruen". Der Workflow ueberspringt dann
den ganzen Job (Ergebnis skipped); das Skript selbst laeuft in dem Fall nicht.
Es gibt keine zweite Filter-Liste: `leicht` nimmt dieselbe Auswahl ohne
`testgate.LEICHT_AUSSCHLUSS`. Fehlt eine Ausschluss-Datei in der Auswahl, endet
das Skript mit Exit 1 und Klartext, nie mit einem stillen Voll-Lauf.

Teile (W-TESTBAU-LAUF-1, ersetzt pytest-test-groups; SYS-PCLAST-01 W2: N Teile):
`teile_nach_dauer` teilt die Auswahl je Datei auf `KS_TEILE` Teile (Vorgabe 2,
lokaler Weg; der GitHub-Weg der Werkstatt gibt 5, `ks-bau-pruefung` 20 auf
GitHub-Rechnern und 5 auf dem Mini). Dateien nach Dauer absteigend (Gleichstand
nach Pfad), jede in den gerade leichtesten Teil (Gleichstand: Teil 1); eine
Datei ohne Dauer zaehlt mit dem Mittelwert der bekannten Dauern der Auswahl
(Muster pytest-split, `algorithms.py`). Gerechnet wird in Zehntelsekunden als
ganze Zahl, damit alle Matrix-Jobs unabhaengig exakt dieselbe Teilung rechnen.
Dauer-Quelle: `scripts/testdauer_je_datei.json` (Quellen-Vermerk im Schluessel
`quelle`); `ks-bau-pruefung` ersetzt sie vor diesem Skript durch die Werte des
letzten gruenen Laufs (`schwer_messung.py --je-datei`), falls abrufbar. Fehlt sie oder ist sie leer: Warnung,
alle Dateien gleich schwer (Teilung nach Anzahl) - kostet nur Balance, nie
Korrektheit. Kaputt (kein JSON, falsche Form): Exit 1. Ein leerer Teil ist
Exit 1 (heute waere er rot: pytest ohne Tests = Exit 5; eine leere @-Datei
liesse pytest dagegen ALLE Tests sammeln).
Ausgabe an `$GITHUB_OUTPUT`: `auswahl` (ganze Auswahl, fuer Skip-Vergleich),
`auswahl_teil_1` .. `auswahl_teil_N` (je Teil eine @-Datei fuer den Testlauf) und
bei gesetztem `KS_TEIL` (Matrix-Nummer) zusaetzlich `auswahl_mein_teil`.
Werte (Wert | Quelle | Folge): Teilezahl-Vorgabe 2 | Hans 29.10. (E3b.4c-2) |
unveraendert auf dem lokalen Weg; `KS_TEILE` ungueltig (keine ganze Zahl >= 1):
Exit 1 (fail-closed), `KS_TEIL` ausserhalb 1..N: Exit 1.
`KS_TEILE_SCHWER` (leer = 0, unveraendert) trennt bei > 0 nach Klasse:
>= 60 Worker-s (E-D) auf die letzten schweren Teile, Rest einschliesslich
unbekannter Dauern auf die ersten Teile. Weniger Dateien als Teile: Exit 1.
Uebergang #6512: Ohne Klassentrennung bekommt `tests/test_verteiler.py` ab 20
Teilen Teil 1 allein (unbekannte Dauer: 0); Rueckbau, sobald die Ursache behoben ist.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Dauer je Testdatei (Worker-Sekunden) | aus JUnit-Berichten, Quelle im Schluessel `quelle` |
# veraltet = ungleichere Teile, nie ein falsches Ergebnis (jede Datei laeuft in genau einem Teil).
DAUER_DATEI = ROOT / "scripts" / "testdauer_je_datei.json"
# Teilezahl-Vorgabe 2 | Hans 29.10. (E3b.4c-2), lokaler Weg | unveraendert; der
# GitHub-Weg gibt KS_TEILE selbst (Werkstatt 5; ks-bau-pruefung 20 bzw. 5 auf dem Mini).
TEILE_VORGABE = 2
SCHWER_DATEI_S = 60  # E-D, W3-E2: bekannte Dauer >= 60 Worker-s laeuft hosted.
# Übergang #6512 (Wert | Quelle | Folge): tests/test_verteiler.py, 20 Teile |
# Auftrag #6512, allein gruen statt Haenger in Mischung | Teil 1 allein, Rest auf N-1;
# Rückbau, sobald die Ursache behoben ist.
VERTEILER_DATEI = "tests/test_verteiler.py"
VERTEILER_ALLEIN_AB_TEILE = 20
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import testgate  # noqa: E402
import testgate_klassen  # noqa: E402


class StufenFehler(RuntimeError):
    """Auswahl nicht bildbar oder nicht schreibbar — Exit 1 mit Klartext."""


def _log(text: str) -> None:
    print(text, file=sys.stderr)


def _auswahl_datei(zeilen: list[str], art: str) -> str:
    """`zeilen` als @argfile in den KS-Temp schreiben und den Pfad zurueckgeben.

    Name `auswahl_<art>_<16 Hex>.txt` aus dem Inhalts-Hash: gleicher Inhalt
    -> gleiche Datei, parallele Laeufe schreiben denselben Inhalt. Ort
    `testgate._ks_temp_root()` (der Workflow legt `%LOCALAPPDATA%\\Temp\\opencode`
    vorher an). Pfade bleiben repo-relativ (pytest laeuft mit cwd=Repo).
    """
    inhalt = "".join(zeile + "\n" for zeile in zeilen)
    digest = hashlib.sha256(inhalt.encode("utf-8")).hexdigest()[:16]
    ziel = Path(testgate._ks_temp_root()) / f"auswahl_{art}_{digest}.txt"
    try:
        if not ziel.is_file() or ziel.read_text(encoding="utf-8") != inhalt:
            descriptor, temp_name = tempfile.mkstemp(prefix=f".auswahl-{art}-", suffix=".tmp",
                                                     dir=str(ziel.parent))
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(inhalt)
                os.replace(temp_name, ziel)
            finally:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)
    except (OSError, UnicodeError) as exc:
        raise StufenFehler(f"Auswahl-Datei {ziel} nicht schreibbar: {exc}") from exc
    return str(ziel)


def _auswahl_liste(stufe: str | None) -> tuple[list[str], str]:
    """(Testdateien der Stufe, Art `voll`|`leicht`)."""
    try:
        auswahl = testgate_klassen.bau_auswahl(ROOT)
    except testgate_klassen.ListenFehler as exc:
        raise StufenFehler(f"Auswahl nicht bildbar: {exc}") from exc
    if stufe == "leicht":
        aus = set(testgate.LEICHT_AUSSCHLUSS)
        fehlend = sorted(aus - set(auswahl))
        if fehlend:
            raise StufenFehler(
                "Ausschluss-Datei fehlt in der Auswahl: " + ", ".join(fehlend)
                + " (testgate_klassen.bau_auswahl; testgate.LEICHT_AUSSCHLUSS nachziehen)")
        _log(f"Stufe leicht: {len(aus)} Dateien ausgelassen: " + ", ".join(sorted(aus)))
        return [d for d in auswahl if d not in aus], "leicht"
    if stufe == "voll":
        _log("Stufe voll")
    elif not stufe:
        _log("Stufe voll (KS_TESTSTUFE nicht gesetzt)")
    elif stufe == "aus":
        _log("Stufe aus: Job sollte uebersprungen sein (ausgelassen, nicht gruen) - fahre voll")
    else:
        _log(f"::warning::KS_TESTSTUFE='{stufe}' unbekannt — fahre voll")
    return auswahl, "voll"


def auswahl_bestimmen(stufe: str | None) -> str:
    auswahl, art = _auswahl_liste(stufe)
    return _auswahl_datei(auswahl, art)


def lies_dauern(pfad: Path | None = None) -> dict[str, float]:
    """{Testdatei: Sekunden} aus der Dauer-Datei (Schluessel `sekunden`).

    Fehlt die Datei oder ist sie leer (auch `{}` bzw. leere `sekunden`): Warnung,
    leeres Ergebnis (Teilung nach Anzahl). Unlesbar, kein JSON oder falsche Form
    (kein Objekt, Wert keine nicht-negative Zahl): StufenFehler (Exit 1).
    """
    pfad = DAUER_DATEI if pfad is None else pfad
    if not pfad.is_file():
        _log(f"::warning::Dauer-Datei {pfad} fehlt - Teile nach Anzahl (nur Balance leidet)")
        return {}
    try:
        text = pfad.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise StufenFehler(f"Dauer-Datei {pfad} unlesbar: {exc}") from exc
    if not text.strip():
        _log(f"::warning::Dauer-Datei {pfad} leer - Teile nach Anzahl (nur Balance leidet)")
        return {}
    try:
        daten = json.loads(text)
    except ValueError as exc:
        raise StufenFehler(f"Dauer-Datei {pfad} ist kein JSON: {exc}") from exc
    if not isinstance(daten, dict):
        raise StufenFehler(f"Dauer-Datei {pfad}: Objekt erwartet")
    sekunden = daten.get("sekunden", {})
    if not isinstance(sekunden, dict):
        raise StufenFehler(f"Dauer-Datei {pfad}: Schluessel 'sekunden' ist kein Objekt")
    for datei, wert in sekunden.items():
        if isinstance(wert, bool) or not isinstance(wert, (int, float)) or wert < 0:
            raise StufenFehler(f"Dauer-Datei {pfad}: Wert fuer {datei} ist keine Zahl >= 0: {wert!r}")
    if not sekunden:
        _log(f"::warning::Dauer-Datei {pfad} ohne Eintraege - Teile nach Anzahl (nur Balance leidet)")
    return {str(k): float(v) for k, v in sekunden.items()}


def teile_nach_dauer(dateien: list[str], dauern: dict[str, float],
                     teile: int = TEILE_VORGABE) -> tuple[list[list[str]], list[int]]:
    """Dateien auf `teile` Teile verteilen; (Teile je nach Pfad sortiert, Zehntelsekunden je Teil).

    Groesste Dauer zuerst (Gleichstand nach Pfad), jeweils in den leichtesten Teil
    (Gleichstand: kleinste Nummer). Ohne Dauer: Mittelwert der bekannten Dauern der
    Auswahl (keine bekannt: alle gleich). Jede Datei genau einmal.
    """
    eindeutig = sorted(set(dateien))
    if len(eindeutig) != len(dateien):
        raise StufenFehler("Auswahl enthaelt doppelte Testdateien")
    bekannt = [round(dauern[d] * 10) for d in eindeutig if d in dauern]
    mittel = round(sum(bekannt) / len(bekannt)) if bekannt else 10
    gewicht = {d: round(dauern[d] * 10) if d in dauern else mittel for d in eindeutig}
    haelften: list[list[str]] = [[] for _ in range(teile)]
    summen = [0] * teile
    for datei in sorted(eindeutig, key=lambda d: (-gewicht[d], d)):
        ziel = min(range(teile), key=lambda i: (summen[i], i))
        haelften[ziel].append(datei)
        summen[ziel] += gewicht[datei]
    return [sorted(h) for h in haelften], summen


def haelften_schreiben(auswahl: list[str], art: str, dauern: dict[str, float],
                       teile: int = TEILE_VORGABE, teile_schwer: int = 0) -> list[str]:
    """Je Teil eine @-Datei; Pfade in Reihenfolge Teil 1..N. Leerer Teil = StufenFehler."""
    if not 0 <= teile_schwer < teile:
        raise StufenFehler("KS_TEILE_SCHWER muss >= 0 und kleiner als KS_TEILE sein")
    if teile_schwer:
        schwer = [d for d in auswahl if d in dauern and dauern[d] >= SCHWER_DATEI_S]
        leicht = [d for d in auswahl if d not in schwer]
        if len(set(auswahl)) != len(auswahl):
            raise StufenFehler("Auswahl enthaelt doppelte Testdateien")
        if len(schwer) < teile_schwer:
            raise StufenFehler(f"Nur {len(schwer)} schwere Dateien fuer {teile_schwer} schwere Teile")
        lokale, lokal_s = teile_nach_dauer(leicht, dauern, teile - teile_schwer)
        hosted, hosted_s = teile_nach_dauer(schwer, dauern, teile_schwer)
        haelften, summen = lokale + hosted, lokal_s + hosted_s
    else:
        if VERTEILER_DATEI in auswahl and teile >= VERTEILER_ALLEIN_AB_TEILE:
            if len(set(auswahl)) != len(auswahl):
                raise StufenFehler("Auswahl enthaelt doppelte Testdateien")
            rest = [d for d in auswahl if d != VERTEILER_DATEI]
            rest_teile, rest_summen = teile_nach_dauer(rest, dauern, teile - 1)
            haelften = [[VERTEILER_DATEI]] + rest_teile
            summen = [round(dauern.get(VERTEILER_DATEI, 0) * 10)] + rest_summen
        else:
            haelften, summen = teile_nach_dauer(auswahl, dauern, teile)
    ohne = sorted(d for d in set(auswahl) - set(dauern)
                  if not (d == VERTEILER_DATEI and not teile_schwer
                          and teile >= VERTEILER_ALLEIN_AB_TEILE))
    if ohne:
        _log(f"Teile: {len(ohne)} Dateien ohne Dauer (zaehlen mit dem Mittelwert): " + ", ".join(ohne))
    pfade = []
    for nummer, (haelfte, summe) in enumerate(zip(haelften, summen), start=1):
        if not haelfte:
            raise StufenFehler(
                f"Teil {nummer} waere leer ({len(auswahl)} Testdateien in der Auswahl) - "
                "pytest liefe ohne Tests bzw. saehe alle Tests; rot statt stiller Lauf")
        _log(f"Teil {nummer}: {len(haelfte)} Dateien, erwartet {summe / 10:.0f} Worker-Sekunden")
        pfade.append(_auswahl_datei(haelfte, f"{art}_teil{nummer}"))
    return pfade


def _teilezahl(roh: str | None) -> int:
    """`KS_TEILE` als ganze Zahl >= 1; leer = Vorgabe 2 (lokaler Weg); sonst Exit 1."""
    text = (roh or "").strip()
    if not text:
        _log(f"KS_TEILE nicht gesetzt - {TEILE_VORGABE} (lokaler Weg)")
        return TEILE_VORGABE
    try:
        zahl = int(text)
    except ValueError:
        raise StufenFehler(f"KS_TEILE={text!r} ist keine ganze Zahl") from None
    if zahl < 1:
        raise StufenFehler(f"KS_TEILE={text!r} ist kleiner als 1")
    return zahl


def main() -> int:
    stufe = os.environ.get("KS_TESTSTUFE", "").strip().lower() or None
    try:
        teile = _teilezahl(os.environ.get("KS_TEILE"))
        schwer_roh = os.environ.get("KS_TEILE_SCHWER", "").strip()
        try:
            teile_schwer = int(schwer_roh) if schwer_roh else 0
        except ValueError:
            raise StufenFehler(f"KS_TEILE_SCHWER={schwer_roh!r} ist keine ganze Zahl") from None
        if not 0 <= teile_schwer < teile:
            raise StufenFehler("KS_TEILE_SCHWER muss >= 0 und kleiner als KS_TEILE sein")
        auswahl, art = _auswahl_liste(stufe)
        pfad = _auswahl_datei(auswahl, art)
        teil_pfade = haelften_schreiben(auswahl, art, lies_dauern(), teile, teile_schwer)
        mein_teil = None
        teil_roh = (os.environ.get("KS_TEIL") or "").strip()
        if teil_roh:
            try:
                nummer = int(teil_roh)
            except ValueError:
                raise StufenFehler(f"KS_TEIL={teil_roh!r} ist keine ganze Zahl") from None
            if not 1 <= nummer <= teile:
                raise StufenFehler(f"KS_TEIL={teil_roh!r} liegt ausserhalb 1..{teile}")
            mein_teil = teil_pfade[nummer - 1]
    except (StufenFehler, testgate.TestgateError) as exc:
        _log(f"FEHLER Teststufe: {exc}")
        return 1
    print(pfad)
    ausgabe = os.environ.get("GITHUB_OUTPUT")
    if ausgabe:
        with open(ausgabe, "a", encoding="utf-8") as handle:
            handle.write(f"auswahl={pfad}\n")
            handle.writelines(f"auswahl_teil_{nummer}={teil_pfad}\n"
                              for nummer, teil_pfad in enumerate(teil_pfade, start=1))
            if mein_teil:
                handle.write(f"auswahl_mein_teil={mein_teil}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
