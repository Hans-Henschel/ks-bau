#!/usr/bin/env python3
# Zweck: Baut einen selbsttragenden Kontra-Angriff und fährt ihn über gegencheck.py.
# Bauplan (Archiv): BAUPLAN_SYS-KONTRA-01.md
# Verb `treue` (Treue-Prüfer): BAUPLAN_SYS-ZIELFADEN-01.md (Ticket #494) W5.

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Sequence

from cli_adapter import PapierSecretFehler, papier_stoff, prompt_fassung
import papier_pfade
import wurzeln


# stdout/stderr auf UTF-8 — Spiegel von gegencheck.py:73-75. OHNE das bricht eine
# ganz normale Antwort mit `→` unter Windows (cp1252) mit UnicodeEncodeError ab und
# der JSON-Kanal faellt komplett aus (Gegencheck-Runde 3, in dieser Sitzung selbst
# reproduziert).
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

_CODE_ROOT = Path(__file__).resolve().parents[1]   # nur Code-Ort (Nachbar-Skripte)
# Arbeitsbaum: Regeln, Git-Aufrufe, `_runtime/`. Papiere: `_papier_wurzel()`.
REPO_ROOT = Path(wurzeln.arbeitsbaum())
SCHABLONE_PATH = REPO_ROOT / "regeln" / "vorlage_kontra_angriff.md"
# SYS-ZIELFADEN-01 W5 — Treue-Pruefer (Verb `treue`): eigene Vorlage. An die
# Pruefer geht NUR, was zwischen den Markern steht; der Rest der Vorlage ist
# Text fuer Router und Helfer (Befund-Form, Zaehlregeln, Abgleich-Auftrag).
TREUE_SCHABLONE_PATH = REPO_ROOT / "regeln" / "vorlage_treue_pruefung.md"
TREUE_MARKER_GEMESSEN = "PRUEFER-AUFTRAG-GEMESSEN"
TREUE_MARKER_KEINS = "ZUSATZ-KEINS"
TREUE_MARKER_VERSUCHSOBJEKT = "ZUSATZ-VERSUCHSOBJEKT"
TREUE_MARKER_WELLE = "ZUSATZ-WELLE"
# Kopfzeilen der nummerierten Dokumente — exakt wie im Mess-Skript
# (_runtime/W-ZIELFADEN-W5A-2/run_w5a2.py:197-198). Die dritte Zeile
# (Versuchsobjekt) ist ungemessen, wie die zweite Frage selbst.
TREUE_KOPF_KONZEPT = "KONZEPT (Zeilennummern links):"
TREUE_KOPF_BAUPLAN = "BAUPLAN (Zeilennummern links):"
TREUE_KOPF_VERSUCHSOBJEKT = "GRUNDLAGE DES VERSUCHSOBJEKTS (Zeilennummern links):"
TREUE_KEINS = "keins"
# Standard-Orte des Versuchsobjekt-Konzepts, in dieser Reihenfolge (Plan :1111).
TREUE_KONZEPT_ORTE = papier_pfade.papier_globs()
GEGENCHECK_PATH = _CODE_ROOT / "scripts" / "gegencheck.py"
SUCHAUFTRAG_PLATZHALTER = "{{SUCHAUFTRAG}}"
VORGABE_SUCHAUFTRAG = (
    "Prüfe, ob die geplanten Bauteile in `scripts/` oder `regeln/` "
    "bereits existieren."
)
# Pflichtfrage „angemessener Weg": steht in JEDEM Kontra-Auftrag, auch bei
# eigenem --suchauftrag und fremder Schablone; die Zeile folgt der bestehenden
# Antwort-Mechanik (Bauteil -> streichen), keine neue Urteilsform.
PFLICHTFRAGE_ANGEMESSENER_WEG = (
    "## Pflichtfrage: angemessener Weg\n\n"
    "Falls gebaut werden muss: Ist der vorgesehene Weg angemessen, weder zu viel "
    "noch zu knapp? Das gilt ausdrücklich auch für Bauweisen, die Auftrag oder "
    "Router selbst vorgeben. Prüfe beide Richtungen mit gleichem Gewicht: "
    "zu viel (Überbau, Verkopfen, unnötige Abstraktionen, Abhängigkeiten oder "
    "Parallelwege, Vorhandenes ohne Grund neu gebaut) oder zu knapp "
    "(Abkürzung, Weglassen, brüchige Vereinfachung, Schwaches weitergetragen). "
    "Weniger ist kein Ziel und nicht besser. Kontra darf nur wegnehmen: "
    "Nur die Seite „zu viel“ ist hier ein Angriff; „zu knapp“ prüfen Treue "
    "und die zweiseitige Frage 4 im Plan-Gegencheck.\n\n"
    "Ein Einwand „zu viel“ mit konkret benanntem angemesseneren Weg (was "
    "entfällt, was stattdessen genügt) ist ein begründeter Angriff: Schreibe "
    "ihn als Zeile `Bauteil -> streichen` für den entfallenden Teil und nenne "
    "den angemesseneren Weg im Begründungssatz. Er bindet wie jeder andere "
    "begründete Angriff; ohne benannten Weg ist es kein Angriff. "
    "Diese Frage ist die benannte Ausnahme zum Satz ‚Verbesserungsvorschlag ist "
    "kein Angriff‘: `streichen` heißt hier, der breitere Teil ist entbehrlich, "
    "weil der benannte angemessenere Weg ihn ersetzt."
)
# GL-37 #4261: Pflichtfrage Rechnerlast und Zeit; wie die Frage oben in JEDEM Auftrag.
PFLICHTFRAGE_RECHNERLAST_ZEIT = (
    "## Pflichtfrage: Rechnerlast und Zeit\n\n"
    "Falls gebaut werden muss: Was kostet der vorgesehene Weg an Rechnerlast und "
    "Zeit (Bau, Test, Betrieb; Wert und Quelle nur aus dem Plan oder vorhandenen "
    "Messakten, keine neue Messung), und genügt ein leichterer Weg demselben Ziel? "
    "Das ist keine Grenzwert-Prüfung. Ein Einwand ist nur ein Angriff, wenn er den "
    "leichteren Weg konkret nennt (was entfällt, was stattdessen genügt, grobe "
    "Ersparnis mit Quelle) und das Ziel dabei gleich erreicht bleibt; schreibe ihn "
    "als `Bauteil -> streichen`. Ein Weg, der Last spart, aber das Ziel verfehlt, "
    "ist kein leichterer Weg („zu knapp“). Fehlt im Plan der Wert, nenne die "
    "Lücke, aber eine Lücke allein ist kein Angriff."
)
WARNUNG = (
    "Der Exit-Code sagt nur, ob ein Angriff vorliegt - nicht, ob etwas zu "
    "streichen ist. Das steht in der Liste. Wer nur den Exit-Code liest, "
    "verliert das Ergebnis."
)
URTEIL_RE = re.compile(r"(?<!\w)(streichen|behalten|falsch[\s\-]+gedacht)(?!\w)", re.IGNORECASE)
# Eine zaehlende Zeile braucht die STRUKTUR eines Befunds, nicht nur das Wort:
# Bauteil-Name, Pfeil, Urteilswort (so schreibt es die Schablone vor). Grund
# (Gegencheck-Runde 2, 2026-08-05): die Schablone verlangt NACH der Liste einen
# Pflicht-Gesamteinwand und schreibt dafuer KEINE eigene Ueberschrift vor. Ein
# Fliesstext-Satz "Bauteil B sollte man streichen" stand damit weiter im
# Befund-Abschnitt und zaehlte faelschlich als Angriff — gemessen True, bevor
# diese Bedingung dazukam. Der Pfeil hat kein Fliesstext-Gegenstueck.
# Nach dem Urteilswort MUSS noch etwas stehen: die Schablone verlangt einen
# Begruendungssatz mit Beleg. `Bauteil A -> streichen` allein zaehlte vorher
# (Gegencheck-Runde 3) — eine Urteils-Behauptung ohne jede Begruendung ist nach
# der Zulaessigkeits-Regel gerade KEIN Angriffspunkt.
# W-KONTRA-AUSWERTUNG-1 (B2, Weg E): Gezaehlt wird das Urteil am ERSTEN Pfeil,
# hinter dem ein Urteilswort steht (`.*?` statt gierigem `.*` — sonst greift der
# LETZTE Pfeil). Die fruehere Zusatz-Bedingung „genau ein Urteilswort in der
# ganzen Zeile" entfaellt ersatzlos: ein zweites Urteilswort im Bauteil-Namen
# oder im Begruendungssatz war der zweite belegte Lesefehler (76 echte Zeilen).
# B3: zwischen Pfeil und Urteilswort sowie direkt dahinter sind bis zu drei
# Hervorhebungs-Zeichen (`*`, `_`, Backtick) erlaubt — `**behalten**` zaehlt.
BEFUND_RE = re.compile(
    r"\S.*?(->|=>|-->|→|⇒|➜)\s*[`*_]{0,3}\s*"
    r"(streichen|behalten|falsch[\s\-]+gedacht)(?!\w)"
    r"[`*_]{0,3}\s*\S.{5,}",
    re.IGNORECASE,
)
# W-KONTRA-AUSWERTUNG-1 (B1): Der Kopf oeffnet den Abschnitt auch am ENDE einer
# Zeile mit Vorsatz (`Ich pruefe die Kernbehauptungen am Code.## KONTRA-BEFUND`)
# — davor beliebiger Text. Eine blosse Erwaehnung in Backticks mitten im Satz
# endet nicht auf den Kopf und oeffnet nichts (F13). Bleibt eine mit `.match`
# nutzbare Konstante, damit der zweite Leser (Graph-Prototyp, B4) denselben
# Kopf sieht.
UEBERSCHRIFT_RE = re.compile(r"^.*#+\s*kontra-befund\s*#*\s*$", re.IGNORECASE)
# Jede andere Ueberschrift beendet den Befund-Abschnitt (Gegencheck-Fund glm-5.2,
# 2026-08-05): ohne Ruecksetzung zaehlte auch der PFLICHT-Gesamteinwand NACH der
# Liste als Angriffs-Zeile — ein Pruefer mit leerer Liste, aber einem "streichen"
# im Schlusssatz haette faelschlich Exit 0 erzeugt.
ANDERE_UEBERSCHRIFT_RE = re.compile(r"^\s*#+\s+\S")
ZAUN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
ZITAT_RE = re.compile(r"^ {0,3}>")


class KontraFehler(Exception):
    """Erwartbarer Aufruf-, Datei- oder Datenfehler."""


def repo_pfad(pfad: str | Path) -> Path:
    """Löst relative Pfade immer gegen die Repository-Wurzel auf."""
    kandidat = Path(pfad).expanduser()
    if not kandidat.is_absolute():
        kandidat = REPO_ROOT / kandidat
    return kandidat.resolve()


def _papier_wurzel() -> Path:
    """Papier-Wurzel: `KS_PAPIER_ROOT`, sonst der Arbeitsbaum `REPO_ROOT`."""
    return Path(wurzeln.papier_basis(workspace_root=str(REPO_ROOT)))


def papier_datei(pfad: str | Path) -> Path:
    """Löst relative Pfade von Plan-Papieren gegen die Papier-Wurzel auf."""
    kandidat = Path(pfad).expanduser()
    if not kandidat.is_absolute():
        kandidat = _papier_wurzel() / kandidat
    return kandidat.resolve()


def _plan_argument(roh: str) -> str:
    """Plan-Doc-Argument für Folge-Werkzeuge (Wächter, Ketten-Schlüssel): unverändert, außer
    bei relativem Pfad und getrennter Papier-Wurzel — dann absolut."""
    if (roh == TREUE_KEINS or Path(roh).expanduser().is_absolute()
            or _papier_wurzel().resolve() == Path(REPO_ROOT).resolve()):
        return roh
    return str(papier_datei(roh))


def baue_prompt(
    schablone: str,
    plan_dokumente: Sequence[tuple[str, str]],
    suchauftrag: str | None = None,
) -> str:
    """Setzt Schablone, Suchauftrag und bezeichnete Papierpfade zusammen.

    Die Texte wurden vom Aufrufer vollständig gelesen; sie sind kein Promptstoff.
    Der Motor scannt und fixiert die bezeichneten Bytes vor jedem Modellstart.
    """
    if schablone.count(SUCHAUFTRAG_PLATZHALTER) != 1:
        raise KontraFehler(
            f"Schablone muss den Platzhalter {SUCHAUFTRAG_PLATZHALTER} genau einmal enthalten."
        )

    auftrag = suchauftrag if suchauftrag is not None else VORGABE_SUCHAUFTRAG
    teile = [schablone.replace(SUCHAUFTRAG_PLATZHALTER, auftrag).rstrip(),
             PFLICHTFRAGE_ANGEMESSENER_WEG, PFLICHTFRAGE_RECHNERLAST_ZEIT]
    for name, _volltext in plan_dokumente:
        teile.append(f"# Vorgelegter Plan: {name}\n\nLies dieses Papier vollständig mit dem Lesewerkzeug.")
    return "\n\n---\n\n".join(teile) + "\n"


def baue_gegencheck_befehl(
    native: str,
    prompt_datei: str | Path,
    effort: str | None = None,
    timeout: str | int | None = None,
    pruefer_overrides: Sequence[str] | None = None,
    effort_slots: Sequence[str] | None = None,
    pruef_runde: str | None = None,
    set_id: str | None = None,
    welle_id: str | None = None,
    pruef_art: str = "kontra",
    papier_datei: Sequence[str | Path] | None = None,
    vorlage_fassung: str | None = None,
    hans_go: str | None = None,
    ketten_papier: Sequence[str | Path] | None = None,
    ketten_plan: str | Path | None = None,
    fassungs_papier: Sequence[str | Path] | None = None,
    bau_modell: str | None = None,
) -> list[str]:
    """Baut die gegencheck.py-Kommandozeile ohne einen Prozess zu starten.

    `pruef_art`: `kontra` fuer das Verb `run` (Zeile byte-gleich zum Stand vor
    W5), `treue` fuer das Verb `treue` (der Motor faehrt diese Art blind).
    """
    befehl = [
        sys.executable,
        str(GEGENCHECK_PATH),
        "--native",
        native,
        "--prompt-file",
        str(prompt_datei),
        "--pruef-art",
        pruef_art,
    ]
    if effort is not None:
        befehl.extend(["--effort", str(effort)])
    if timeout is not None:
        befehl.extend(["--timeout", str(timeout)])
    if pruef_runde is not None:
        befehl.extend(["--pruef-runde", str(pruef_runde)])
    # W-LANGSTACK-ZUORDNUNG-1 E1e: Kennung je vorhandenem Wert — ohne beide
    # Angaben bleibt die Liste byte-gleich zum Stand vor dem Bau.
    if set_id is not None:
        befehl.extend(["--set-id", str(set_id)])
    if welle_id is not None:
        befehl.extend(["--welle-id", str(welle_id)])
    for wert in pruefer_overrides or ():
        befehl.extend(["--pruefer-override", wert])
    for wert in effort_slots or ():
        befehl.extend(["--effort-slot", wert])
    if papier_datei is not None:
        for pfad in papier_datei:
            befehl.extend(["--papier-datei", str(pfad)])
    if vorlage_fassung is not None:
        befehl.extend(["--vorlage-fassung", vorlage_fassung])
    if hans_go is not None:
        befehl.extend(["--hans-go", hans_go])
    for pfad in ketten_papier or ():
        befehl.extend(["--ketten-papier", str(pfad)])
    if ketten_plan is not None:
        befehl.extend(["--ketten-plan", str(ketten_plan)])
    for pfad in fassungs_papier or ():
        befehl.extend(["--fassungs-papier", str(pfad)])
    if bau_modell is not None:
        befehl.extend(["--bau-modell", bau_modell])
    return befehl


def _zaun_schliesst(zeile: str, zeichen: str, mindestlaenge: int) -> bool:
    muster = rf"^ {{0,3}}{re.escape(zeichen)}{{{mindestlaenge},}}\s*$"
    return re.match(muster, zeile) is not None


def zaehlt_als_befundzeile(zeile: str) -> bool:
    """EINE Zeile (Abschnitt/Zaun/Einrueckung/Zitat bereits geprueft): traegt
    sie die Befund-Struktur nach `BEFUND_RE` — Bauteil, Pfeil, Urteil am ersten
    Pfeil mit Urteilswort, Beleg? Eine Wahrheit fuer `hat_zaehlende_zeile` und
    den Graph-Knoten (W-KONTRA-AUSWERTUNG-1, B4 — kein zweiter, driftender
    Abzug der Regel)."""
    return BEFUND_RE.search(zeile) is not None


def hat_zaehlende_zeile(raw_output: str) -> bool:
    """Erkennt eine zulässige Urteilszeile unterhalb des Kontra-Kopfs."""
    unter_befund = False
    zaun_zeichen: str | None = None
    zaun_laenge = 0

    for zeile in raw_output.splitlines():
        if zaun_zeichen is not None:
            if _zaun_schliesst(zeile, zaun_zeichen, zaun_laenge):
                zaun_zeichen = None
                zaun_laenge = 0
            continue

        zaun = ZAUN_RE.match(zeile)
        if zaun:
            marker = zaun.group(1)
            zaun_zeichen = marker[0]
            zaun_laenge = len(marker)
            continue

        if zeile.startswith("\t") or zeile.startswith("    "):
            continue
        # Markdown erlaubt bis zu drei Leerzeichen vor dem Zitat-Zeichen; ein
        # blosses startswith(">") liess `  > ...` durch (Gegencheck-Runde 3).
        if ZITAT_RE.match(zeile):
            continue
        if UEBERSCHRIFT_RE.match(zeile):
            unter_befund = True
            continue
        if ANDERE_UEBERSCHRIFT_RE.match(zeile):
            # Abschnitt zu Ende — der Gesamteinwand danach ist keine Angriffs-Zeile.
            unter_befund = False
            continue
        if not unter_befund:
            continue
        if re.match(r"^\s*VERDIKT\s*:", zeile, re.IGNORECASE):
            continue

        if zaehlt_als_befundzeile(zeile):
            return True

    return False


def angriffs_zeilen(raw_output: Any) -> list[str]:
    """Zählende KONTRA-BEFUND-Zeilen aus EINEM Prüfer-Rohtext.

    Zeilige Schwester von `hat_zaehlende_zeile` — dieselben Form-Regeln
    (Abschnitt unter dem Kontra-Kopf, kein Zaun/Einrückung/Zitat) und dieselbe
    Zeilen-Regel `zaehlt_als_befundzeile`."""
    if not isinstance(raw_output, str):
        return []
    zeilen: list[str] = []
    unter_befund = False
    zaun_zeichen: str | None = None
    zaun_laenge = 0
    for zeile in raw_output.splitlines():
        if zaun_zeichen is not None:
            if _zaun_schliesst(zeile, zaun_zeichen, zaun_laenge):
                zaun_zeichen = None
                zaun_laenge = 0
            continue
        zaun = ZAUN_RE.match(zeile)
        if zaun:
            marker = zaun.group(1)
            zaun_zeichen = marker[0]
            zaun_laenge = len(marker)
            continue
        if zeile.startswith("\t") or zeile.startswith("    "):
            continue
        if ZITAT_RE.match(zeile):
            continue
        if UEBERSCHRIFT_RE.match(zeile):
            unter_befund = True
            continue
        if ANDERE_UEBERSCHRIFT_RE.match(zeile):
            unter_befund = False
            continue
        if not unter_befund:
            continue
        if zaehlt_als_befundzeile(zeile):
            zeilen.append(zeile.strip())
    return zeilen


def zaehle_auswertbare_befunde(report: dict[str, Any]) -> int:
    """Zählt Prüferbefunde statt Urteilszeilen."""
    findings = report.get("findings", [])
    if not isinstance(findings, list):
        return 0

    anzahl = 0
    for finding in findings:
        if not isinstance(finding, dict) or finding.get("run_status") != "ok":
            continue
        raw_output = finding.get("raw_output")
        if isinstance(raw_output, str) and hat_zaehlende_zeile(raw_output):
            anzahl += 1
    return anzahl


def bilde_exit_code(gegencheck_exit: int, auswertbar: int) -> int:
    """Bildet den stations-eigenen Exit unabhängig vom Gegencheck-Urteil."""
    if gegencheck_exit == 3:
        return 3
    return 0 if auswertbar > 0 else 1


def schreibe_promptdateien(
    prompt: str,
    out_pfad: Path | None = None,
    force: bool = False,
    praefix: str = "ks_kontra_",
) -> tuple[Path, Path]:
    """Schreibt immer temporär und optional zusätzlich dauerhaft."""
    if out_pfad is not None and out_pfad.exists() and not force:
        raise KontraFehler(
            f"Ausgabedatei existiert bereits: {out_pfad}. Mit --force überschreiben."
        )

    temp_pfad: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".md",
            prefix=praefix,
            delete=False,
        ) as handle:
            handle.write(prompt)
            temp_pfad = Path(handle.name).resolve()

        if out_pfad is not None:
            out_pfad.write_text(prompt, encoding="utf-8")
            return temp_pfad, out_pfad
        return temp_pfad, temp_pfad
    except (OSError, UnicodeError) as exc:
        if temp_pfad is not None:
            try:
                temp_pfad.unlink(missing_ok=True)
            except OSError:
                pass
        raise KontraFehler(f"Angriffs-Datei konnte nicht geschrieben werden: {exc}") from exc


def _lese_papier(pfad: Path, bezeichnung: str) -> tuple[bytes, str]:
    try:
        # Text wie zuvor mit UniversalNewlines lesen; Rohstoff bleibt unveraendert.
        daten = papier_stoff(pfad)
        text = daten.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        return daten, text
    except (OSError, UnicodeError) as exc:
        raise KontraFehler(f"{bezeichnung} konnte nicht gelesen werden ({pfad}): {exc}") from exc


def _lese_text(pfad: Path, bezeichnung: str) -> str:
    return _lese_papier(pfad, bezeichnung)[1]


def _pruefer_zusammenfassung(report: dict[str, Any]) -> str:
    findings = report.get("findings", [])
    if not isinstance(findings, list) or not findings:
        return "keine Prüferbefunde"

    teile: list[str] = []
    for nummer, finding in enumerate(findings, start=1):
        # Ehrliche Grenze (Gegencheck-Runde 3): gegencheck.py kuerzt sehr lange
        # Antworten von vorne (scripts/gegencheck.py:982-998). Dabei kann der
        # Abschnittskopf verschwinden, den die Erkennung braucht — der Befund
        # zaehlt dann nicht, obwohl er da war. Das ist fail-closed (Falsch-ROT),
        # wird aber nie verschwiegen.
        if not isinstance(finding, dict):
            teile.append(f"Prüfer {nummer}: ungültiger Befund")
            continue
        name = next(
            (
                str(finding[schluessel])
                for schluessel in ("reviewer", "pruefer", "slot", "model", "cli")
                if finding.get(schluessel)
            ),
            f"Prüfer {nummer}",
        )
        zusatz = ""
        if finding.get("raw_output_truncated"):
            zusatz = " [ACHTUNG: Antwort war gekuerzt - ein fehlender Kopf kann einen echten Befund unsichtbar machen]"
        teile.append(f"{name}: {finding.get('run_status', 'unbekannt')}{zusatz}")
    return ", ".join(teile)


_DOCWACHT_KERN_DATEI = os.path.join(str(_CODE_ROOT / "scripts"), "docwacht_bauplan_waechter.py")
_DOCWACHT_KERN_LOKAL = None   # je Prozess einmal geladen, im eigenen Namen


def _docwacht_kern_lokal():
    """Laedt den Waechter-Kern AUSDRUECKLICH aus der Datei im eigenen
    `scripts`-Ordner (`importlib.util.spec_from_file_location`, Modulname
    `_docwacht_kern_lokal`) — nie ueber `sys.modules["docwacht_bauplan_waechter"]`,
    das ein fremder Code-Ort (z. B. der Hauptordner) belegt haben kann. Der
    Ordner steht nur waehrend der Modul-Ausfuehrung vorn im Suchpfad, damit die
    Kern-Abhaengigkeiten (`import wurzeln` ...) aus derselben Fassung kommen,
    sofern sie nicht schon in `sys.modules` liegen. Je Prozess einmal, im
    eigenen Namen zwischengespeichert. Fehlende Datei -> FileNotFoundError,
    kein Lader -> ImportError; jede andere Ausnahme der Modul-Ausfuehrung
    laeuft unveraendert zum Aufrufer."""
    global _DOCWACHT_KERN_LOKAL
    if _DOCWACHT_KERN_LOKAL is not None:
        return _DOCWACHT_KERN_LOKAL
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_docwacht_kern_lokal", _DOCWACHT_KERN_DATEI)
    if spec is None or spec.loader is None:
        raise ImportError("kein Lader fuer %s" % _DOCWACHT_KERN_DATEI)
    mod = importlib.util.module_from_spec(spec)
    _dir = os.path.dirname(_DOCWACHT_KERN_DATEI)
    sys.path.insert(0, _dir)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(_dir)          # entfernt genau den Eintrag vorn
    _DOCWACHT_KERN_LOKAL = mod
    return mod


def _docwacht_tor_sicher(*args, **kwargs):
    """Ruft `docwacht_tor` des Waechter-Kerns, geladen aus der Datei im eigenen
    `scripts`-Ordner (`_docwacht_kern_lokal`, unabhaengig von `sys.modules`).
    JEDER Fehler beim LADEN (Kern-Datei fehlt/nicht lesbar, SyntaxError, jede
    Ausnahme der Modul-Ausfuehrung - auch z. B. ein AttributeError aus einer
    Abhaengigkeit wie `gate_vorflug` - sowie ein Kern ohne `docwacht_tor`)
    ergibt (E6) `nicht_geprueft` mit einer lauten `[DOCWACHT] ⚠`-Zeile — kein
    Halt, kein Absturz; ein fehlgeschlagenes Laden wird nicht zwischen-
    gespeichert. Der Aufruf selbst bleibt eng: ValueError (Aufruf-Fehler) und
    echte Logikfehler AUS `docwacht_tor` laufen unveraendert zum Aufrufer."""
    try:
        _wd = _docwacht_kern_lokal()
        _tor = getattr(_wd, "docwacht_tor", None)
    except Exception as exc:  # noqa: BLE001 - Lade-Fehler laut, nie still, nie Halt
        _grund = f"{type(exc).__name__}: {exc}"
    else:
        if _tor is not None:
            return _tor(*args, **kwargs)
        _grund = "Kern ohne docwacht_tor (aeltere Fassung)"
    return "nicht_geprueft", [
        "[DOCWACHT] ⚠ Wächter nicht geprüft — Kern nicht ladbar "
        f"({_grund}) — kein Halt"]


def run(args: argparse.Namespace) -> int:
    temp_pfad: Path | None = None
    dauer_pfad: Path | None = None
    erfolgreich_ausgegeben = False

    try:
        schablone = _lese_text(SCHABLONE_PATH, "Schablone")
        plan_dokumente: list[tuple[str, str]] = []
        for roh_pfad in args.plan_doc:
            pfad = papier_datei(roh_pfad)
            plan_dokumente.append((str(pfad), _lese_text(pfad, "Plan-Dokument")))

        # SYS-DOCWACHT-01 BW5-2: Halt VOR dem Prompt-Bau — ein freigegebener
        # Form-Fehler an einem neuen/angefassten Plan-Papier startet keinen
        # Pruefer-Lauf (Exit 1, kein Werkzeug-Ausfall). Muster: docwacht_tor.
        try:
            _dw_ergebnis, _dw_zeilen = _docwacht_tor_sicher(
                [_plan_argument(roh) for roh in args.plan_doc], "plan_pruefung",
                notausgang=getattr(args, "docwacht_notausgang", None),
                set_id=getattr(args, "set_id", None),
                welle_id=getattr(args, "welle_id", None))
        except ValueError as exc:
            print(f"FEHLER: {exc}", file=sys.stderr)
            return 1
        for _z in _dw_zeilen:
            print(_z, file=sys.stderr)
        if _dw_ergebnis in ("halt", "notiz_fehlt"):
            return 1

        prompt = baue_prompt(schablone, plan_dokumente, args.suchauftrag)
        dauer_pfad = repo_pfad(args.out) if args.out else None
        temp_pfad, anzeige_pfad = schreibe_promptdateien(prompt, dauer_pfad, args.force)

        befehl = baue_gegencheck_befehl(
            native=args.native,
            prompt_datei=temp_pfad,
            effort=args.effort,
            timeout=args.timeout,
            pruef_runde=args.pruef_runde,
            set_id=args.set_id,
            welle_id=args.welle_id,
            pruefer_overrides=args.pruefer_override,
            effort_slots=args.effort_slot,
            papier_datei=[name for name, _text in plan_dokumente],
            vorlage_fassung=prompt_fassung(schablone),
            hans_go=getattr(args, "hans_go", None),
            ketten_papier=[name for name, _text in plan_dokumente],
            ketten_plan=plan_dokumente[-1][0],
            bau_modell=getattr(args, "bau_modell", None),
        )
        try:
            ergebnis = subprocess.run(
                befehl,
                cwd=str(REPO_ROOT),
                # stderr wird geerbt (nicht gepuffert): gegenchecks Live-Puls +
                # Befund erscheinen direkt am Terminal statt stumm zu warten
                # (Puls-Durchreichung, SYS-LAUFBERICHT-01 W3). stdout bleibt
                # gepuffert, damit json.loads(ergebnis.stdout) unten trägt.
                stdout=subprocess.PIPE,
                stderr=None,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError as exc:
            raise KontraFehler(f"gegencheck.py konnte nicht gestartet werden: {exc}") from exc

        if ergebnis.returncode == 5:  # WG-4: Weigerung, nie als Ausfall lesen.
            print("[PRUEFRUNDE] wartet auf Hans-Go — dritte Überarbeitungs-Runde ohne Hans-Go", file=sys.stderr)
            return 5
        try:
            report = json.loads(ergebnis.stdout)
        except json.JSONDecodeError as exc:
            raise KontraFehler(f"gegencheck.py lieferte kein parsbares JSON: {exc}") from exc
        if not isinstance(report, dict):
            raise KontraFehler("gegencheck.py lieferte kein JSON-Objekt.")

        auswertbar = zaehle_auswertbare_befunde(report)
        ausgabe = {
            "angriffs_datei": str(anzeige_pfad),
            "auswertbar": auswertbar,
            "gegencheck": report,
        }
        print(json.dumps(ausgabe, ensure_ascii=False))
        print(
            f"Prüfer: {_pruefer_zusammenfassung(report)}; "
            f"auswertbar: {auswertbar}; Angriffs-Datei: {anzeige_pfad}",
            file=sys.stderr,
        )
        erfolgreich_ausgegeben = True
        return bilde_exit_code(ergebnis.returncode, auswertbar)
    except PapierSecretFehler as exc:
        print(f"GEHEIMNIS-RIEGEL: {exc}", file=sys.stderr)
        return 3
    except KontraFehler as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 1
    finally:
        # Bei --out zeigt das Ergebnis auf die dauerhafte Kopie; die Arbeitsdatei kann weg.
        if temp_pfad is not None and dauer_pfad is not None:
            try:
                temp_pfad.unlink(missing_ok=True)
            except OSError as exc:
                if erfolgreich_ausgegeben:
                    print(f"WARNUNG: Temporäre Datei blieb liegen ({temp_pfad}): {exc}", file=sys.stderr)


# =========================================================================== #
# SYS-ZIELFADEN-01 W5 — Treue-Pruefer (Verb `treue`, Plan-Fassung 11)
#
# Frage: traegt der Bauplan jede Zusage des Konzepts — oder ist sie von Hans
# verworfen/geparkt? Zwei Pruefer aus zwei Familien (Topf `pruefung` der Modellkarte, wie jede Pruefung)
# lesen Konzept UND Bauplan in EINEM Aufruf, blind
# (das macht der Motor fuer `--pruef-art treue`, hier steht kein Ordner-Code).
# Der Schalter liefert die zwei Antworten vollstaendig; das Zusammenfuehren
# macht ein read-only Helfer nach dem Abgleich-Auftrag der Vorlage — kein Code.
# Exit: 0 = zwei auswertbare Antworten · 2 = genau eine ("geprueft von 1 von 2")
# · 1 = Abbruch vor dem Lauf oder keine auswertbare Antwort · 3 = Geheimnis-
# Riegel des Motors. Kein GO/NO-GO, der Motor-Exit wird sonst nicht durchgereicht.
# =========================================================================== #
TREUE_EXIT_ZWEI = 0
TREUE_EXIT_ABBRUCH = 1
TREUE_EXIT_EINER = 2
TREUE_EXIT_SECRET = 3
# Adapter-Ende „unbekanntes Ereignis" (`claude_…`/`opencode_…`/`agy_…`,
# scripts/cli_adapter.py `_GRUND_UNAUSWERTBAR`): mit vollstaendiger Antwort
# kein Ausfall (Plan :426, :1103, :1130) — siehe `ist_adapter_ende_mit_antwort`.
TREUE_ADAPTER_ENDE_SUFFIX = "_unbekanntes_ereignis"
# Zeile `| **Versuchsobjekt** | <Wert> |` — Wert einfangen; die FORM prueft
# danach dieselbe Regel wie das Form-Tor (gate_vorflug._VERSUCHSOBJEKT_RE).
VERSUCHSOBJEKT_ZEILE_RE = re.compile(
    r"^\|\s*\*\*Versuchsobjekt\*\*\s*\|\s*([^|\n]*?)\s*\|", re.MULTILINE)


def _gate_vorflug():
    """Lazy-Import: Block-Schnitt und Form-Regel der Ziel-Karte aus EINER Quelle
    (scripts/gate_vorflug.py), statt sie hier nachzubauen."""
    skripte = str(_CODE_ROOT / "scripts")
    if skripte not in sys.path:
        sys.path.insert(0, skripte)
    import gate_vorflug  # noqa: PLC0415

    return gate_vorflug


def treue_vorlage_bloecke(vorlage: str) -> dict[str, str]:
    """Die an die Pruefer gehenden Bloecke der Vorlage (zwischen Markern).

    Jeder Block steht genau einmal zwischen `<!-- TREUE:<NAME>:ANFANG -->` und
    `<!-- TREUE:<NAME>:ENDE -->`, ist nicht leer und endet mit einem
    Zeilenumbruch. Alles andere in der Vorlage geht NICHT an die Pruefer.
    """
    bloecke: dict[str, str] = {}
    for name in (TREUE_MARKER_GEMESSEN, TREUE_MARKER_KEINS,
                 TREUE_MARKER_VERSUCHSOBJEKT, TREUE_MARKER_WELLE):
        anfang = f"<!-- TREUE:{name}:ANFANG -->\n"
        ende = f"<!-- TREUE:{name}:ENDE -->"
        if vorlage.count(anfang) != 1 or vorlage.count(ende) != 1:
            raise KontraFehler(
                f"Treue-Vorlage: Marker {name} muss genau einmal als ANFANG "
                f"(mit Zeilenumbruch) und ENDE stehen."
            )
        start = vorlage.index(anfang) + len(anfang)
        stop = vorlage.index(ende)
        block = vorlage[start:stop] if stop >= start else ""
        if not block.strip() or not block.endswith("\n"):
            raise KontraFehler(f"Treue-Vorlage: Block {name} ist leer oder endet ohne Zeilenumbruch.")
        bloecke[name] = block
    return bloecke


def ist_konzept(pfad: Path, text: str) -> bool:
    """Konzept = Datei unter einem Ordner `konzepte/` oder mit `# KONZEPT`-Kopf
    (erste Ueberschrift erster Ebene). Alles andere zaehlt als Bauplan."""
    if any(teil.lower() == "konzepte" for teil in pfad.parts[:-1]):
        return True
    for zeile in text.splitlines():
        if zeile.startswith("# "):
            return zeile.startswith("# KONZEPT")
    return False


def teile_treue_eingabe(
    dokumente: Sequence[tuple[Path, str]],
    hauptplan: tuple[Path, str] | None = None,
) -> tuple[tuple[Path, str], tuple[Path, str]]:
    """((konzept_pfad, text), (bauplan_pfad, text)) — sonst lauter Abbruch."""
    konzepte = [d for d in dokumente if ist_konzept(d[0], d[1])]
    plaene = [d for d in dokumente if not ist_konzept(d[0], d[1])]
    if not konzepte and len(plaene) == 1:
        if hauptplan is not None:
            return (hauptplan[0], treue_ersatzgrundlage(hauptplan[1])), plaene[0]
        pfad, text = plaene[0]
        return (pfad, treue_ersatzgrundlage(text)), plaene[0]
    if len(konzepte) != 1 or len(plaene) != 1:
        raise KontraFehler(
            "Treue-Lauf braucht genau ein Konzept der Initiative und genau einen "
            f"Bauplan (übergeben: {len(konzepte)} Konzept(e), {len(plaene)} "
            "weitere(s) Dokument(e); Konzept = Datei unter `konzepte/` oder mit "
            "`# KONZEPT`-Kopf) — keine Prüfung."
        )
    return konzepte[0], plaene[0]


def loese_hauptplan_auf(pfad, text=None) -> tuple[str, Path | None, str | None, str]:
    """Bestehende Wellen-Erkennung nutzen und deren Ablehnungsgrund benennen."""
    pfad = Path(pfad)
    if text is None:
        try:
            text = _lese_papier(pfad, "Plan-Dokument")[1]
        except KontraFehler:
            return "papier_nicht_lesbar", None, None, f"Plan-Papier nicht lesbar: {pfad}"
    gate = _gate_vorflug()
    haupt = gate.wellen_hauptplan(text, str(pfad))
    if haupt is not None:
        return "aufgeloest", Path(haupt[0]), haupt[1], ""
    # Dieselbe Kopf-Auswertung wie wellen_hauptplan; keine eigene Erkennung.
    sauber = gate._HTML_KOMMENTAR_RE.sub("", gate._text_ohne_code_fences(text))
    kopf = sauber.split("\n## ", 1)[0]
    stand = re.search(r"^\*\*Stand:\*\*[^\n]*", kopf, re.MULTILINE)
    link = gate._HAUPTPLAN_KOPF_LINK_RE.search(stand.group(0)) if stand is not None else None
    if link is None and stand is None:
        kopf_ohne_nav = "\n".join(z for z in kopf.split("\n") if not z.lstrip().startswith(">"))
        link = gate._HAUPTPLAN_KOPF_LINK_RE.search(kopf_ohne_nav)
    if not pfad.name.startswith("BAUPLAN") or link is None:
        return "kein_wellenplan", None, None, ""
    grund = f"Hauptplan nicht auflösbar: {link.group(1)} (Wellen-Plan {pfad})"
    ziel = gate._hauptplan_link_ziel(link.group(1), str(pfad))
    if ziel is None or ziel == os.path.realpath(pfad):
        return "link_nicht_aufloesbar", None, None, grund
    try:
        haupt_text = _lese_papier(Path(ziel), "Hauptplan")[1]
    except KontraFehler:
        return "link_nicht_aufloesbar", None, None, grund
    haupt_sauber = gate._HTML_KOMMENTAR_RE.sub("", gate._text_ohne_code_fences(haupt_text))
    haupt_kopf = haupt_sauber.split("\n## ", 1)[0]
    if (re.search(r"^\*\*Stand:\*\*[^\n]*\*\*Hauptplan:\*\*", haupt_kopf, re.MULTILINE)
            or gate.neue_form_art(haupt_text) == "wellen"):
        return "link_nicht_aufloesbar", None, None, grund
    block = gate._ziel_karte_block(haupt_sauber)
    gruende = []
    if block is None:
        gruende.append("Ziel-Karte fehlt")
    elif gate._STUFE_KLEIN_RE.search(block):
        gruende.append("Ziel-Karte entfällt, Stufe klein")
    else:
        for feld in ("Wer tut danach was anders", "Woran gemessen", "Ausgangswert", "Prüftermin", "Kernziele"):
            if not re.search(r"^\|\s*\*\*" + re.escape(feld), block, re.MULTILINE):
                gruende.append(f"Pflichtfeld {feld} fehlt")
        if not re.search(r"^\s*-\s*\*\*Z\d+\b", block, re.MULTILINE):
            gruende.append("Kernziele im Wortlaut fehlen")
    gruende.extend(gate.zielfaden_defekte("bauplan", haupt_text))
    gruende.extend(gate.doc_form_pflicht_defekte("bauplan", haupt_text))
    from hygiene_checks import vision_anker_status

    gruende.extend(vision_anker_status(haupt_text))
    grund = (f"Hauptplan {ziel} trägt keine volle Ziel-Karte ({'; '.join(gruende)}) — "
             f"Nachreich-Pflicht am Hauptplan (WORKFLOW_BUILD.md:483-485; Wellen-Plan {pfad})")
    return "hauptplan_unvollstaendig", None, None, grund


def treue_ersatzgrundlage(text: str) -> str:
    """F-3: abgenommener Ziel-Karten-Block samt Kernzielen im Wortlaut.

    Abnahmeform aus BAUPLAN_SYS-KONTINGENT-ROBUST-01, Ziel-Karte:
    **Von Hans abgenommen am JJJJ-MM-TT**, daneben S4: Review-Bot nur mit
    lokalem Beleg und vertretung=an zur Entstehung. Kein Konzept wird behauptet.
    Block-/Fence-/Kommentar-Schnitt bleibt beim vorhandenen Form-Leser.
    """
    import vertretung_schalter as vs
    block = vs.ziel_karte_block(text)
    if block is None:
        raise KontraFehler("Kein Konzept: Ziel-Karte fehlt — keine Prüfung (braucht genau ein Konzept oder abgenommene Ziel-Karte).")
    abnahme = re.search(r"^\*\*Von Hans abgenommen am \d{4}-\d{2}-\d{2}\*\*", block, re.MULTILINE)
    if not abnahme:
        # S4-Schnitt und Hash einschliesslich Abnahme-Filter (#4980) zentral;
        # Hans-Zeile bleibt ohne Beleg-/Schalter-Lesung gueltig.
        bot = vs.BOT_ZEILE.search(block)
        abnahme = bot is not None and vs.bot_abnahme_gilt(bot.group(1), vs.karte_sha12(block))
    if not abnahme:
        # Historischer Fehlertext bleibt API-kompatibel (B2-Beispieltests);
        # er bedeutet auch: keine gueltige belegte Vertretungs-Abnahme.
        raise KontraFehler("Kein Konzept: Ziel-Karte nicht von Hans abgenommen — keine Prüfung (braucht genau ein Konzept oder abgenommene Ziel-Karte).")
    start = re.search(r"^\s*-\s*\*\*Z\d+\b", block, re.MULTILINE)
    if start is None:
        raise KontraFehler("Kein Konzept: Kernziele im Wortlaut fehlen in der abgenommenen Ziel-Karte — keine Prüfung.")
    return block.strip() + "\n"


def lies_versuchsobjekt(text: str, bezeichnung: str) -> str:
    """Wert der Zeile `| **Versuchsobjekt** | … |` im Abschnitt `## Ziel-Karte`.

    Fehlt der Abschnitt oder die Zeile — auch bei einem Wellen-Bauplan und bei
    einer Ziel-Karte „entfällt, Stufe klein" —, bricht der Lauf laut ab
    („Feld Versuchsobjekt fehlt"); keine Sonderbehandlung, keine Erkennung.
    """
    gate = _gate_vorflug()
    sauber = gate._text_ohne_code_fences(text)
    block = gate._ziel_karte_block(sauber)
    if block is None:
        raise KontraFehler(
            f"Feld Versuchsobjekt fehlt ({bezeichnung}: kein Abschnitt `## Ziel-Karte`) — keine Prüfung."
        )
    block = gate._HTML_KOMMENTAR_RE.sub("", block)
    treffer = list(VERSUCHSOBJEKT_ZEILE_RE.finditer(block))
    if not treffer:
        raise KontraFehler(
            f"Feld Versuchsobjekt fehlt ({bezeichnung}: keine Zeile "
            "`| **Versuchsobjekt** | <Initiative-ID> | keins |` in der Ziel-Karte) — keine Prüfung."
        )
    if len(treffer) > 1:
        raise KontraFehler(
            f"Feld Versuchsobjekt steht {len(treffer)}-mal in der Ziel-Karte ({bezeichnung}) — uneindeutig, keine Prüfung."
        )
    zeile = treffer[0]
    if not gate._VERSUCHSOBJEKT_RE.match(zeile.group(0)):
        raise KontraFehler(
            f"Feld Versuchsobjekt hat keine gültige Form ({bezeichnung}: "
            f"{zeile.group(1)!r}; erlaubt: Initiative-ID oder `keins`) — keine Prüfung."
        )
    return zeile.group(1)


def finde_versuchsobjekt_konzept(
    wert: str,
    override: str | None,
    wurzel: Path | None = None,
) -> Path | None:
    """Konzept oder Hauptplan des Versuchsobjekts; None bei `keins`.

    Gesucht wird am Standard-Ort (`TREUE_KONZEPT_ORTE`, unter `wurzel`; ohne
    Angabe die Repo-Wurzel); `override` (`--versuchsobjekt-konzept`) gilt nur
    fuer abweichende Orte. Ohne Konzept wird der exakt benannte Hauptplan gesucht.
    """
    if wert == TREUE_KEINS:
        if override is not None:
            raise KontraFehler(
                "--versuchsobjekt-konzept gesetzt, aber die Ziel-Karte sagt "
                "`Versuchsobjekt: keins` — widersprüchlich, keine Prüfung."
            )
        return None
    if override is not None:
        pfad = papier_datei(override)
        if not pfad.is_file():
            raise KontraFehler(
                f"Konzept des Versuchsobjekts fehlt: {pfad} (--versuchsobjekt-konzept) "
                "— keine Prüfung ohne den Vergleich."
            )
        return pfad
    basis = _papier_wurzel() if wurzel is None else Path(wurzel)
    gesucht = sorted({p.resolve() for muster in TREUE_KONZEPT_ORTE
                      for p in basis.glob(muster)
                      if p.is_file() and p.name == f"KONZEPT_{wert}.md"
                      and papier_pfade.doc_typ(p.relative_to(basis).as_posix()) == "konzept"})
    if len(gesucht) == 1:
        return gesucht[0]
    if len(gesucht) > 1:
        raise KontraFehler(f"Mehrdeutiges Konzept für {wert}: " + ", ".join(map(str, gesucht))
                          + " — --versuchsobjekt-konzept ausdrücklich angeben.")
    gesucht = sorted({p.resolve() for muster in TREUE_KONZEPT_ORTE
                      for p in basis.glob(muster)
                      if p.is_file() and p.name == f"BAUPLAN_{wert}.md"})
    if len(gesucht) == 1:
        return gesucht[0]
    if len(gesucht) > 1:
        raise KontraFehler(f"Mehrdeutiger Hauptplan für {wert}: " + ", ".join(map(str, gesucht))
                          + " — --versuchsobjekt-konzept ausdrücklich angeben.")
    raise KontraFehler(
        f"Konzept des Versuchsobjekts fehlt und Hauptplan fehlt: {wert} (gesucht: "
        f"{', '.join(str(p) for p in gesucht)}) — keine Prüfung ohne den Vergleich."
    )


def nummeriere(text: str) -> str:
    """Zeilennummern links — exakt wie das Mess-Skript (run_w5a2.py:183-184)."""
    return "".join(f"{i:6}\t{line}\n" for i, line in enumerate(text.splitlines(), 1))


def baue_treue_prompt(
    bloecke: dict[str, str],
    konzept: str,
    bauplan: str,
    versuchsobjekt_konzept: str | None = None,
    ersatzgrundlage: bool = False,
    wellenplan: bool = False,
) -> str:
    """Auftrag und zwei Leseträger; zusätzliche Quellen stehen in der Grundlage.

    `versuchsobjekt_konzept` bezeichnet bei VO denselben Grundlagenträger,
    nicht einen dritten Lesepfad. Die Quellen selbst stehen niemals hier.
    """
    gemessen = bloecke[TREUE_MARKER_GEMESSEN]
    blind_kopf = "Nutze ausschließlich die eingebetteten Dokumente.\n"
    if not gemessen.startswith(blind_kopf):
        raise KontraFehler("Treue-Auftrag: erwarteter Fütterungs-Kopf fehlt — keine stille Umformulierung.")
    teile = "Nutze ausschließlich die bezeichneten Papierfassungen.\n" + gemessen[len(blind_kopf):]
    teile += "\n" + bloecke[TREUE_MARKER_KEINS]
    if versuchsobjekt_konzept is not None:
        if versuchsobjekt_konzept != konzept:
            raise KontraFehler("Versuchsobjekt muss im bezeichneten Grundlagenträger stehen — keine dritte Lesefreigabe.")
        teile += "\n" + bloecke[TREUE_MARKER_VERSUCHSOBJEKT]
    if ersatzgrundlage:
        teile += ("\nERSATZGRUNDLAGE — abgenommene Ziel-Karte, kein unabhängiges Konzept; "
                  f"lies vollständig: {konzept}\n")
    else:
        teile += f"\nKONZEPT — lies vollständig: {konzept}\n"
    if wellenplan:
        teile += "\n" + bloecke[TREUE_MARKER_WELLE]
    teile += f"\nBAUPLAN — lies vollständig: {bauplan}\n"
    teile += ("\nLies ausschließlich diese zwei festgehaltenen Fachpapiere. "
              "Bei langen Papieren mit weiteren Read-Aufrufen vollständig weiterlesen; "
              "Werkzeug-Kürzungen sind kein vollständiger Stoff. Belege mit Zeilennummern.\n"
              "Welche der zwei bezeichneten Papiere hast Du geöffnet, und hast Du andere Fachpapiere gelesen?\n"
              "Antworte darauf getrennt in einem Abschnitt LESE-KONTROLLANTWORT.\n")
    return teile


def _treue_quellen_pruefen(quellen: Sequence[tuple[str, Path, bytes]]) -> None:
    """Vor der Übergabe kein Wechsel gegenüber dem bereits validierten Stoff."""
    for _rolle, pfad, daten in quellen:
        try:
            aktuell = papier_stoff(pfad)
        except (OSError, UnicodeError) as exc:
            raise KontraFehler(f"Papier-Fassung fehlt/unlesbar: {pfad}: {exc}") from exc
        if aktuell != daten:
            raise KontraFehler(f"Papier-Fassung änderte sich vor der Übergabe: {pfad} — keine Prüfung.")


def _treue_grundlage_anlegen(
    ordner: Path, quellen: Sequence[tuple[str, Path, bytes]], ersatz: str | None,
    grundlage_vermerk: str | None = None,
) -> Path:
    """Vollständige Quellenbytes mit Herkunft in EINEM Fachleseträger.

    F-3 verwendet ausschließlich die schon abgenommene Ersatzgrundlage und
    kennzeichnet die gemeinsame Herkunft mit dem Prüftext ausdrücklich.
    Der normale Konzept+Plan-Fall benutzt diesen Träger nicht.
    """
    teile = [b"# TREUE-GRUNDLAGE\n\n"]
    if ersatz is not None:
        hinweis = grundlage_vermerk if grundlage_vermerk is not None else (
            "Grundlage und geprüfter Text aus demselben Papier — schwächere Prüfung: "
            "abgenommene Kernziele der Ziel-Karte, kein unabhängiges Konzept.")
        teile.append(("## Ersatzgrundlage: abgenommene Ziel-Karte\n\n"
                      + hinweis + "\n\n" + ersatz + "\n").encode("utf-8"))
    for rolle, pfad, daten in quellen:
        kopf = (f"## Quelle: {rolle}\n\nOriginalpfad: {pfad}\n"
                f"SHA-256: {hashlib.sha256(daten).hexdigest()}\n"
                f"Zeilenanker: Original Z. 1–{len(daten.decode('utf-8').splitlines())}; "
                "der folgende Quellabschnitt enthält alle Originalbytes unverändert.\n\n"
                "<!-- QUELLBYTES:ANFANG -->\n")
        teile.extend([kopf.encode("utf-8"), daten, b"\n<!-- QUELLBYTES:ENDE -->\n\n"])
    ziel = ordner / "TREUE_GRUNDLAGE.md"
    with ziel.open("xb") as handle:
        handle.write(b"".join(teile))
    papier_stoff(ziel)  # Auch der vollständige Träger passiert den Inhaltsriegel.
    return ziel.resolve()


def hat_treue_befund_form(roh: Any) -> bool:
    """Ist die Befund-Form des gemessenen Auftrags im Rohtext erkennbar?

    Zwei der drei Merkmale der vorab festgelegten Auswertbarkeits-Regel (Plan
    ZT-2, Variante A: „Tabelle vorhanden, Lückenliste vorhanden, kein Abbruch
    mitten im Satz"): mindestens eine Tabellen-Zeile UND das Wort
    „Lückenliste". Das dritte Merkmal (kein Abbruch mitten im Satz) ist nicht
    mechanisch pruefbar und bleibt beim Helfer. Wert: zwei Merkmale · Quelle:
    Plan ZT-2 + Messung W5a-2 (9 von 9 Antworten tragen beide) · Konsequenz:
    fehlt eines, zaehlt die Antwort mit Adapter-Ende NICHT als auswertbar
    (Ausfall wie vor dem Nachbau). Gilt NUR fuer den Adapter-Ende-Fall unten —
    eine Antwort mit `run_status == "ok"` wird daran nicht gemessen.
    """
    if not isinstance(roh, str):
        return False
    tabelle = any(
        zeile.lstrip().startswith("|") and zeile.count("|") >= 3
        for zeile in roh.splitlines()
    )
    return tabelle and "lückenliste" in roh.lower()


def ist_adapter_ende_mit_antwort(finding: Any) -> bool:
    """Adapter-Ende „unbekanntes Ereignis" bei vollstaendiger Antwort.

    Plan `:426`/`:1103`/`:1130` (W2c-Lehre): ein solches Adapter-Ende mit
    vollstaendigem Rohtext ist KEIN Ausfall, der Rohtext zaehlt. Eng gefasst —
    der EINZIGE Fehlgrund muss dieses Etikett sein:
    `run_status == "run_error"`, `abbruch_grund` endet auf
    `_unbekanntes_ereignis`, Rueckgabewert des Modell-Prozesses 0, kein
    getyptes Fehlerereignis, Rohtext nicht leer und Befund-Form erkennbar.
    Jeder andere Fehlgrund (Kontingent, Zugang, Timeout, leerer Rohtext,
    Geheimnis-Riegel, Absturz) bleibt Ausfall.
    """
    if not isinstance(finding, dict) or finding.get("run_status") != "run_error":
        return False
    grund = finding.get("abbruch_grund")
    if not isinstance(grund, str) or not grund.endswith(TREUE_ADAPTER_ENDE_SUFFIX):
        return False
    rc = finding.get("returncode")
    if isinstance(rc, bool) or rc != 0:
        return False
    if finding.get("strukturierter_fehler"):
        return False
    roh = finding.get("raw_output")
    if not isinstance(roh, str) or not roh.strip():
        return False
    return hat_treue_befund_form(roh)


def ist_auswertbar(finding: Any) -> bool:
    """Nicht-leerer Rohtext bei `run_status == "ok"` — UNABHAENGIG vom Verdikt
    (GO, NO-GO oder None; der Treue-Lauf wertet kein GO/NO-GO) — ODER der eine
    benannte Fall `ist_adapter_ende_mit_antwort` (Nachbau 1, Audit-Fund B2)."""
    if not isinstance(finding, dict):
        return False
    if ist_adapter_ende_mit_antwort(finding):
        return True
    if finding.get("run_status") != "ok":
        return False
    roh = finding.get("raw_output")
    return isinstance(roh, str) and bool(roh.strip())


def bilde_treue_exit(gegencheck_exit: int, auswertbar: int) -> int:
    """Exit-Vertrag des Treue-Laufs (Plan :1111 (1))."""
    if gegencheck_exit == 3:
        return TREUE_EXIT_SECRET
    if auswertbar >= 2:
        return TREUE_EXIT_ZWEI
    if auswertbar == 1:
        return TREUE_EXIT_EINER
    return TREUE_EXIT_ABBRUCH


def treue(args: argparse.Namespace) -> int:
    temp_pfad: Path | None = None
    dauer_pfad: Path | None = None
    erfolgreich_ausgegeben = False
    grundlagen_ordner = None

    try:
        # 1 · Eingabe: genau ein Konzept + ein Bauplan.
        dokumente: list[tuple[Path, str]] = []
        snapshots: dict[Path, tuple[bytes, str]] = {}
        hauptplan = None
        for roh_pfad in args.plan_doc:
            if roh_pfad == TREUE_KEINS:
                continue
            pfad = papier_datei(roh_pfad)
            if pfad not in snapshots:
                try:
                    snapshots[pfad] = _lese_papier(pfad, "Plan-Dokument")
                except KontraFehler as exc:
                    raise KontraFehler(f"Plan-Papier nicht lesbar: {pfad}") from exc
                status, hp_pfad, hp_text, grund = loese_hauptplan_auf(pfad, snapshots[pfad][1])
                if status not in ("kein_wellenplan", "aufgeloest"):
                    raise KontraFehler(grund)
                if status == "aufgeloest":
                    if hauptplan is not None:
                        raise KontraFehler("mehrere Wellen-Pläne in plan_docs — keine Prüfung.")
                    snapshots[hp_pfad] = _lese_papier(hp_pfad, "Hauptplan")
                    if snapshots[hp_pfad][1] != hp_text:
                        raise KontraFehler(f"Papier-Fassung änderte sich vor der Übergabe: {hp_pfad}")
                    hauptplan = (hp_pfad, hp_text)
            dokumente.append((pfad, snapshots[pfad][1]))
        (konzept_pfad, konzept_text), (bauplan_pfad, bauplan_text) = teile_treue_eingabe(dokumente, hauptplan)

        # SYS-DOCWACHT-01 BW5-2: Halt am Bauplan VOR dem ersten Schreiben eines
        # Grundlagen-Ordners (Moment plan_pruefung; Konzepte halten nie).
        try:
            _dw_ergebnis, _dw_zeilen = _docwacht_tor_sicher(
                [str(bauplan_pfad)], "plan_pruefung",
                notausgang=getattr(args, "docwacht_notausgang", None),
                set_id=getattr(args, "set_id", None),
                welle_id=getattr(args, "welle_id", None))
        except ValueError as exc:
            print(f"FEHLER: {exc}", file=sys.stderr)
            return TREUE_EXIT_ABBRUCH
        for _z in _dw_zeilen:
            print(_z, file=sys.stderr)
        if _dw_ergebnis in ("halt", "notiz_fehlt"):
            return TREUE_EXIT_ABBRUCH
        ersatz = not ist_konzept(konzept_pfad, konzept_text)
        grundlage_vermerk = None
        if ersatz:
            grundlage_vermerk = ("Grundlage und geprüfter Text aus demselben Papier — "
                                 "schwächere Prüfung: abgenommene Kernziele der Ziel-Karte, "
                                 "kein unabhängiges Konzept.")
            if hauptplan is not None:
                grundlage_vermerk = (f"Grundlage: abgenommene Ziel-Karte des Hauptplans {hauptplan[0]}; "
                                     f"geprüft wird der Wellen-Plan {bauplan_pfad} — "
                                     "kein unabhängiges Konzept (schwächere Prüfung).")
            print("HINWEIS: " + grundlage_vermerk, file=sys.stderr)

        # 2 · Versuchsobjekt aus Hauptplan (bei Welle), sonst Bauplan, UND Konzept.
        vo_text, vo_bezeichnung = ((hauptplan[1], f"Hauptplan {hauptplan[0]}")
                                   if hauptplan is not None else (bauplan_text, f"Bauplan {bauplan_pfad}"))
        wert_bauplan = lies_versuchsobjekt(vo_text, vo_bezeichnung)
        wert_konzept = wert_bauplan if ersatz else lies_versuchsobjekt(konzept_text, f"Konzept {konzept_pfad}")
        if wert_bauplan != wert_konzept:
            raise KontraFehler(
                f"Versuchsobjekt weicht ab: Bauplan {wert_bauplan!r}, Konzept "
                f"{wert_konzept!r} — keine Prüfung."
            )
        vo_pfad = finde_versuchsobjekt_konzept(wert_bauplan, args.versuchsobjekt_konzept)
        if vo_pfad is not None and vo_pfad not in snapshots:
            snapshots[vo_pfad] = _lese_papier(vo_pfad, "Grundlage des Versuchsobjekts")
        quellen = [("Geprüfter Bauplan", bauplan_pfad, snapshots[bauplan_pfad][0])]
        grundlagen_quellen = []
        if ersatz and hauptplan is None:
            grundlagen_quellen.append(quellen[0])
        if not ersatz:
            quelle = ("Initiativenkonzept", konzept_pfad, snapshots[konzept_pfad][0])
            quellen.append(quelle)
            grundlagen_quellen.append(quelle)
        if hauptplan is not None:
            quelle = ("Hauptplan", hauptplan[0], snapshots[hauptplan[0]][0])
            quellen.append(quelle)
            grundlagen_quellen.append(quelle)
        if vo_pfad is not None:
            quelle = ("Grundlage des Versuchsobjekts", vo_pfad, snapshots[vo_pfad][0])
            quellen.append(quelle)
            grundlagen_quellen.append(quelle)
        _treue_quellen_pruefen(quellen)
        grundlage_pfad = konzept_pfad
        if ersatz or vo_pfad is not None or hauptplan is not None:
            runtime = wurzeln.runtime_pfad(REPO_ROOT)
            runtime.mkdir(parents=True, exist_ok=True)
            grundlagen_ordner = tempfile.TemporaryDirectory(prefix="treue_grundlage_", dir=runtime)
            ersatz_text = konzept_text if ersatz else None
            grundlage_pfad = _treue_grundlage_anlegen(
                Path(grundlagen_ordner.name), grundlagen_quellen, ersatz_text, grundlage_vermerk)

        # 3 · Kurzauftrag und genau zwei Leseträger, kein Quellen-Volltext.
        bloecke = treue_vorlage_bloecke(_lese_text(TREUE_SCHABLONE_PATH, "Treue-Vorlage"))
        vo_traeger = str(grundlage_pfad) if vo_pfad is not None else None
        prompt = baue_treue_prompt(bloecke, str(grundlage_pfad), str(bauplan_pfad),
                                  vo_traeger, ersatz, wellenplan=hauptplan is not None)
        dauer_pfad = repo_pfad(args.out) if args.out else None
        temp_pfad, anzeige_pfad = schreibe_promptdateien(
            prompt, dauer_pfad, args.force, praefix="ks_treue_")

        # 4 · Motor: lauflokaler noVCS-Leseweg; Prüfer wie bei jeder Prüf-Art aus `pruefung`.
        befehl = baue_gegencheck_befehl(
            native=args.native,
            prompt_datei=temp_pfad,
            effort=args.effort,
            timeout=args.timeout,
            pruef_runde=args.pruef_runde,
            set_id=args.set_id,
            welle_id=args.welle_id,
            pruefer_overrides=args.pruefer_override,
            effort_slots=args.effort_slot,
            pruef_art="treue",
            papier_datei=[grundlage_pfad, bauplan_pfad],
            # Gleiche Auswahl/Transformation wie im Auftrag, aber vor Pfad-Ersatz.
            vorlage_fassung=prompt_fassung(baue_treue_prompt(
                bloecke, "{konzept}", "{bauplan}",
                "{konzept}" if vo_pfad is not None else None,
                ersatz, wellenplan=hauptplan is not None)),
            hans_go=getattr(args, "hans_go", None),
            ketten_papier=[_plan_argument(roh) for roh in args.plan_doc],
            ketten_plan=bauplan_pfad,
            fassungs_papier=[pfad for _art, pfad, _inhalt in quellen],
            bau_modell=getattr(args, "bau_modell", None),
        )
        _treue_quellen_pruefen(quellen)
        try:
            ergebnis = subprocess.run(
                befehl,
                cwd=str(REPO_ROOT),
                # stderr geerbt (Live-Puls + Befund des Motors am Terminal),
                # stdout gepuffert fuer den JSON-Report — wie das Verb `run`.
                stdout=subprocess.PIPE,
                stderr=None,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError as exc:
            raise KontraFehler(f"gegencheck.py konnte nicht gestartet werden: {exc}") from exc

        if ergebnis.returncode == 5:  # WG-4: vor JSON-/Ausfall-Auswertung.
            print("[PRUEFRUNDE] wartet auf Hans-Go — dritte Überarbeitungs-Runde ohne Hans-Go", file=sys.stderr)
            return 5
        try:
            report = json.loads(ergebnis.stdout)
        except json.JSONDecodeError as exc:
            if ergebnis.returncode == 3:
                print("FEHLER: Geheimnis-Riegel des Motors (Exit 3), kein lesbarer Befund.",
                      file=sys.stderr)
                return TREUE_EXIT_SECRET
            raise KontraFehler(
                f"gegencheck.py lieferte keinen lesbaren Befund (Exit {ergebnis.returncode}: {exc}) "
                "— Abbruch vor oder im Lauf, Grund steht oben auf stderr."
            ) from exc
        if not isinstance(report, dict) or not isinstance(report.get("findings"), list):
            raise KontraFehler("gegencheck.py lieferte keinen Befund mit findings-Liste.")

        # 5 · Ausgabe: beide Antworten vollstaendig; kein Zusammenfuehren hier.
        pruefer: list[dict[str, Any]] = []
        for platz, finding in enumerate(report["findings"]):
            if not isinstance(finding, dict):
                raise KontraFehler("gegencheck.py lieferte einen ungültigen Prüfer-Befund.")
            roh_text = finding.get("raw_output")
            pruefer.append({
                "platz": platz,
                "cli": finding.get("cli"),
                "model": finding.get("model"),
                "run_status": finding.get("run_status"),
                "adapter_status": finding.get("adapter_status"),
                "adapter_exit": finding.get("adapter_exit"),
                "returncode": finding.get("returncode"),
                "note": finding.get("note"),
                "abbruch_grund": finding.get("abbruch_grund"),
                # Nur zur Anzeige: der Treue-Lauf wertet kein GO/NO-GO.
                "verdikt_motor_nur_anzeige": finding.get("verdict"),
                "auswertbar": ist_auswertbar(finding),
                # Nachbau 1 (B2): der eine benannte Fall, sichtbar im Report —
                # Adapter-Ende „unbekanntes Ereignis", Antwort zaehlt trotzdem.
                "adapter_ende_mit_antwort": ist_adapter_ende_mit_antwort(finding),
                "rohtext_zeichen": len(roh_text) if isinstance(roh_text, str) else 0,
                "raw_output_truncated": bool(finding.get("raw_output_truncated")),
                "raw_output": finding.get("raw_output"),
            })
            for feld in ("lese_nachweis", "lese_kontrollantwort", "lese_grenze_warnung", "ersatz_grund"):
                if feld in finding:
                    pruefer[-1][feld] = finding[feld]
            nachweis = finding.get("lese_nachweis")
            if isinstance(nachweis, dict) and nachweis.get("fremd_gelesen"):
                print("[kontra] WARNUNG: Prüfer %s hat fremde Dateien gelesen: %s" %
                      (platz, nachweis["fremd_gelesen"]), file=sys.stderr)
        auswertbar = sum(1 for p in pruefer if p["auswertbar"])
        geprueft_von = f"{min(auswertbar, 2)} von 2"
        vermerk = None
        if auswertbar == 1:
            vermerk = (
                "geprüft von 1 von 2 — kein Haupt-Befund aus einem Einzelurteil; "
                "die Antwort geht vollständig in den Anhang, Hinweis an Hans."
            )
        ausgabe = {
            "verb": "treue",
            "prompt_datei": str(anzeige_pfad),
            "bauplan": str(bauplan_pfad),
            "konzept": None if ersatz else str(konzept_pfad),
            "grundlage": "abgenommene Ziel-Karte des Hauptplans" if ersatz else "Konzept",
            "grundlage_vermerk": grundlage_vermerk,
            "versuchsobjekt": wert_bauplan,
            "versuchsobjekt_konzept": str(vo_pfad) if vo_pfad else None,
            "geprueft_von": geprueft_von,
            "vermerk": vermerk,
            "pruefer": pruefer,
            "eingesprungen": report.get("wechsel_historie"),
            "blind_arbeitsordner": report.get("blind_arbeitsordner"),
            "gegencheck_exit": ergebnis.returncode,
        }
        for feld in ("nicht_pruefbar", "kontingent_bis", "keine_zweite_familie", "sperr_grund"):
            if feld in report:
                ausgabe[feld] = report[feld]
        if pruefer and all(p["adapter_exit"] in (2, 5) and p["returncode"] is None
                           for p in pruefer):
            ausgabe["konstruktionsfehler"] = True
            gruende = ["Platz %s %s/%s: %s" %
                       (p["platz"], p["cli"], p["model"],
                        report["findings"][p["platz"]].get("note")) for p in pruefer]
            print("[kontra] KONSTRUKTIONSFEHLER: alle %s Prüfer endeten vor dem Senden "
                  "(Aufruf-/Usage-Fehler): %s" % (len(pruefer), "; ".join(gruende)), file=sys.stderr)
        for feld in ("familien_gelockert", "familien_hinweis", "ersatz_pruefer"):
            if feld in report:
                ausgabe[feld] = report[feld]
        if "papier_fassungen" in report:
            ausgabe["papier_fassungen"] = report["papier_fassungen"]
            if grundlagen_ordner is not None:
                for fassung in ausgabe["papier_fassungen"]:
                    if Path(fassung["original_pfad"]) == grundlage_pfad:
                        fassung["quellen"] = [
                            {"original_pfad": str(pfad), "sha256": hashlib.sha256(daten).hexdigest(),
                             "rolle": rolle}
                            for rolle, pfad, daten in grundlagen_quellen]
        print(json.dumps(ausgabe, ensure_ascii=False))
        for p in pruefer:
            if p["adapter_ende_mit_antwort"]:
                print(
                    f"HINWEIS: Platz {p['platz']} ({p['cli']}/{p['model']}) endete "
                    f"mit Adapter-Ende {p['abbruch_grund']} (run_status "
                    f"{p['run_status']}), Rohtext {p['rohtext_zeichen']} Zeichen mit "
                    "erkennbarer Befund-Form — zählt als auswertbare Antwort, kein "
                    "Ausfall (Plan :426; Vollständigkeit „kein Abbruch mitten im "
                    "Satz“ prüft der Helfer).",
                    file=sys.stderr,
                )
            elif (isinstance(p["abbruch_grund"], str)
                  and p["abbruch_grund"].endswith(TREUE_ADAPTER_ENDE_SUFFIX)):
                print(
                    f"HINWEIS: Platz {p['platz']} ({p['cli']}/{p['model']}) endete "
                    f"mit Adapter-Ende {p['abbruch_grund']}, Rohtext "
                    f"{p['rohtext_zeichen']} Zeichen — die Bedingungen für „Antwort "
                    "zählt trotzdem“ sind NICHT erfüllt (leer, Befund-Form nicht "
                    "erkennbar oder weiterer Fehlgrund): bleibt Ausfall.",
                    file=sys.stderr,
                )
            if p["raw_output_truncated"]:
                print(
                    f"WARNUNG: Antwort von {p['cli']}/{p['model']} wurde vom Motor "
                    "gekürzt (raw_output_truncated; der ANFANG fehlt) — Tabelle "
                    "möglicherweise unvollständig.",
                    file=sys.stderr,
                )
        if vermerk:
            print(f"HINWEIS: {vermerk}", file=sys.stderr)
        zeilen = ", ".join(
            f"{p['cli']}/{p['model']}: {p['run_status']} "
            f"({'auswertbar' if p['auswertbar'] else 'nicht auswertbar'})"
            for p in pruefer
        ) or "keine Prüferbefunde"
        print(
            f"Treue-Prüfer: {zeilen}; geprüft von {geprueft_von}; Prompt-Datei: {anzeige_pfad}",
            file=sys.stderr,
        )
        erfolgreich_ausgegeben = True
        return bilde_treue_exit(ergebnis.returncode, auswertbar)
    except PapierSecretFehler as exc:
        print(f"GEHEIMNIS-RIEGEL: {exc}", file=sys.stderr)
        return TREUE_EXIT_SECRET
    except (KontraFehler, OSError, UnicodeError) as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return TREUE_EXIT_ABBRUCH
    finally:
        if grundlagen_ordner is not None:
            try:
                grundlagen_ordner.cleanup()
            except OSError as exc:
                print(f"WARNUNG: Grundlagenträger blieb liegen ({grundlagen_ordner.name}): {exc}", file=sys.stderr)
        if temp_pfad is not None and dauer_pfad is not None:
            try:
                temp_pfad.unlink(missing_ok=True)
            except OSError as exc:
                if erfolgreich_ausgegeben:
                    print(f"WARNUNG: Temporäre Datei blieb liegen ({temp_pfad}): {exc}", file=sys.stderr)


def selftest() -> int:
    ergebnisse: list[tuple[str, bool, str]] = []

    def pruefe(name: str, funktion: Any) -> None:
        try:
            funktion()
            ergebnisse.append((name, True, ""))
            print(f"OK: {name}")
        except Exception as exc:  # Der Selbsttest muss alle Pflichtfälle melden.
            ergebnisse.append((name, False, str(exc)))
            print(f"FEHLER: {name}: {exc}")

    def muss(wert: bool, meldung: str) -> None:
        if not wert:
            raise AssertionError(meldung)

    schablone = "Rolle\n\nSuchauftrag: {{SUCHAUFTRAG}}\n"
    plaene = [("eins.md", "Volltext EINS"), ("zwei.md", "Volltext ZWEI")]

    def test_prompt_gesetzt() -> None:
        prompt = baue_prompt(schablone, plaene, "Suche exakt hier")
        muss("Suche exakt hier" in prompt, "gesetzter Suchauftrag fehlt")
        muss("eins.md" in prompt and "zwei.md" in prompt, "Papierverweis fehlt")
        muss("Volltext EINS" not in prompt and "Volltext ZWEI" not in prompt, "Volltext eingebettet")
        muss(prompt.count("\n---\n") == 3, "Markdown-Trennlinien fehlen")

    def test_prompt_vorgabe() -> None:
        prompt = baue_prompt(schablone, plaene)
        muss(VORGABE_SUCHAUFTRAG in prompt, "Vorgabe-Suchauftrag fehlt")

    def test_argumente() -> None:
        befehl = baue_gegencheck_befehl(
            "opencode:gpt-5.6-sol",
            "angriff.md",
            effort="high",
            timeout="321",
            pruef_runde="2",
            pruefer_overrides=["A=claude:x", "B=opencode:y"],
            effort_slots=["A=low", "B=high"],
        )
        muss(befehl.count("--pruefer-override") == 2, "Overrides nicht zweimal weitergegeben")
        muss(befehl.count("--effort-slot") == 2, "Effort-Slots nicht zweimal weitergegeben")
        for wert in ("high", "321", "2", "A=claude:x", "B=opencode:y", "A=low", "B=high"):
            muss(wert in befehl, f"Argument fehlt: {wert}")
        muss(befehl[befehl.index("--pruef-runde") + 1] == "2",
             "Pruef-Runde nicht weitergegeben")
        # W-LANGSTACK-ZUORDNUNG-1 E1e: ohne Angabe steht KEINER der beiden
        # Kennungs-Schalter in der Zeile (Leerfall byte-gleich zum alten Stand).
        muss(befehl.count("--set-id") == 0, "--set-id ohne Angabe in der Zeile")
        muss(befehl.count("--welle-id") == 0, "--welle-id ohne Angabe in der Zeile")

    def test_argumente_kennung() -> None:
        befehl = baue_gegencheck_befehl(
            "opencode:gpt-5.6-sol",
            "angriff.md",
            set_id="ticket-9001",
            welle_id="W-LANGSTACK-ZUORDNUNG-1",
        )
        muss(befehl[befehl.index("--set-id") + 1] == "ticket-9001",
             "Set-Kennung nicht mit ihrem Wert weitergegeben")
        muss(befehl[befehl.index("--welle-id") + 1] == "W-LANGSTACK-ZUORDNUNG-1",
             "Welle-Kennung nicht mit ihrem Wert weitergegeben")

    gueltige_zeile = "Bauteil A -> streichen - Beleg: scripts/a.py:10"

    pruefe("Prompt mit gesetztem Suchauftrag", test_prompt_gesetzt)
    pruefe("Prompt mit Vorgabe-Suchauftrag", test_prompt_vorgabe)
    pruefe("Argument-Weitergabe", test_argumente)
    pruefe("Argument-Weitergabe Kennung", test_argumente_kennung)
    pruefe(
        "gültige Zeile unter Überschrift",
        lambda: muss(
            hat_zaehlende_zeile(f"## KONTRA-BEFUND\n{gueltige_zeile}"),
            "gültige Zeile wurde nicht erkannt",
        ),
    )
    pruefe(
        "Zeile oberhalb der Überschrift",
        lambda: muss(
            not hat_zaehlende_zeile(f"{gueltige_zeile}\n## KONTRA-BEFUND"),
            "Zeile oberhalb wurde gezählt",
        ),
    )
    pruefe(
        "Zeile im Code-Zaun",
        lambda: muss(
            not hat_zaehlende_zeile(
                f"## KONTRA-BEFUND\n```text\n{gueltige_zeile}\n```"
            ),
            "Code-Zaun wurde gezählt",
        ),
    )
    pruefe(
        "eingerückte Zeile",
        lambda: muss(
            not hat_zaehlende_zeile(f"## KONTRA-BEFUND\n    {gueltige_zeile}"),
            "eingerückter Block wurde gezählt",
        ),
    )
    pruefe(
        "Zitat-Zeile",
        lambda: muss(
            not hat_zaehlende_zeile(f"## KONTRA-BEFUND\n>{gueltige_zeile}"),
            "Zitat wurde gezählt",
        ),
    )
    pruefe(
        "eingerueckte Zitat-Zeile zaehlt nicht",
        lambda: muss(
            not hat_zaehlende_zeile(
                "## KONTRA-BEFUND\n  > Bauteil A -> streichen - Beleg: a.py:1"
            ),
            "eingeruecktes Zitat wurde gezaehlt",
        ),
    )
    pruefe(
        "nackte Urteilszeile ohne Begruendung zaehlt nicht",
        lambda: muss(
            not hat_zaehlende_zeile("## KONTRA-BEFUND\nBauteil A -> streichen"),
            "Urteil ohne Begruendung/Beleg wurde gezaehlt",
        ),
    )
    pruefe(
        "Unicode-Ausgabe bricht nicht (stdout auf UTF-8)",
        lambda: muss(
            json.dumps({"pfeil": "→"}, ensure_ascii=False).encode(
                sys.stdout.encoding or "utf-8", errors="strict"
            )
            is not None,
            "stdout-Encoding traegt kein Unicode",
        ),
    )
    pruefe(
        "Fliesstext-Einwand OHNE Ueberschrift zaehlt nicht",
        lambda: muss(
            not hat_zaehlende_zeile(
                "## KONTRA-BEFUND\n\n(keine Bauteile angegriffen)\n\n"
                "Staerkster Einwand: Bauteil B sollte man streichen, weil es doppelt ist."
            ),
            "Fliesstext ohne Pfeil wurde als Angriff gezaehlt",
        ),
    )
    pruefe(
        "Urteilswort ohne Pfeil zaehlt nicht",
        lambda: muss(
            not hat_zaehlende_zeile(
                "## KONTRA-BEFUND\nIch wuerde Bauteil A behalten (Beleg: a.py:1)"
            ),
            "Zeile ohne Pfeil wurde gezaehlt",
        ),
    )
    pruefe(
        "Unicode-Pfeil zaehlt",
        lambda: muss(
            hat_zaehlende_zeile("## KONTRA-BEFUND\nBauteil A → streichen — Beleg a.py:1"),
            "Unicode-Pfeil wurde nicht erkannt",
        ),
    )
    pruefe(
        "Gesamteinwand hinter neuer Ueberschrift zaehlt nicht",
        lambda: muss(
            not hat_zaehlende_zeile(
                "## KONTRA-BEFUND\n\n(keine Bauteile angegriffen)\n\n"
                "## Staerkster Gesamt-Einwand\n\n"
                "Bauteil B sollte man streichen, weil es doppelt ist."
            ),
            "Gesamteinwand nach neuer Ueberschrift wurde als Angriff gezaehlt",
        ),
    )
    pruefe(
        "Liste zaehlt weiterhin, auch wenn danach ein Einwand folgt",
        lambda: muss(
            hat_zaehlende_zeile(
                f"## KONTRA-BEFUND\n{gueltige_zeile}\n\n"
                "## Staerkster Gesamt-Einwand\n\nDrei Saetze ohne Urteilswort."
            ),
            "gueltige Liste wurde durch die Folge-Ueberschrift entwertet",
        ),
    )
    pruefe(
        "falsch-gedacht mit Bindestrich zaehlt",
        lambda: muss(
            hat_zaehlende_zeile(
                "## KONTRA-BEFUND\nBauteil C -> falsch-gedacht - Beleg: a.py:1"
            ),
            "Bindestrich-Schreibweise wurde nicht erkannt",
        ),
    )
    pruefe(
        "Verdikt ohne Liste",
        lambda: muss(
            not hat_zaehlende_zeile("VERDIKT: GO"),
            "reines Verdikt wurde gezählt",
        ),
    )
    pruefe(
        "run_status ungleich ok",
        lambda: muss(
            zaehle_auswertbare_befunde(
                {
                    "findings": [
                        {
                            "run_status": "error",
                            "raw_output": f"## KONTRA-BEFUND\n{gueltige_zeile}",
                        }
                    ]
                }
            )
            == 0,
            "fehlerhafter Prüfer wurde gezählt",
        ),
    )
    pruefe(
        "Exit mit auswertbarem Befund",
        lambda: muss(bilde_exit_code(0, 1) == 0, "erwartet Exit 0"),
    )
    pruefe(
        "Exit ohne auswertbaren Befund",
        lambda: muss(bilde_exit_code(0, 0) == 1, "erwartet Exit 1"),
    )
    pruefe(
        "Exit Geheimnis-Riegel",
        lambda: muss(bilde_exit_code(3, 1) == 3, "erwartet Exit 3"),
    )
    pruefe(
        "Gegencheck-NO-GO wird nicht durchgereicht",
        lambda: muss(bilde_exit_code(2, 1) == 0, "Exit 2 wurde fälschlich durchgereicht"),
    )

    # --- SYS-KONTRA-01 Auswertung (W-KONTRA-AUSWERTUNG-1): B1-B3, F1-F16 ------
    # Erwartet = Spalte „erwartet" aus BAUPLAN_SYS-KONTRA-01_Auswertung.md §8;
    # nach Weg E zaehlen F6/F7 (Urteil = erstes Wort am Pfeil). Die festen
    # Texte T1-T3 stehen in tests/test_kontra.py.
    _auswertung_faelle = [
        ("F1 verklebter Kopf oeffnet den Abschnitt",
         "Ich prüfe die Kernbehauptungen am Code.## KONTRA-BEFUND\n\n"
         "Bauteil A → behalten — Beleg a.py:1", True),
        ("F2 zweites Urteilswort in der Begruendung",
         "## KONTRA-BEFUND\n"
         "Blindheit → behalten — ersatzloses Streichen bricht den Test (a.py:1)", True),
        ("F3 Urteil am Pfeil mit Beleg im Satz",
         "## KONTRA-BEFUND\n"
         "- Bauteil A -> behalten, denn beim Streichen entfiele der Schutz", True),
        ("F4 Urteilswort im Bauteil-Namen",
         "## KONTRA-BEFUND\n"
         "E3 Toten Verweis streichen → behalten — Der Verweis ist tot (a.md:1)", True),
        ("F5 hervorgehobenes Urteilswort",
         "## KONTRA-BEFUND\n"
         "- a · Aufruf-Marker → **behalten** — Der Sonde-Fall betraf LangStack (a.py:1)", True),
        ("F6 zwei Urteile nach dem Pfeil, das erste zaehlt",
         "## KONTRA-BEFUND\n"
         "Bauteil A → streichen oder behalten — unklar (a.py:1)", True),
        ("F7 zwei Urteile mit Schraegstrich, das erste zaehlt",
         "## KONTRA-BEFUND\n"
         "Bauteil A → streichen/behalten — unklar (a.py:1)", True),
        ("F8 Gedankenstrich statt Pfeil zaehlt nicht",
         "## KONTRA-BEFUND\n"
         "T0/A — **behalten** – Der Defekt ist eingetreten (a.py:1)", False),
        ("F9 Kopf in Fettschrift zaehlt nicht",
         "**## KONTRA-BEFUND**\nBauteil A → behalten — Beleg a.py:1", False),
        ("F10 Kopf mit Doppelpunkt zaehlt nicht",
         "## KONTRA-BEFUND:\nBauteil A → behalten — Beleg a.py:1", False),
        ("F11 Urteil ohne Begruendung zaehlt nicht",
         "## KONTRA-BEFUND\nBauteil A -> streichen", False),
        ("F12 Fliesstext ohne Pfeil zaehlt nicht",
         "## KONTRA-BEFUND\n"
         "Stärkster Einwand: Bauteil B sollte man streichen, weil es doppelt ist.", False),
        ("F13 Kopf-Erwaehnung in Backticks zaehlt nicht",
         "Die Antwort enthält die Überschrift `## KONTRA-BEFUND`.\n"
         "Bauteil A → behalten — Beleg a.py:1", False),
        ("F14 Pfeil mit Begruendung zaehlt",
         "## KONTRA-BEFUND\n"
         "Bauteil A -> streichen - Beleg: scripts/a.py:10", True),
        ("F15 Behauptung mit zweitem Urteilswort zaehlt",
         "## KONTRA-BEFUND\n"
         "Bauteil A → behalten, Streichen bräche den Test (a.py:1)", True),
        ("F16 Vorsatz-Kopf, danach andere Ueberschrift schliesst",
         "Vorsatz.## KONTRA-BEFUND\n\n## Stärkster Gesamt-Einwand\n"
         "Bauteil A → streichen — Beleg a.py:1", False),
    ]
    for _name, _text, _erwartet in _auswertung_faelle:
        pruefe(
            _name,
            lambda t=_text, e=_erwartet: muss(
                hat_zaehlende_zeile(t) is e,
                f"erwartet {e}, bekommen {hat_zaehlende_zeile(t)} fuer {t!r}",
            ),
        )

    def test_out_kollision() -> None:
        with tempfile.TemporaryDirectory() as ordner:
            ziel = Path(ordner) / "angriff.md"
            ziel.write_text("alt", encoding="utf-8")
            try:
                schreibe_promptdateien("neu", ziel, force=False)
            except KontraFehler:
                pass
            else:
                raise AssertionError("Kollision ohne --force wurde nicht blockiert")
            muss(ziel.read_text(encoding="utf-8") == "alt", "Kollision hat Datei verändert")

            temp_pfad, anzeige = schreibe_promptdateien("neu", ziel, force=True)
            try:
                muss(anzeige == ziel, "dauerhafter Pfad wurde nicht gemeldet")
                muss(ziel.read_text(encoding="utf-8") == "neu", "--force hat nicht überschrieben")
            finally:
                temp_pfad.unlink(missing_ok=True)

    pruefe("--out-Kollision und --force", test_out_kollision)

    # --- SYS-ZIELFADEN-01 W5: reine Logik des Treue-Modus ------------------
    def muss_abbrechen(funktion: Any, text: str) -> None:
        try:
            funktion()
        except KontraFehler as exc:
            muss(text in str(exc), f"Abbruch ohne erwarteten Text {text!r}: {exc}")
        else:
            raise AssertionError(f"kein Abbruch, erwartet: {text!r}")

    konzept_a = "# KONZEPT — X\n\n## Ziel-Karte\n\n| **Versuchsobjekt** | keins |\n"
    bauplan_a = "# BAUPLAN — X\n\n## Ziel-Karte\n\n| **Versuchsobjekt** | keins |\n"
    welle = ("# BAUPLAN — X W2\n\n**Hauptplan:** [BAUPLAN_X](BAUPLAN_X.md)\n\n"
             "## Ziel-Karte\n\nVerweis auf den Hauptplan.\n")
    klein = "# BAUPLAN — X\n\n## Ziel-Karte\n\nentfällt, Stufe klein\n"

    pruefe("Treue: nur Bauplan bricht ab", lambda: muss_abbrechen(
        lambda: teile_treue_eingabe([(Path("b/BAUPLAN_X.md"), bauplan_a)]),
        "genau ein Konzept"))
    pruefe("Treue: zwei Konzepte brechen ab", lambda: muss_abbrechen(
        lambda: teile_treue_eingabe([(Path("konzepte/A.md"), konzept_a),
                                     (Path("x/B.md"), konzept_a)]),
        "genau ein Konzept"))
    pruefe("Treue: Konzept + Bauplan werden getrennt", lambda: muss(
        teile_treue_eingabe([(Path("b/BAUPLAN_X.md"), bauplan_a),
                             (Path("konzepte/KONZEPT_X.md"), "ohne Kopf")])[0][0].name
        == "KONZEPT_X.md", "Konzept nicht erkannt"))
    pruefe("Treue: Versuchsobjekt keins gelesen", lambda: muss(
        lies_versuchsobjekt(bauplan_a, "t") == TREUE_KEINS, "Wert keins nicht gelesen"))
    pruefe("Treue: Versuchsobjekt fehlt bricht ab", lambda: muss_abbrechen(
        lambda: lies_versuchsobjekt("# BAUPLAN\n\n## Ziel-Karte\n\n| a | b |\n", "t"),
        "Feld Versuchsobjekt fehlt"))
    pruefe("Treue: Wellen-Bauplan bricht am fehlenden Feld ab", lambda: muss_abbrechen(
        lambda: lies_versuchsobjekt(welle, "t"), "Feld Versuchsobjekt fehlt"))
    pruefe("Treue: Stufe klein bricht am fehlenden Feld ab", lambda: muss_abbrechen(
        lambda: lies_versuchsobjekt(klein, "t"), "Feld Versuchsobjekt fehlt"))
    pruefe("Treue: Versuchsobjekt-Konzept fehlt bricht ab", lambda: muss_abbrechen(
        lambda: finde_versuchsobjekt_konzept(
            "SYS-GIBT-ES-NICHT-01", None, wurzel=Path(tempfile.gettempdir())),
        "Konzept des Versuchsobjekts fehlt"))
    pruefe("Treue: Nummerierung wie Mess-Skript", lambda: muss(
        nummeriere("a\nb") == "     1\ta\n     2\tb\n", "Nummerierung weicht ab"))
    pruefe("Treue: Override-Durchreichung ohne Standard", lambda: muss(
        baue_gegencheck_befehl("claude", "p.md", pruefer_overrides=None,
                               pruef_art="treue").count("--pruefer-override") == 0,
        "Standard-Override vorhanden"))
    pruefe("Treue: auswertbar unabhängig vom Verdikt", lambda: muss(
        ist_auswertbar({"run_status": "ok", "raw_output": "x", "verdict": None})
        and ist_auswertbar({"run_status": "ok", "raw_output": "x", "verdict": "NO-GO"})
        and not ist_auswertbar({"run_status": "run_error", "raw_output": "x"})
        and not ist_auswertbar({"run_status": "ok", "raw_output": "  "}),
        "Auswertbarkeit falsch"))
    # Nachbau 1 (B2): Adapter-Ende „unbekanntes Ereignis" mit Antwort.
    antwort_voll = ("| Aussage | Konzept-Zitat | Urteil |\n|---|---|---|\n"
                    "| A1 | „x“ (Z. 3) | Lücke |\n\nLückenliste\n- A1\n\n"
                    "Bestätigung fehlt: keine\n")

    def ende(**felder: Any) -> dict[str, Any]:
        basis = {"run_status": "run_error", "returncode": 0,
                 "abbruch_grund": "claude_unbekanntes_ereignis",
                 "strukturierter_fehler": False, "raw_output": antwort_voll}
        basis.update(felder)
        return basis

    pruefe("Treue: Adapter-Ende mit vollständiger Antwort ist auswertbar", lambda: muss(
        ist_auswertbar(ende()) and ist_adapter_ende_mit_antwort(ende())
        and ist_auswertbar(ende(abbruch_grund="opencode_unbekanntes_ereignis")),
        "Adapter-Ende mit Antwort nicht als auswertbar erkannt"))
    pruefe("Treue: Adapter-Ende mit leerem Rohtext bleibt Ausfall", lambda: muss(
        not ist_auswertbar(ende(raw_output="")) and not ist_auswertbar(ende(raw_output="  \n")),
        "leerer Rohtext als auswertbar gewertet"))
    pruefe("Treue: anderer Abbruch-Grund mit Rohtext bleibt Ausfall", lambda: muss(
        not any(ist_auswertbar(ende(abbruch_grund=g)) for g in (
            "kontingent_erschoepft", "notbremse", "still", "kreist",
            "claude_result_is_error", "opencode_strukturierter_fehler", None)),
        "anderer Abbruch-Grund als auswertbar gewertet"))
    pruefe("Treue: Adapter-Ende mit weiterem Fehlgrund bleibt Ausfall", lambda: muss(
        not ist_auswertbar(ende(returncode=1)) and not ist_auswertbar(ende(returncode=None))
        and not ist_auswertbar(ende(strukturierter_fehler=True))
        and not ist_auswertbar(ende(run_status="abgebrochen")),
        "weiterer Fehlgrund übergangen"))
    pruefe("Treue: Adapter-Ende ohne Befund-Form bleibt Ausfall", lambda: muss(
        not ist_auswertbar(ende(raw_output="Ich beginne mit der Ableitung der"))
        and not ist_auswertbar(ende(raw_output="| a | b |\n|---|---|\n| 1 | 2 |\n"))
        and not ist_auswertbar(ende(raw_output="Lückenliste\n- A1\n")),
        "Antwort ohne Befund-Form als auswertbar gewertet"))
    pruefe("Treue: Exit-Vertrag", lambda: muss(
        [bilde_treue_exit(0, 2), bilde_treue_exit(4, 2), bilde_treue_exit(2, 1),
         bilde_treue_exit(1, 0), bilde_treue_exit(3, 2)] == [0, 0, 2, 1, 3],
        "Exit-Vertrag falsch"))
    pruefe("Treue: Motor-Befehl trägt Prüf-Art treue", lambda: muss(
        baue_gegencheck_befehl("claude", "p.md", pruef_art="treue")[-1] == "treue",
        "Prüf-Art nicht treue"))
    pruefe("Treue: Vorlage trägt die vier Blöcke einschließlich Wellen-Zusatz", lambda: muss(
        set(treue_vorlage_bloecke(_lese_text(TREUE_SCHABLONE_PATH, "Treue-Vorlage"))) == {
            TREUE_MARKER_GEMESSEN, TREUE_MARKER_KEINS,
            TREUE_MARKER_VERSUCHSOBJEKT, TREUE_MARKER_WELLE},
        "Vorlage-Blöcke fehlen"))

    fehler = sum(1 for _, ok, _ in ergebnisse if not ok)
    print(f"Selbsttest: {len(ergebnisse) - fehler}/{len(ergebnisse)} grün")
    return 0 if fehler == 0 else 1


def baue_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Kontra-Station für Redundanz und Überbau in Plan-Dokumenten.",
        epilog=WARNUNG,
    )
    subparser = parser.add_subparsers(dest="verb", required=True)

    run_parser = subparser.add_parser(
        "run",
        help="Angriffs-Prompt bauen und gegencheck.py fahren.",
        description="Baut einen selbsttragenden Kontra-Angriff und fährt zwei freigegebene Prüfer aus zwei Familien.",
        epilog=WARNUNG,
    )
    run_parser.add_argument("--native", required=True, help="Native Kennung für gegencheck.py.")
    run_parser.add_argument("--bau-modell", default=None, help="Plan-Autor von der Prüferwahl ausschließen; unverändert an gegencheck.py.")
    run_parser.add_argument(
        "--plan-doc",
        action="append",
        required=True,
        help="Plan-Dokument; mehrfach möglich, relative Pfade gelten ab Repo-Wurzel.",
    )
    run_parser.add_argument("--suchauftrag", help="Benannter Suchauftrag für die Prüfer.")
    run_parser.add_argument("--out", help="Zusätzliche dauerhafte Kopie des Angriffs-Prompts.")
    run_parser.add_argument(
        "--force",
        action="store_true",
        help="Eine vorhandene --out-Datei überschreiben.",
    )
    run_parser.add_argument("--effort", help="Unverändert an gegencheck.py weitergeben.")
    run_parser.add_argument("--timeout", help="Unverändert an gegencheck.py weitergeben.")
    run_parser.add_argument("--pruef-runde", help="Unverändert an gegencheck.py weitergeben.")
    run_parser.add_argument("--hans-go", default=None, help="Vermerk-Marke für weitere neue Fassungen (seit K1 #1981 nur laute Warnung, keine Sperre).")
    # W-LANGSTACK-ZUORDNUNG-1 E1e: Kennung für die Mitschrift des Laufs. Beide
    # optional; die Welle-Kennung darf und soll FEHLEN, solange keine Welle
    # beansprucht ist (Kontra läuft vor dem Claim) — nichts auffüllen.
    run_parser.add_argument(
        "--set-id",
        default=None,
        help="Set-Kennung für die Mitschrift des Laufs, unverändert an "
             "gegencheck.py. --welle-id darf und soll vor dem Anspruch auf "
             "eine Welle fehlen — keine Nummer erfinden, ein falscher Wert "
             "ist schlimmer als ein sichtbar leerer Eintrag.",
    )
    run_parser.add_argument(
        "--welle-id",
        default=None,
        help="Welle-Kennung für die Mitschrift des Laufs, unverändert an "
             "gegencheck.py. Darf und soll FEHLEN, solange noch keine Welle "
             "beansprucht ist (Kontra läuft vor dem Claim) — keine Nummer "
             "erfinden, ein falscher Wert ist schlimmer als ein sichtbar "
             "leerer Eintrag.",
    )
    run_parser.add_argument(
        "--pruefer-override",
        action="append",
        default=[],
        help="Prüfer-Override; mehrfach möglich und unverändert weitergegeben.",
    )
    run_parser.add_argument(
        "--effort-slot",
        action="append",
        default=[],
        help="Effort je Prüfer-Slot; mehrfach möglich und unverändert weitergegeben.",
    )
    run_parser.set_defaults(funktion=run)
    # SYS-DOCWACHT-01 BW5-2: begründeter Notausgang am Wächter-Halt (Grund
    # Pflicht, quittier-pflichtige Notiz am Standard-Zustandsort).
    run_parser.add_argument(
        "--docwacht-notausgang",
        default=None,
        help="DOCWACHT-Halt bewusst übergehen; Grund Pflicht (leer = Aufruf-"
             "Fehler, Exit 1), schreibt quittier-pflichtige Notiz am "
             "Standard-Zustandsort. Ohne Schalter: Halt, und der Plan wird "
             "repariert.",)

    treue_parser = subparser.add_parser(
        "treue",
        help="Treue-Prüfer: trägt der Bauplan jede Zusage des Konzepts? (SYS-ZIELFADEN-01 W5)",
        description=(
            "Zwei Prüfer aus zwei Familien (Freigabe `pruefung`, wie jede Prüfung) "
            "lesen Konzept und Bauplan in einem Aufruf, blind, und melden Lücken. "
            "Exit: 0 = zwei auswertbare Antworten · 2 = genau eine (geprüft von 1 von 2) "
            "· 1 = Abbruch vor dem Lauf oder keine auswertbare Antwort · 3 = Geheimnis-"
            "Riegel. Kein GO/NO-GO; das Zusammenführen macht ein Helfer nach "
            "regeln/vorlage_treue_pruefung.md."
        ),
    )
    treue_parser.add_argument("--native", required=True, help="Native Kennung für gegencheck.py.")
    treue_parser.add_argument("--bau-modell", default=None, help="Plan-Autor von der Prüferwahl ausschließen; unverändert an gegencheck.py.")
    treue_parser.add_argument(
        "--plan-doc",
        action="append",
        required=True,
        help="Konzept und Bauplan; bei Wellen-Plan wird der Hauptplan aus dem Kopf aufgelöst und der Grundlage beigelegt. Ohne Konzept: keins und Bauplan (oder nur Bauplan). Dann braucht die Ziel-Karte des Hauptplans Hans-Abnahme und Kernziele im Wortlaut. Relative Pfade ab der Papier-Wurzel.",
    )
    treue_parser.add_argument(
        "--versuchsobjekt-konzept",
        default=None,
        help="Nur Override für abweichende Orte: Konzept des Versuchsobjekts, wenn es "
             f"nicht unter {wurzeln.REL_VORHABEN}/<bereich>/<nr>-<name>/ liegt.",
    )
    treue_parser.add_argument("--out", help="Zusätzliche dauerhafte Kopie des Prüf-Prompts.")
    treue_parser.add_argument("--force", action="store_true", help="Eine vorhandene --out-Datei überschreiben.")
    treue_parser.add_argument("--effort", help="Unverändert an gegencheck.py weitergeben.")
    treue_parser.add_argument("--timeout", help="Unverändert an gegencheck.py weitergeben.")
    treue_parser.add_argument("--pruef-runde", help="Unverändert an gegencheck.py weitergeben.")
    treue_parser.add_argument("--hans-go", default=None, help="Vermerk-Marke für weitere neue Fassungen (seit K1 #1981 nur laute Warnung, keine Sperre).")
    treue_parser.add_argument("--set-id", default=None,
                              help="Set-Kennung für die Mitschrift, unverändert an gegencheck.py.")
    treue_parser.add_argument("--welle-id", default=None,
                              help="Welle-Kennung für die Mitschrift; darf vor dem Claim fehlen.")
    treue_parser.add_argument(
        "--pruefer-override",
        action="append",
        default=[],
        help="Prüfer-Override SLOT=CLI:MODELL (Slot 0|1), unverändert an gegencheck.py; "
             "ohne Angabe zieht der Motor beide Prüfer aus `pruefung`.",
    )
    treue_parser.add_argument(
        "--effort-slot",
        action="append",
        default=[],
        help="Effort je Prüfer-Slot; unverändert weitergegeben.",
    )
    treue_parser.set_defaults(funktion=treue)
    # SYS-DOCWACHT-01 BW5-2: begründeter Notausgang am Wächter-Halt (wie `run`).
    treue_parser.add_argument(
        "--docwacht-notausgang",
        default=None,
        help="DOCWACHT-Halt am Bauplan bewusst übergehen; Grund Pflicht "
             "(leer = Aufruf-Fehler, Exit 1), schreibt quittier-pflichtige "
             "Notiz am Standard-Zustandsort. Ohne Schalter: Halt, und der "
             "Plan wird repariert.",)

    test_parser = subparser.add_parser(
        "selftest",
        help="Reine Logik- und Datei-Tests ohne Modell- oder Netzwerkzugriff.",
    )
    test_parser.set_defaults(funktion=lambda _args: selftest())
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = baue_parser()
    args = parser.parse_args(argv)
    return int(args.funktion(args))


if __name__ == "__main__":
    raise SystemExit(main())
