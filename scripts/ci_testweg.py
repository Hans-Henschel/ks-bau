"""Testweg, Teile und Matrix fuer den GitHub-Testlauf waehlen (SYS-PCLAST-01 W2/W3).

In einfach: Eine Repo-Variable `KS_TEST_WEG` sagt, wo die Tests laufen sollen:
`lokal` auf den eigenen Runnern (Hans' PC, 2 Teile) oder `github` auf
GitHub-hosted Windows-Runnern (5 Teile); `kombi` teilt 2 lokal/3 hosted nach
Klasse (>=60 Worker-s, E-D), nur als Handweg. `auto` nutzt die Gesamt-CPU:
unter 45 % lokal, ab 45 % alle 5 Teile github (W3-E6). Beide Lastquellen werden
immer gelesen, der hoehere Wert gilt (GL-12). Bei Doppel-Ausfall gilt hohe Last:
auto/burst ohne Kette waehlen github, ausser Sperre, unbekanntem Sperrstand oder
gesetztem unlesbarem/erreichtem Budget (dann lokal mit Warnung). Budget ist optional.
Burst-Ort (Hans 2026-12-04, #3643): `KS_BURST_ORT=github` waehlt im Burst die Testteile
immer auf GitHub (unabhaengig von Kette und Last); `auto`/leer/fehlend bleibt die Wahl
nach Kette und Last, ein unbekannter Wert wirkt wie `auto` mit Warnung. Sperre und Budget
gelten danach unveraendert (Rueckfall lokal).
GitHubs Start-Ablehnung sperrt hosted
bis zum UTC-Monatswechsel. Die Vorgabe bleibt lokal, nichts wartet. Dieser Schalter steuert nur die
Testteile; Vorlauf und Sammeln bleiben auf den eigenen Runnern.

Teilbefehle:
  last-lesen       beide Quellen (HTTP 2,0 s, psutil 0,5 s), unbekannt statt rot
  befund           Last/Wunsch/Weg und Buendel fuer Messung (Artefakt 35 Tage, BAUCH)
  waehlen          Weg, Teilezahl und Matrix bestimmen; Ausgaben fuer den Workflow
  teile-pruefen    die Einzel-Jobs eines Laufs gegen Soll-Teile und Weg pruefen
  stand-summe      Hosted-Rohminuten des Monats aus den Stand-Artefakten summieren
  stand-sammeln    Stand fortschreiben (bisherige Staende + dieser Lauf)
  stand-unbekannt  Verbrauch eines Laufs als unbekannt in die Kette schreiben
  sperre-gegenprobe Start-Ablehnung im juengsten roten Lauf ohne Stand pruefen

Werte (Wert | Quelle | Folge):
  CPU-Fenster 0,5 s | GL-12 Lastquellenvergleich A/H | +0,5 s je Lesen;
    Maximum kann Spitzen ueberbewerten und einen hosted Lauf ausloesen.
  Schwelle auto 45 % | Hans 2026-11-16 (Ziel 90 %), Zahl: Set, ⚠ BAUCH aus
    vier Lokal-Laeufen | ab 45 % alle 5 Teile hosted, darunter lokal;
    kombi bleibt Handweg. Ob die Spitze unter 90 % bleibt, zeigt W3-A6 neu.
  Teile lokal 2 | Hans 29.10. (E3b.4c-2), Bestand ks-tests-pc.yml | unveraendert.
  Teile github 5 | E-G, Messreihe M3 2026-11-05 (ab 5 kein Gewinn ueber die
    Streuung; 7,3 min Wanduhr) | 5 hosted Jobs je Lauf, rund 0,30 $;
    W2-Messung 0,46/0,49 $ je Lauf (Laeufe 42500066000/42498213290, Rechnung).
  -n lokal 5 | Hans 2026-11-06 (SYS-PCLAST-01 W1) | unveraendert (im Workflow).
  -n github = NUMBER_OF_PROCESSORS | E2, M3 (2 Kerne) | kein Ueberbuchen.
  Satz 0,010 $/min | docs.github.com/en/billing/concepts/product-billing/github-actions,
    Abruf 2026-11-06 (Windows 2-Core) | als Rechnung gekennzeichnet, kennt Verzug
    und fremde Nutzung nicht.
  Budgetschwelle 90 % | Plan "Werte und Grenzen" (⚠ BAUCH, angelehnt an GitHubs
    Hinweise 90/100 %) | Laeufe bleiben lokal, bis der Monat wechselt oder Hans das
    Budget erhoeht.
  Stand-Fenster 3 Artefakte | ⚠ BAUCH: max_parallel_checks heute 1 (.mergify.yml:28),
    im Burst 2 (Plan "Werte und Grenzen") | bei mehr als 3 gleichzeitig schreibenden
    Laeufen kann ein Eintrag fehlen; der Stand zaehlt dann zu wenig (steht im Bericht).
  Artefakt-Aufbewahrung 35 Tage | ein Monat plus 4 Tage (⚠ BAUCH) | der Stand ueberlebt
    den Monatswechsel; ein Monat ohne jeden Lauf ergibt "kein Stand".

`stand-summe`/`stand-sammeln` sprechen nicht selbst mit GitHub: der Workflow laedt
die Artefakte per gh und uebergibt den Ordner. Nur so bleibt die Logik ohne Netz
testbar. `stand-sammeln` liest eine Jobs-Antwort desselben Laufs mit ALLEN Versuchen
(`filter=all`, waehrend die Teile-Pruefung `filter=latest` braucht); gezaehlt wird je
Versuch `<run_id>-<run_attempt>`, Rohminuten = Summe ueber die Jobs OHNE Eigen-Runner-Label
in `labels` von `ceil((completed_at - started_at) / 60 s)`. Ein Re-run verbraucht
eigene hosted Minuten und zaehlt deshalb als eigener Versuch; zweimal gelesene Staende
anderer Laeufe bleiben beim groessten Wert. W3-E4c rechnet aktuelle Versuche aus
filter=all neu und ersetzt sie in jedem Monat; `monate` ordnet jeden Job nach
Startmonat UTC zu (BAUCH: GitHub-Abrechnungszeitpunkt nicht belegt). Alte
Staende mit reiner Lauf-Nummer gelten als Versuch 1. Fehlt an einem Job `run_attempt`,
bricht die Zaehlung ab (fail-closed): sonst landete ein Re-run still unter dem ersten
Versuch und der Monatsstand zaehlte zu wenig. Ebenso bricht ein hosted Job ohne
lesbare Zeitstempel ab (Audit Runde 1): als 0 gezaehlt faellt der Stand zu niedrig aus.

Ein einziges unlesbares Stand-Artefakt macht den GANZEN Stand unbekannt (Audit
Runde 2, K1): sonst entstuende aus den lesbaren eine zu kleine Summe und der
naechste `github`-Lauf startete hosted. `stand-summe` schreibt dann keine Summe
(`::warning::`; der Vorlauf laeuft bei gesetztem Budget lokal), `stand-sammeln`
bricht mit Exit 1 ab, statt eine Teilsumme zu schreiben.

Schlaegt das Schreiben des Stands selbst fehl (Jobs-API, Download, Zeitstempel,
Datei), schreibt der Sammel-Job ueber `stand-unbekannt` eine lesbare Marke
(`format` 1, `unbekannt` = Grund) an dieselbe Stelle. Diese Marke ist KEIN
unlesbares Artefakt: `stand-summe` wertet sie als unbekannten Stand (keine
Summe, Weg `lokal`), `stand-sammeln` traegt sie in jeden neuen Stand des Monats
weiter. So bleibt der zu niedrige Monatsstand sichtbar, statt nach wenigen
Laeufen wieder hosted zu starten (Audit Runde 2, Schreibfehler). Die Marke faellt
mit dem Monatswechsel aus der Summe; die verlorenen Minuten bleiben bis dahin
unbekannt (fail-safe beim Geld).

Exit-Codes:
  0  gueltige Wahl (auch mit Warnung) bzw. Pruefung gruen
  1  Werkzeugfehler (Ausgabe nicht schreibbar) bzw. unbekannter Stand beim Fortschreiben
  2  Teile-Pruefung rot / Eingabe unbrauchbar

Zwei Fehlerklassen, nicht verwechseln:
  * Budget-Kette (Holen/Lesen des Hosted-Stands): der Grund kommt ueber die
    Umgebung `KS_STAND_FEHLER` herein (der Workflow uebergibt ihn nicht als
    CLI-Argument, weil Windows PowerShell 5.1 ein leeres Argument weglaesst).
    Nach Auftrag A3 macht er den Lauf NIE rot: Weg `lokal` oder ohne
    `KS_HOSTED_BUDGET_USD`: Warnung, Weg bleibt; Weg `github` mit Budget:
    `lokal` mit Warnung (fail-safe beim Geld, nie still auf github).
  * Hosted Teil selbst (rot/abgebrochen/kein Bericht): `ks-tests` wird rot
    (fail-closed, E4/W2 Beispiel 2). Das prueft der Sammel-Job; dieses Skript
    entscheidet nur ueber den Weg und ist fuer diesen Fall nicht zustaendig.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# Haus-Muster wie schlank_messung.py: direkter Skriptstart und Paket-Import.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.start_hilfe import verborgen_kwargs

TEILE_LOKAL = 2
TEILE_GITHUB = 5
RUNNER_LOKAL = ["self-hosted", "Windows", "ks-test"]
RUNNER_GITHUB = "windows-latest"
RUNNER_VORTEST_LOKAL = ["self-hosted", "ks-vortest"]
BUDGET_SCHWELLE = 0.90
# 45 % | W3-E6: Ziel 90 % Hans 2026-11-16, Zahl Set (⚠ BAUCH, vier Lokal-Laeufe)
# | ab dieser Startlast alle 5 Teile GitHub statt lokal; kombi nur von Hand.
AUTO_SCHWELLE_GITHUB = 45.0
SATZ_USD_JE_MIN = 0.010
STAND_FORMAT = 1
STAND_FENSTER = 3
STAND_ART = "Rechnung aus Job-Laufzeiten, keine Abrechnung"
_TEIL_NAME = re.compile(r"^ks-tests-teil\s+(\d+)$")


class WegFehler(RuntimeError):
    """Eingabe oder Ausgabe unbrauchbar."""


class StandUnbekannt(WegFehler):
    """Mindestens ein gefundenes Stand-Artefakt liest sich nicht - der Stand ist unbekannt."""


def _log(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def _warnung(text: str) -> None:
    _log(f"::warning::{text}")


# --------------------------------------------------------------------------- #
# Weg, Teile, Matrix
# --------------------------------------------------------------------------- #

def teile_plan(weg: str) -> list[tuple[int, str]]:
    """Eine Quelle fuer Matrix und Soll-Weg je Teil (W3-E2, Variante A)."""
    if weg == "lokal":
        return [(n, "lokal") for n in range(1, TEILE_LOKAL + 1)]
    if weg == "github":
        return [(n, "github") for n in range(1, TEILE_GITHUB + 1)]
    if weg == "kombi":
        return [(n, "lokal" if n <= TEILE_LOKAL else "github")
                for n in range(1, TEILE_GITHUB + 1)]
    raise WegFehler(f"Weg {weg!r} unbekannt")


def _matrix(weg: str, teile: int) -> list[dict]:
    plan = teile_plan(weg)
    if len(plan) != teile:
        raise WegFehler(f"Teilezahl {teile} passt nicht zu {weg}")
    return [{"teil": n, "runner": list(RUNNER_LOKAL) if w == "lokal" else RUNNER_GITHUB,
             "weg": w} for n, w in plan]


def last_bewerten(zustand, prozent, grund) -> dict:
    """Systemgrenze Lastquelle/Umgebung: unlesbar => unbekannt; waehle bestimmt den Ort."""
    fehler = ""
    zahl = None
    if zustand != "gelesen":
        fehler = str(grund).strip() if grund else "Lastquelle unbekannt"
    elif prozent is None or prozent == "":
        fehler = "Wert fehlt (host_cpu_prozent)"
    else:
        try:
            zahl = float(prozent)
        except (TypeError, ValueError):
            fehler = "Wert nicht lesbar (host_cpu_prozent)"
        else:
            if isinstance(prozent, bool) or not math.isfinite(zahl) or not 0 <= zahl <= 100:
                fehler = "host_cpu_prozent ausserhalb 0–100 oder nicht endlich"
    if fehler:
        return {"last_zustand": "unbekannt", "last_prozent": None,
                "last_grund": fehler, "auto_wunsch": "unbekannt"}
    # Schwelle/Quelle/Folge siehe AUTO_SCHWELLE_GITHUB; nur Anzeige runden.
    wunsch = "lokal" if zahl < AUTO_SCHWELLE_GITHUB else "github"
    return {"last_zustand": "gelesen", "last_prozent": zahl,
            "last_grund": "", "auto_wunsch": wunsch}


def _last_text(last: dict) -> str:
    if last["last_zustand"] == "unbekannt":
        return f"Last: unbekannt ({last['last_grund']})"
    zahl = f"{last['last_prozent']:.1f}".replace(".", ",")
    if last.get("last_quelle") == "psutil":
        grund = last["grund_prometheus"]
        zusatz = f"; Prometheus: {grund}" if grund else ""
        return f"Last: {zahl} % (gelesen, psutil{zusatz})"
    return f"Last: {zahl} % (gelesen)"


def last_lesen(*, url=None, oeffner=None, cpu_leser=None) -> dict:
    """Beide Quellen lesen (HTTP 2,0 s, psutil 0,5 s); Maximum gilt."""
    try:
        import lastsicht
        befund = lastsicht.host_cpu_lesen(url=url, oeffner=oeffner, cpu_leser=cpu_leser)
        grund = f"Prometheus: {befund['grund_prometheus']}; psutil: {befund['grund_psutil']}"
        last = last_bewerten("gelesen" if befund["prozent"] is not None else "unbekannt",
                             befund["prozent"], grund)
        last["last_quelle"] = befund["quelle"]
        last["grund_prometheus"] = befund["grund_prometheus"]
        last["exporter_probe_alter_sekunden"] = befund["prometheus_befund"].get("exporter_probe_alter_sekunden")
        return last
    except Exception as exc:  # noqa: BLE001 -- Bestandsvertrag: Last-Lesefehler nie rot
        # Import-/Prozessgrenzenfehler sind sichtbar unbekannt, nicht rot (GL-12).
        return dict(last_bewerten("unbekannt", None, f"{type(exc).__name__}: {exc}"),
                    last_quelle="keine")


def cmd_last_lesen(args: argparse.Namespace) -> int:
    last = last_lesen(url=args.prometheus_url)
    text = _last_text(last)
    print(text)
    if "exporter_probe_alter_sekunden" in last:
        print(f"Probe-Alter (nur Befund): {last['exporter_probe_alter_sekunden']}")
    try:
        if args.zusammenfassung:
            with open(args.zusammenfassung, "a", encoding="utf-8") as handle:
                handle.write(text + "\n")
        prozent = "" if last["last_prozent"] is None else str(last["last_prozent"])
        zeilen = [f"last_zustand={last['last_zustand']}", f"last_prozent={prozent}",
                  "last_grund=" + last["last_grund"].replace("\r", " ").replace("\n", " ")]
        if args.ausgabe:
            with open(args.ausgabe, "a", encoding="utf-8") as handle:
                handle.write("\n".join(zeilen) + "\n")
        else:
            print("\n".join(zeilen))
    except (OSError, UnicodeError) as exc:
        _warnung(f"Last-Ausgabe nicht schreibbar: {exc}; Last unbekannt")
    return 0


def _stand_summe_lesen(pfad: str | None) -> float | None:
    """Gelesene Monatssumme ($) oder None (Datei fehlt/unlesbar)."""
    if not pfad:
        return None
    datei = Path(pfad)
    if not datei.is_file():
        return None
    try:
        summe = float(datei.read_text(encoding="utf-8").strip())
        return summe if math.isfinite(summe) and summe >= 0 else None
    except (OSError, UnicodeError, ValueError):
        return None


def _burst_git_start(args, **kwargs):
    """Benannter, fensterloser Git-Start; die Burst-Grenze bleibt injizierbar."""
    return subprocess.run(args, check=False, **kwargs, **verborgen_kwargs())


def burst_ort_lesen(roh: str | None) -> tuple[str, str]:
    """KS_BURST_ORT -> (`github`|`auto`, Warnung). Unbekannt wirkt wie auto, sichtbar."""
    wert = (roh or "").strip().lower()
    if wert in ("", "auto"):
        return "auto", ""
    if wert == "github":
        return "github", ""
    return "auto", f"KS_BURST_ORT='{wert}' unbekannt - wie auto"


def burst_waehlen(zweig: str, last: dict, *, git=None, ort: str = "auto") -> tuple[str, str, str, bool]:
    """W4b: Kette >=2 hosted, sonst auto-Lastregel; viertes Feld: Kette >=2.

    `ort="github"` (#3643): immer github, ohne Git-Zaehlung; Kette bleibt False,
    damit Sperre und Budget in `waehle` unveraendert als Rueckfall greifen.
    """
    wunsch = last["auto_wunsch"]
    if ort == "github":
        return "github", (f"burst: Ort github, Zweig {zweig!r}, {_last_text(last)}, "
                          "Wahl github"), "", False
    weg = wunsch  # Unbekannt bleibt Wunsch; waehle prueft Sperre und Budget.
    def befund(zaehlwert, weg):
        return f"burst: Zweig {zweig!r}, Zaehlwert {zaehlwert}, {_last_text(last)}, Wahl {weg}"

    if not zweig.startswith("mergify/merge-queue/"):
        return weg, befund("n/a", weg) + " (kein Pruefzweig)", "", False
    if os.environ.get("KS_BURST_GIT_FEHLER"):
        text = befund("unbekannt", weg) + f": {' '.join(os.environ['KS_BURST_GIT_FEHLER'].splitlines())}"
        return weg, text, text, False
    if git is None:
        git = _burst_git_start
    try:
        def lesen(args):
            p = git(["git", *args], capture_output=True, text=True, encoding="utf-8",
                    stdin=subprocess.DEVNULL)
            if p.returncode:
                raise WegFehler(f"git {args[0]} Exit {p.returncode}: {p.stderr.strip()}")
            return p.stdout.strip()
        base = lesen(["merge-base", "HEAD", "origin/main"])
        if not re.fullmatch(r"[0-9a-f]{40,64}", base):
            raise WegFehler("merge-base ohne lesbare Objekt-ID")
        # Wert: ALLE first-parent-Merges ueber merge-base; Quelle: P3a-f und
        # Router-Beleg 18.11.2026 ('Merge of PR 2541'). Folge: >=2 hosted,
        # sonst auto-Lastregel (W4b); PR-interne Merges zaehlen nicht.
        # Titel dienen nur der Plausibilitaet, nie als Filter/Obergrenze.
        titel = lesen(["log", "--first-parent", "--merges", "--format=%s", f"{base}..HEAD"])
        merges = titel.splitlines()
        anzahl = len(merges)
        unplausibel = any(not re.match(r"^Merge of (#|PR )\d+\b", z) for z in merges)
    except (OSError, UnicodeError, WegFehler) as exc:
        text = befund("unbekannt", weg) + f": {' '.join(str(exc).splitlines())}"
        return weg, text, text, False
    kette = anzahl >= 2
    if kette:
        weg = "github"
    text = befund(anzahl, weg)
    warnung = text if anzahl == 0 else ""
    if unplausibel:
        warnung = "burst: unerwarteter Merge-Betreff; alle first-parent-Merges gezaehlt"
    return weg, text, warnung, kette


def waehle(variable: str | None, eingabe: str | None, budget_roh: str | None,
          stand_pfad: str | None, stand_fehler: str | None = None,
          last_zustand=None, last_prozent=None, last_grund=None, sperre=None,
          *, zweig=None, git=None, burst_ort=None) -> dict:
    """Reine Entscheidung mit additiven Last-/Wunsch-Feldern, ohne Ausgabe.

    `stand_fehler` ist der Grund, warum die Budget-Kette (Hosted-Stand holen) nicht
    lesbar war. Ein solcher Fehler macht den Lauf NIE rot (Audit A3):
      * Weg `lokal` oder `KS_HOSTED_BUDGET_USD` nicht gesetzt: Warnung, Weg bleibt.
      * Weg `github` MIT Budget: Weg `lokal` mit Warnung (fail-safe beim Geld,
        nie still auf github, nie rot).

    Abgrenzung: "fail-closed" im Auftrag gilt fuer den hosted TEIL (rot, abgebrochen
    oder kein Bericht -> `ks-tests` rot, E4). Ein Fehler der Budget-KETTE ist dagegen
    nach Auftrag Punkt 3 "lokal, sichtbar, nicht rot" - deshalb hier Warnung
    statt Exit 2.
    """
    variable = (variable or "").strip().lower()
    eingabe = (eingabe or "").strip().lower()
    stand_fehler = (stand_fehler or "").strip()
    roh = eingabe if eingabe and eingabe != "variable" else variable
    last = last_bewerten(last_zustand, last_prozent, last_grund)
    warnungen: list[str] = []
    grund = ""
    burst_kette = False
    burst_ort_github = False
    if roh == "lokal":
        weg = "lokal"
        grund = "Schalter lokal"
    elif roh in ("github", "kombi"):
        weg = roh
        grund = f"Schalter {roh}"
    elif roh == "auto":
        wunsch = last["auto_wunsch"]
        weg = "github" if wunsch == "unbekannt" else wunsch
        grund = f"auto: Last {wunsch}, {weg}"
    elif not roh:
        weg = "lokal"
        grund = "KS_TEST_WEG nicht gesetzt - lokal"
        warnungen.append(grund)
    elif roh == "burst":
        if zweig is None:
            # GitHub: head_ref ist bei PRs gesetzt, ref_name bei Handstarts.
            zweig = os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF_NAME", "")
        ort, ort_warnung = burst_ort_lesen(burst_ort)
        if ort_warnung:
            warnungen.append(ort_warnung)
        weg, grund, warnung, burst_kette = burst_waehlen(zweig, last, git=git, ort=ort)
        burst_ort_github = ort == "github"
        if warnung:
            warnungen.append(warnung)
            if warnung == grund:
                grund = ""  # Burst-Befund unten genau einmal, auch bei Zaehlwert 0.
    else:
        weg = "lokal"
        grund = f"KS_TEST_WEG='{roh}' unbekannt - lokal"
        warnungen.append(grund)
    unbekannte_last = (last["auto_wunsch"] == "unbekannt"
                       and not burst_ort_github
                       and (roh == "auto" or (roh == "burst" and not burst_kette)))
    if unbekannte_last:
        weg = "github"
        grund = (grund + " | " if grund else "") + "Last unbekannt, als hohe Last behandelt"
    teile = TEILE_LOKAL if weg == "lokal" else TEILE_GITHUB

    sperrstand = "unbekannt"
    if sperre == "frei":
        sperrstand = "frei"
    elif isinstance(sperre, str) and sperre.startswith("gesperrt"):
        sperrstand = "gesperrt"
    if weg in ("github", "kombi"):
        if sperrstand == "gesperrt":
            weg, teile = "lokal", TEILE_LOKAL
            warnungen.append(f"GitHub hat hosted abgelehnt ({sperre}), bis Monatsende lokal")
        elif sperrstand == "unbekannt":
            if roh == "auto" or (roh == "burst" and not burst_kette):
                weg, teile = "lokal", TEILE_LOKAL
                warnungen.append("Sperrstand unbekannt – lokal")
            else:
                warnungen.append(f"Sperrstand unbekannt – manueller Weg {weg} bleibt")

    if weg in ("github", "kombi"):
        budget_text = (budget_roh or "").strip()
        if not budget_text:
            grund = (grund + " | " if roh == "burst" or unbekannte_last else "") + "keine Budgetsperre, KS_HOSTED_BUDGET_USD nicht gesetzt"
            if stand_fehler:
                warnungen.append(f"Budgetsperre nicht lesbar ({stand_fehler}) - "
                                 f"{weg} ohne Budget, nicht rot")
        else:
            try:
                budget = float(budget_text)
            except ValueError:
                budget = None
            if budget is None or not math.isfinite(budget) or budget <= 0:
                weg, teile = "lokal", TEILE_LOKAL
                warnungen.append("KS_HOSTED_BUDGET_USD ungueltig - lokal")
            elif stand_fehler:
                weg, teile = "lokal", TEILE_LOKAL
                warnungen.append(f"Budgetsperre nicht lesbar ({stand_fehler}) - lokal "
                                 f"(Budget {budget:.2f} $, fail-safe beim Geld)")
            else:
                summe = _stand_summe_lesen(stand_pfad)
                if summe is None:
                    weg, teile = "lokal", TEILE_LOKAL
                    warnungen.append(f"kein Hosted-Stand lesbar - lokal (Budget {budget:.2f} $, "
                                     "fail-safe beim Geld)")
                elif summe >= BUDGET_SCHWELLE * budget:
                    weg, teile = "lokal", TEILE_LOKAL
                    warnungen.append(f"Budgetstand {summe:.2f} $ (Rechnung) >= 90 % von {budget:.2f} $ - lokal")
    elif stand_fehler:
        warnungen.append(f"Budgetsperre nicht lesbar ({stand_fehler}) - Weg lokal, nicht rot")
    warnung = " | ".join(warnungen)
    if warnung:
        grund = f"{grund} | {warnung}" if grund else warnung
    return dict(weg=weg, teile=teile, grund=grund, warnung=warnung,
                matrix=_matrix(weg, teile), teile_schwer=3 if weg == "kombi" else 0,
                sperre=sperrstand, **last)


def vortest_weg(variable: str | None, eingabe: str | None, *, last_zustand=None,
                last_prozent=None, last_grund=None, sperre=None, stand_fehler=None) -> dict:
    """Ein Job, dieselbe Weiche; kombi/burst sind fuer ihn auto (GL5-E2).

    Kein Budget bis GL-7a (Hans); die Hosted-Sperre bleibt wirksam.
    """
    def einzel(wert):
        return "auto" if (wert or "").strip().lower() in ("kombi", "burst") else wert

    wahl = waehle(einzel(variable), einzel(eingabe), None, None,
                 stand_fehler=stand_fehler, last_zustand=last_zustand,
                 last_prozent=last_prozent, last_grund=last_grund, sperre=sperre)
    if wahl["last_zustand"] == "unbekannt":
        warnung = "Last unbekannt: " + wahl["last_grund"]
        wahl["warnung"] = " | ".join(w for w in (wahl["warnung"], warnung) if w)
        wahl["grund"] += " | " + warnung
    wahl["runner"] = list(RUNNER_VORTEST_LOKAL) if wahl["weg"] == "lokal" else RUNNER_GITHUB
    return wahl


def cmd_vortest_waehlen(args: argparse.Namespace) -> int:
    wahl = vortest_weg(args.variable, args.eingabe,
                      last_zustand=os.environ.get("KS_LAST_ZUSTAND"),
                      last_prozent=os.environ.get("KS_LAST_PROZENT"),
                      last_grund=os.environ.get("KS_LAST_GRUND"),
                      sperre=os.environ.get("KS_HOSTED_SPERRE"),
                      stand_fehler=os.environ.get("KS_STAND_FEHLER"))
    if wahl["warnung"]:
        _warnung(wahl["warnung"])
    zeilen = [f"weg={wahl['weg']}", "runner=" + json.dumps(wahl["runner"])]
    for key in ("grund", "last_zustand", "last_prozent", "last_grund"):
        wert = "" if wahl[key] is None else str(wahl[key])
        zeilen.append(f"{key}=" + wert.replace("\r", " ").replace("\n", " "))
    text = f"Vortest: {wahl['weg']} | {_last_text(wahl)} | {wahl['grund']}"
    print(text)
    if args.zusammenfassung:
        with open(args.zusammenfassung, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    if args.ausgabe:
        with open(args.ausgabe, "a", encoding="utf-8") as handle:
            handle.write("\n".join(zeilen) + "\n")
    else:
        print("\n".join(zeilen))
    return 0


def cmd_waehlen(args: argparse.Namespace) -> int:
    wahl = waehle(
        variable=args.variable, eingabe=args.eingabe, budget_roh=args.budget,
        stand_pfad=args.stand, stand_fehler=getattr(args, "stand_fehler", None),
        last_zustand=os.environ.get("KS_LAST_ZUSTAND"),
        last_prozent=os.environ.get("KS_LAST_PROZENT"), last_grund=os.environ.get("KS_LAST_GRUND"),
        sperre=os.environ.get("KS_HOSTED_SPERRE"),
        burst_ort=os.environ.get("KS_BURST_ORT"))
    weg, teile, grund, warnung = (wahl[k] for k in ("weg", "teile", "grund", "warnung"))
    if warnung:
        _warnung(warnung)
    matrix = wahl["matrix"]
    zeilen = [f"weg={weg}", f"teile={teile}",
              f"matrix={json.dumps(matrix, ensure_ascii=False)}", f"grund={grund}",
              f"auto_wunsch={wahl['auto_wunsch']}", f"teile_schwer={wahl['teile_schwer']}"]
    text = (f"Testweg: {weg} | Teile: {teile} | {_last_text(wahl)} → Wunsch "
            f"{wahl['auto_wunsch']} | Schalter {args.eingabe or args.variable} | {grund}")
    print(text)
    zusammenfassung = getattr(args, "zusammenfassung", None)
    if zusammenfassung:
        try:
            with open(zusammenfassung, "a", encoding="utf-8") as handle:
                handle.write(text + "\n")
        except OSError as exc:
            raise WegFehler(f"Zusammenfassung {zusammenfassung} nicht schreibbar: {exc}") from exc
    ausgabe = args.ausgabe
    if not ausgabe:
        _log("HINWEIS: GITHUB_OUTPUT nicht gesetzt - Ausgaben nur auf stdout")
        for zeile in zeilen:
            print(zeile)
        return 0
    try:
        with open(ausgabe, "a", encoding="utf-8") as handle:
            handle.writelines(f"{zeile}\n" for zeile in zeilen)
    except OSError as exc:
        raise WegFehler(f"Ausgabe {ausgabe} nicht schreibbar: {exc}") from exc
    return 0


# --------------------------------------------------------------------------- #
# Teile je Job pruefen (E4.2)
# --------------------------------------------------------------------------- #

def _als_objekt(daten) -> dict:
    if isinstance(daten, dict):
        return daten
    if isinstance(daten, str):
        try:
            daten = json.loads(daten)
        except ValueError as exc:
            raise WegFehler(f"Jobs-Antwort ist kein JSON: {exc}") from exc
    if not isinstance(daten, dict):
        raise WegFehler("Jobs-Antwort ist kein Objekt")
    return daten


def _lies_datei(pfad) -> str:
    try:
        return Path(pfad).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise WegFehler(f"Jobs-Antwort nicht lesbar ({pfad}): {exc}") from exc


def pruefe_teil_jobs(jobs_json, soll: int, weg: str) -> tuple[bool, list[str]]:
    """(ok, Zeilen). `jobs_json`: Antwort der Jobs-API (dict, JSON-Text oder Datei).

    Rot, wenn die Zahl der Teile nicht `soll` ist, die Nummern nicht {1..soll}
    sind, ein Teil nicht `success` ist oder der Weg nicht passt (github: kein
    Eigen-Runner-Label erwartet; lokal: Eigen-Runner-Label erwartet).
    """
    daten = _als_objekt(jobs_json)
    jobs = daten.get("jobs")
    if not isinstance(jobs, list):
        return False, ["ROT: Jobs-Antwort ohne Liste jobs"]
    teile: dict[int, dict] = {}
    doppelt = []
    for job in jobs:
        treffer = _TEIL_NAME.match(str(job.get("name") or ""))
        if treffer:
            nummer = int(treffer.group(1))
            if nummer in teile:
                doppelt.append(nummer)
            teile[nummer] = job
    fehler: list[str] = []
    if doppelt:
        fehler.append(f"Doppelte Teilnummern {doppelt}")
    zeilen: list[str] = []
    if weg not in ("lokal", "github", "kombi"):
        fehler.append(f"Weg {weg!r} unbekannt")
        plan = {}
    else:
        plan = dict(teile_plan(weg))
        if soll != len(plan):
            fehler.append(f"Soll {soll} passt nicht zu Weg {weg} ({len(plan)} Teile)")
    if len(teile) != soll:
        fehler.append(f"{len(teile)} Teile gefunden, erwartet {soll}")
    if sorted(teile) != list(range(1, soll + 1)):
        fehler.append(f"Teilnummern {sorted(teile)}, erwartet 1..{soll}")
    for nummer in sorted(teile):
        job = teile[nummer]
        labels = [str(x) for x in (job.get("labels") or [])]
        runner = str(job.get("runner_name") or "")
        conclusion = str(job.get("conclusion") or "")
        zeilen.append(f"Teil {nummer}: {runner}, {','.join(labels)}, {conclusion}")
        if conclusion != "success":
            fehler.append(f"Teil {nummer}: conclusion {conclusion!r} (erwartet success)")
        if nicht_gestartet(job):
            zeilen.append(f"Teil {nummer}: von GitHub nicht gestartet (kein Schritt, kein Runner) "
                          "– kein Testfehler; bis Monatsende läuft alles lokal, PR neu einreihen")
        eigen = "self-hosted" in labels
        if nummer not in plan:
            fehler.append(f"Teil {nummer} nicht im Teileplan")
            continue
        if plan[nummer] == "github" and eigen:
            fehler.append(f"Teil {nummer} lief auf Eigen-Runner ({','.join(labels)}) - erwartet github")
        if plan[nummer] == "lokal" and not eigen:
            fehler.append(f"Teil {nummer} lief ohne Eigen-Runner ({','.join(labels)}) - erwartet lokal")
    if fehler:
        zeilen += [f"ROT: {text}" for text in fehler]
        return False, zeilen
    zeilen.append(f"Teile je Job: ok ({soll} Teile, Weg {weg})")
    return True, zeilen


def cmd_teile_pruefen(args: argparse.Namespace) -> int:
    try:
        soll = int(args.soll)
    except (TypeError, ValueError):
        raise WegFehler(f"--soll ist keine Zahl: {args.soll!r}") from None
    try:
        ok, zeilen = pruefe_teil_jobs(_lies_datei(args.jobs), soll, (args.weg or "").strip().lower())
    except (OSError, UnicodeError) as exc:
        raise WegFehler(f"Jobs-Antwort nicht lesbar ({args.jobs}): {exc}") from exc
    for zeile in zeilen:
        print(zeile)
    if args.zusammenfassung:
        try:
            with open(args.zusammenfassung, "a", encoding="utf-8") as handle:
                handle.write("Teile je Job:\n" + "".join(f"- {z}\n" for z in zeilen))
        except OSError as exc:
            raise WegFehler(f"Zusammenfassung {args.zusammenfassung} nicht schreibbar: {exc}") from exc
    return 0 if ok else 2


# --------------------------------------------------------------------------- #
# Hosted-Stand: Rohminuten und Monatssumme (P2)
# --------------------------------------------------------------------------- #

def nicht_gestartet(job: dict) -> bool:
    """Gemessene Jobs-API-Signatur, ohne Namens-/Zeitbedingung (E5a).

    Fehlende optionale API-Felder gelten laut Vertrag wie null. Andere
    GitHub-Startfehler gleicher Form bleiben als Fehlalarm ununterscheidbar.
    """
    labels = job.get("labels")
    return ((labels is None or "self-hosted" not in labels)
            and job.get("status") == "completed" and job.get("conclusion") == "failure"
            and job.get("steps") in (None, [])
            and job.get("runner_id") in (None, 0) and job.get("runner_name") in (None, ""))


def sperre_erkennen(jobs_json, jetzt: datetime) -> dict | None:
    """Alle Versuche lesen; die juengste Ablehnung bestimmt den UTC-Monat."""
    daten = _als_objekt(jobs_json)
    jobs = daten.get("jobs")
    if not isinstance(jobs, list) or any(not isinstance(j, dict) for j in jobs):
        raise WegFehler("Jobs-Antwort ohne Liste von Job-Objekten")
    if "total_count" in daten and daten["total_count"] != len(jobs):
        raise WegFehler("Jobs-Antwort unvollstaendig (total_count)")
    abgelehnt = []
    for job in jobs:
        if nicht_gestartet(job):
            # Externe API-Grenze: started_at, sonst created_at, sonst jetzt (Plan E5a.3).
            roh = job.get("started_at")
            if roh is None or roh == "":
                roh = job.get("created_at")
            zeit = jetzt if roh is None or roh == "" else _jetzt(str(roh))
            abgelehnt.append((zeit.astimezone(timezone.utc), job))
    if not abgelehnt:
        return None
    zeit, juengster = max(abgelehnt, key=lambda paar: paar[0])
    monat = _monat(zeit)
    jobs_monat = [j for t, j in abgelehnt if _monat(t) == monat]
    teile = sorted({int(m.group(1)) for j in jobs_monat
                    if (m := _TEIL_NAME.match(str(j.get("name"))))})
    felder = ("id", "name", "status", "conclusion", "created_at", "started_at",
              "completed_at", "labels", "runner_id", "runner_name", "check_run_url")
    beleg = [dict({k: j.get(k) for k in felder}, schritte=0) for j in jobs_monat]
    return dict(monat=monat, erkannt_um=zeit.isoformat().replace("+00:00", "Z"),
                lauf=f"{juengster.get('run_id')}-{juengster.get('run_attempt')}", teile=teile,
                grund=f"hosted Teil {', '.join(map(str, teile))} von GitHub nicht gestartet "
                      "(conclusion failure, kein Schritt, kein Runner)", beleg=beleg)


def sperre_des_monats(staende: list[dict], monat: str) -> dict | None:
    marken = [s["sperre"] for s in staende if "sperre" in s and s["sperre"]["monat"] == monat]
    return min(marken, key=lambda m: _jetzt(m["erkannt_um"])) if marken else None


def _sperrzeile(marke: dict | None) -> str:
    if marke is None:
        return "frei"
    return f"gesperrt: {marke['grund']} | seit {marke['erkannt_um']} | Lauf {marke['lauf']}"


def sperre_zustand(stand_zeile, probe_zeile) -> str:
    """Gelesene Zeile oder leer (= unbekannt); Stand-Sperre braucht keine Probe."""
    if isinstance(stand_zeile, str) and stand_zeile.startswith("gesperrt"):
        return stand_zeile
    if isinstance(probe_zeile, str) and probe_zeile.startswith("gesperrt"):
        return probe_zeile
    if stand_zeile == "frei" and probe_zeile == "frei":
        return "frei"
    return ""


def cmd_sperre_gegenprobe(args: argparse.Namespace) -> int:
    jetzt = _jetzt(args.jetzt)
    marke = sperre_erkennen(_lies_datei(args.jobs), jetzt)
    if marke is not None and marke["monat"] != _monat(jetzt):
        marke = None
    zeile = _sperrzeile(marke)
    if marke is not None:
        zeile += " (Gegenprobe)"
    Path(args.ausgabe).write_text(zeile + "\n", encoding="utf-8")
    return 0


def _sperre_gueltig(marke) -> bool:
    return (isinstance(marke, dict) and isinstance(marke.get("monat"), str)
            and bool(re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", marke["monat"]))
            and all(isinstance(marke.get(k), str) and bool(marke[k].strip())
                    for k in ("erkannt_um", "lauf", "grund")))


def _stand_dateien(ordner: str | None) -> tuple[list[dict], list[str]]:
    """(lesbare Stande, Befunde zu unlesbaren Stand-Dateien) unter `ordner` (rekursiv).

    Jede Datei, die sich nicht als Stand lesen laesst (Download/Parse/Format oder ein
    unlesbarer Minuten-Wert), steht im zweiten Teil. Der Aufrufer behandelt ein nicht
    leeres Ergebnis als "Stand unbekannt" (K1): keine Teilsumme aus den uebrigen Dateien.
    """
    if not ordner:
        return [], []
    wurzel = Path(ordner)
    if not wurzel.is_dir():
        return [], []
    staende: list[dict] = []
    unlesbar: list[str] = []
    for pfad in sorted(wurzel.rglob("*.json")):
        try:
            daten = json.loads(pfad.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            unlesbar.append(f"{pfad} unlesbar ({exc})")
            continue
        if isinstance(daten, dict) and daten.get("format") == STAND_FORMAT \
                and isinstance(daten.get("laeufe"), dict):
            schlecht = [k for k, v in daten["laeufe"].items()
                        if isinstance(v, bool) or not isinstance(v, (int, float))
                        or not math.isfinite(v) or not str(k).strip()]
            if "sperre" in daten and not _sperre_gueltig(daten["sperre"]):
                unlesbar.append(f"{pfad} hat eine unlesbare Sperr-Marke")
            elif "monate" in daten and not _monate_gueltig(daten["monate"]):
                unlesbar.append(f"{pfad} hat unlesbare Monate/Lauf-Minuten")
            elif schlecht:
                # K1 auch fuer die Werte: ein still ignorierter Eintrag zaehlte zu wenig.
                werte = ", ".join(map(str, schlecht))
                unlesbar.append(f"{pfad} hat unlesbare Lauf-Minuten ({werte})")
            elif "unbekannt" in daten and not (isinstance(daten["unbekannt"], str)
                                               and daten["unbekannt"].strip()):
                # Marke aus `stand-unbekannt` ohne lesbaren Grund: nicht deuten, sondern unbekannt.
                unlesbar.append(f"{pfad} hat eine unlesbare Unbekannt-Marke")
            else:
                staende.append(daten)
        else:
            unlesbar.append(f"{pfad} hat nicht das Format {STAND_FORMAT}")
    return staende, unlesbar


def _monate_gueltig(monate) -> bool:
    return isinstance(monate, dict) and all(
        isinstance(monat, str) and bool(re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", monat))
        and isinstance(laeufe, dict) and all(
            isinstance(k, str) and bool(k.strip()) and not isinstance(v, bool)
            and isinstance(v, (int, float)) and math.isfinite(v)
            for k, v in laeufe.items()) for monat, laeufe in monate.items())


def _monat(jetzt: datetime) -> str:
    return jetzt.astimezone(timezone.utc).strftime("%Y-%m")


def _versuchs_schluessel(roh) -> str:
    """`<run_id>-<run_attempt>`; alte reine Lauf-Nummer gilt als Versuch 1.

    Stand-Artefakte vor Audit Runde 3 (SYS-PCLAST-01 W2) tragen nur die Lauf-Nummer.
    Sie wird auf Versuch 1 abgebildet, damit derselbe Lauf nicht als zweiter Eintrag
    neben seinen neuen Versuchs-Schluesseln in die Monatssumme kommt.
    """
    text = str(roh)
    return f"{text}-1" if text.isdigit() else text


def monats_laeufe(staende: list[dict], monat: str, *, ohne=()) -> dict[str, float]:
    """Vereinigung der Versuchs-Minuten des Monats (je Versuchs-Schluessel der groesste Wert)."""
    laeufe: dict[str, float] = {}
    for stand in staende:
        if "monate" in stand:
            if monat not in stand["monate"]:
                continue
            quelle = stand["monate"][monat]
        elif stand["monat"] == monat:
            quelle = stand["laeufe"]
        else:
            continue
        for lauf, minuten in quelle.items():
            if isinstance(minuten, (int, float)) and not isinstance(minuten, bool):
                schluessel = _versuchs_schluessel(lauf)
                if schluessel not in ohne:
                    if schluessel in laeufe:
                        laeufe[schluessel] = max(laeufe[schluessel], float(minuten))
                    else:
                        laeufe[schluessel] = float(minuten)
    return laeufe


UNBEKANNT_TRENNER = " | "


def unbekannte_staende(staende: list[dict], monat: str) -> list[str]:
    """Einzel-Gruende der lesbaren Unbekannt-Marken des Monats, sortiert und ohne Doppel.

    `stand-sammeln` reicht die Gruende verkettet (UNBEKANNT_TRENNER) weiter. Ohne Zerlegen
    zaehlte jede Verkettung als neuer Grund und die Marke wuchs je Lauf etwa aufs Doppelte
    (GL-28, #3969: 2 GB Stand-Artefakt, Vortest-Haenger in "Hosted-Stand holen").
    """
    gruende: set[str] = set()
    for s in staende:
        if s.get("monat") == monat and s.get("unbekannt"):
            for teil in str(s["unbekannt"]).split(UNBEKANNT_TRENNER):
                if teil.strip():
                    gruende.add(teil.strip())
    return sorted(gruende)


def _job_rohminuten(job: dict) -> int:
    """Volle Minuten eines Jobs; ein Eigen-Runner zaehlt 0.

    Ein hosted Job ohne lesbare Zeitstempel ist ein Fehler (fail-closed, Audit Runde 1):
    als 0 gezaehlt faellt der Budgetstand zu niedrig aus, und ein spaeterer `github`-Lauf
    startete hosted trotz unvollstaendiger Zaehlerdaten. Self-hosted Jobs beruehren den
    Budgetstand nicht; dort sind fehlende Zeiten folgenlos (der eigene, noch laufende
    Sammel-Job hat kein `completed_at`). Tatsaechlich uebersprungene Jobs ohne
    Schritte/Runner zaehlen ebenfalls 0: ihre API-Zeiten koennen negativ sein
    (gemessene Rohantwort 42583847375), ohne dass Arbeit ausgefuehrt wurde.
    """
    labels = [str(x) for x in (job.get("labels") or [])]
    if "self-hosted" in labels:
        return 0
    if (job.get("status") == "completed" and job.get("conclusion") == "skipped"
            and job.get("steps") in (None, []) and job.get("runner_id") in (None, 0)
            and job.get("runner_name") in (None, "")):
        return 0
    name = job.get("name") or "<ohne Name>"
    roh_start = job.get("started_at")
    roh_ende = job.get("completed_at")
    if not roh_start or not roh_ende:
        raise WegFehler(
            f"Job {name} ohne started_at/completed_at - hosted Minuten nicht bestimmbar "
            "(fail-closed)")
    try:
        start = datetime.fromisoformat(str(roh_start).replace("Z", "+00:00"))
        ende = datetime.fromisoformat(str(roh_ende).replace("Z", "+00:00"))
    except ValueError as exc:
        raise WegFehler(
            f"Job {name} hat unlesbare Zeitstempel ({roh_start!r}, {roh_ende!r}) - "
            "hosted Minuten nicht bestimmbar (fail-closed)") from exc
    sekunden = (ende - start).total_seconds()
    if sekunden < 0:
        raise WegFehler(
            f"Job {name} endet vor seinem Start ({roh_start!r} > {roh_ende!r}) - "
            "hosted Minuten nicht bestimmbar (fail-closed)")
    return math.ceil(sekunden / 60)


def rohminuten(jobs_json) -> int:
    """Summe der vollen Minuten ueber alle Jobs OHNE Eigen-Runner-Label in labels."""
    daten = _als_objekt(jobs_json)
    jobs = daten.get("jobs")
    if not isinstance(jobs, list):
        raise WegFehler("Jobs-Antwort ohne Liste jobs")
    return sum(_job_rohminuten(job) for job in jobs)


def versuchs_minuten(jobs_json, lauf: str = "") -> dict[str, int]:
    """Rohminuten je Versuch `<run_id>-<run_attempt>`.

    `run_id` kommt aus dem Job, sonst aus `lauf` (GITHUB_RUN_ID/--lauf). Fehlt an
    einem Job `run_attempt`, ist ein Re-run nicht vom ersten Versuch zu trennen -
    dann bricht die Zaehlung ab (fail-closed), statt zu wenig zu zaehlen.
    """
    daten = _als_objekt(jobs_json)
    jobs = daten.get("jobs")
    if not isinstance(jobs, list):
        raise WegFehler("Jobs-Antwort ohne Liste jobs")
    if not jobs:
        raise WegFehler("Jobs-Antwort ohne Jobs - Versuch nicht bestimmbar (fail-closed)")
    versuche: dict[tuple[str, str], int] = {}
    for job in jobs:
        if not isinstance(job, dict):
            raise WegFehler("Jobs-Antwort enthaelt einen Job ohne Objekt (fail-closed)")
        versuch = job.get("run_attempt")
        if versuch is None or str(versuch).strip() == "":
            raise WegFehler("Job ohne run_attempt - Re-run nicht zaehlbar (fail-closed)")
        lauf_id = str(job.get("run_id") or lauf or "").strip()
        if not lauf_id:
            raise WegFehler("Lauf-Nummer fehlt (--lauf oder run_id in der Jobs-Antwort)")
        schluessel = (lauf_id, str(versuch).strip())
        versuche[schluessel] = versuche.get(schluessel, 0) + _job_rohminuten(job)
    return {f"{k[0]}-{k[1]}": minuten for k, minuten in sorted(versuche.items())}


def versuchs_minuten_nach_monat(jobs_json, lauf: str, jetzt: datetime) -> dict[str, dict[str, int]]:
    """Job-Start UTC bestimmt den Monat; ein Eigen-Runner ohne Start zaehlt jetzt 0.

    Vollstaendige Daten bleiben Pflicht, sonst keine zu niedrige Budget-Summe.
    Auch rein lokale Versuche tragen einen 0-Eintrag im Startmonat.
    """
    daten = _als_objekt(jobs_json)
    versuchs_minuten(daten, lauf)  # gemeinsame fail-closed Validierung der Versuche/Zeiten
    if "total_count" in daten and daten["total_count"] != len(daten["jobs"]):
        raise WegFehler("Jobs-Antwort unvollstaendig (total_count)")
    monate: dict[str, dict[str, int]] = {}
    for job in daten["jobs"]:
        schluessel, minuten = next(iter(versuchs_minuten({"jobs": [job]}, lauf).items()))
        start = job.get("started_at")
        try:
            zeit = datetime.fromisoformat(str(start).replace("Z", "+00:00"))
            if zeit.tzinfo is None:
                raise ValueError("Start ohne Zeitzone")
        except (TypeError, ValueError):
            if "self-hosted" not in job["labels"]:
                raise WegFehler("hosted Job ohne lesbaren started_at (fail-closed)") from None
            zeit = jetzt
        monat = _monat(zeit.astimezone(timezone.utc))
        eintraege = monate.setdefault(monat, {})
        if schluessel not in eintraege:
            eintraege[schluessel] = 0
        eintraege[schluessel] += minuten
    return monate


def cmd_stand_summe(args: argparse.Namespace) -> int:
    jetzt = _jetzt(args.jetzt)
    staende, unlesbar = _stand_dateien(args.artefakte)
    if unlesbar:
        # K1: ein unlesbares Artefakt macht die Summe unbekannt. Keine Datei schreiben, damit
        # `waehlen` den fehlenden Stand erkennt (github mit Budget bleibt lokal, fail-safe beim Geld).
        _warnung("Hosted-Stand unbekannt: " + "; ".join(unlesbar) +
                 " - keine Summe geschrieben (fail-safe beim Geld)")
        return 0
    if args.sperre_ausgabe:
        Path(args.sperre_ausgabe).write_text(
            _sperrzeile(sperre_des_monats(staende, _monat(jetzt))) + "\n", encoding="utf-8")
    unbekannt = unbekannte_staende(staende, _monat(jetzt))
    if unbekannt:
        # Schreibfehler-Marke (Audit Runde 2): der Verbrauch eines Laufs ist verloren.
        # Als Zahl geschrieben faellt der Monatsstand zu niedrig aus; deshalb keine Summe,
        # `waehlen` bleibt mit Budget lokal (fail-safe beim Geld).
        _warnung("Hosted-Stand unbekannt: " + "; ".join(unbekannt) +
                 " - keine Summe geschrieben (fail-safe beim Geld)")
        return 0
    laeufe = monats_laeufe(staende, _monat(jetzt))
    if not laeufe:
        # Kein Stand (erste Laeufe nach dem Landen): keine Datei schreiben, damit `waehlen` den
        # fehlenden Stand erkennt und beim gesetzten Budget lokal bleibt (fail-safe beim Geld).
        _warnung("kein Hosted-Stand fuer den laufenden Monat gefunden - Zaehlung beginnt bei 0")
        return 0
    summe = round(sum(laeufe.values()) * SATZ_USD_JE_MIN, 4)
    if args.ausgabe:
        try:
            Path(args.ausgabe).write_text(f"{summe}\n", encoding="utf-8", newline="\n")
        except OSError as exc:
            raise WegFehler(f"Ausgabe {args.ausgabe} nicht schreibbar: {exc}") from exc
    print(f"Hosted-Stand: {summe:.2f} $ (Rechnung) aus {len(laeufe)} Versuch(en)")
    return 0


def cmd_stand_sammeln(args: argparse.Namespace) -> int:
    jetzt = _jetzt(args.jetzt)
    monat = _monat(jetzt)
    staende, unlesbar = _stand_dateien(args.artefakte)
    if unlesbar:
        # K1: keine Teilsumme schreiben; der Sammel-Job wird ueber den Exit-Code rot
        # (und der Upload ohne Datei schlaegt fehl), statt einen zu kleinen Stand zu sichern.
        raise StandUnbekannt(
            "Stand unbekannt, kein Teilergebnis geschrieben: " + "; ".join(unlesbar))
    unbekannt = unbekannte_staende(staende, monat)
    if not staende:
        _warnung(f"Zaehlung beginnt jetzt; Nutzung vor {jetzt.date().isoformat()} nicht enthalten")
    jobs_daten = _als_objekt(_lies_datei(args.jobs))
    lauf = str(args.lauf or "").strip()
    versuche = versuchs_minuten(jobs_daten, lauf)
    neu_monate = versuchs_minuten_nach_monat(jobs_daten, lauf, jetzt)
    alle_monate = {monat} | set(neu_monate)
    for alt in staende:
        alle_monate.update(alt["monate"] if "monate" in alt else [alt["monat"]])
    monate = {m: monats_laeufe(staende, m, ohne=versuche) for m in sorted(alle_monate)}
    # Fassung 5: aktuelle Versuche in JEDEM Altmonat ersetzen, niemals Maximum.
    for m, werte in neu_monate.items():
        monate[m].update({k: float(v) for k, v in werte.items()})
    laeufe = monate[monat]
    neu = sum(versuche.values())
    stand = {
        "format": STAND_FORMAT,
        "monat": monat,
        "laeufe": {k: laeufe[k] for k in sorted(laeufe)},
        "monate": {m: dict(sorted(werte.items())) for m, werte in monate.items()},
        "satz_usd_je_min": SATZ_USD_JE_MIN,
        "art": STAND_ART,
    }
    neue_sperre = sperre_erkennen(jobs_daten, jetzt)
    marken_staende = list(staende)
    if neue_sperre is not None:
        marken_staende.append({"sperre": neue_sperre})
    sperre = sperre_des_monats(marken_staende, monat)
    if sperre is not None:
        stand["sperre"] = sperre
    if unbekannt:
        # Die Marke wandert in jeden neuen Stand des Monats: sonst fiele sie nach drei
        # Laeufen aus dem Ketten-Fenster und der zu niedrige Stand startete wieder hosted.
        stand["unbekannt"] = UNBEKANNT_TRENNER.join(unbekannt)
    try:
        Path(args.ausgabe).write_text(json.dumps(stand, ensure_ascii=False, indent=1) + "\n",
                                      encoding="utf-8", newline="\n")
    except OSError as exc:
        raise WegFehler(f"Stand {args.ausgabe} nicht schreibbar: {exc}") from exc
    zusatz = ""
    if unbekannt:
        zusatz = f" | Stand bleibt unbekannt ({'; '.join(unbekannt)})"
    print(f"Hosted-Stand {monat}: dieser Lauf (alle Versuche) {neu} min, "
          f"Monat {sum(laeufe.values()):.0f} min "
          f"({sum(laeufe.values()) * SATZ_USD_JE_MIN:.2f} $ Rechnung) -> {args.ausgabe}{zusatz}")
    return 0


def cmd_stand_unbekannt(args: argparse.Namespace) -> int:
    """Schreibt eine lesbare Marke 'Verbrauch unbekannt' an die Stand-Stelle.

    Der Sammel-Job ruft das auf, wenn der Stand dieses Laufs nicht gebildet werden kann
    (Jobs-API, Download, Zeitstempel, Schreiben). Ohne die Marke uebernaehme der naechste
    Vorlauf einen aelteren, lesbaren Stand und startete trotz zu niedriger Summe hosted
    (Audit Runde 2). Die Marke ist absichtlich lesbar (format 1), damit `stand-sammeln`
    sie weiterreichen kann; `stand-summe` wertet sie als unbekannt.
    """
    grund = (args.grund or "").strip().replace("\r", " ").replace("\n", " ")
    if not grund:
        raise WegFehler("--grund/KS_STAND_GRUND fehlt - unbekannter Stand nicht markierbar")
    marke = {
        "format": STAND_FORMAT,
        "monat": _monat(_jetzt(args.jetzt)),
        "laeufe": {},
        "unbekannt": grund,
        "satz_usd_je_min": SATZ_USD_JE_MIN,
        "art": STAND_ART,
    }
    try:
        Path(args.ausgabe).write_text(json.dumps(marke, ensure_ascii=False, indent=1) + "\n",
                                      encoding="utf-8", newline="\n")
    except OSError as exc:
        raise WegFehler(f"Stand {args.ausgabe} nicht schreibbar: {exc}") from exc
    print(f"Hosted-Stand als unbekannt markiert ({grund}) -> {args.ausgabe}")
    return 0


def _jetzt(roh: str | None) -> datetime:
    if not roh:
        return datetime.now(timezone.utc)
    try:
        wert = datetime.fromisoformat(roh)
    except ValueError as exc:
        raise WegFehler(f"--jetzt ist kein ISO-Zeitpunkt: {roh!r}") from exc
    return wert if wert.tzinfo else wert.replace(tzinfo=timezone.utc)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def buendel_lesen(ereignis: str, zweig: str, *, lauf=subprocess.run) -> tuple[int | None, str]:
    """Nur dokumentiertes `mergify ci queue-info`; keine Installation/PR-Text-Alternative."""
    if ereignis != "pull_request" or not zweig.startswith("mergify/merge-queue/"):
        return None, "kein Mergify-Pruefzweig (z. B. Dispatch)"
    try:
        p = lauf(["mergify", "ci", "queue-info"], capture_output=True, text=True,
                 encoding="utf-8", stdin=subprocess.DEVNULL)
        if p.returncode:
            return None, f"mergify ci queue-info Exit {p.returncode}: {p.stderr.strip()}"
        daten = json.loads(p.stdout)
        prs = daten["pull_requests"]
        if not isinstance(prs, list) or any(
                not isinstance(pr, dict) or not isinstance(pr["number"], int)
                or not isinstance(pr["scopes"], list) for pr in prs):
            raise ValueError("pull_requests muss Liste mit number/scopes sein")
        return len(prs), "mergify ci queue-info: len(pull_requests)"
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
        return None, f"Bündel nicht lesbar: {type(exc).__name__}: {exc}"


def cmd_befund(args: argparse.Namespace) -> int:
    e = os.environ
    last = last_bewerten(e.get("KS_LAST_ZUSTAND"), e.get("KS_LAST_PROZENT"), e.get("KS_LAST_GRUND"))
    # Eigene Pipeline: Weg/Wunsch/Teile sind Pflicht, kein Ersatzwert.
    if e["KS_AUTO_WUNSCH"] != last["auto_wunsch"]:
        raise WegFehler("Befund: Wunsch widerspricht Last")
    ereignis = e["GITHUB_EVENT_NAME"]
    zweig = e["KS_BEFUND_ZWEIG"]
    buendel, buendel_grund = buendel_lesen(ereignis, zweig)
    befund = dict(format=1, lauf=e["GITHUB_RUN_ID"], versuch=int(e["GITHUB_RUN_ATTEMPT"]),
                  ereignis=ereignis, zweig=zweig, schalter=e["KS_BEFUND_SCHALTER"],
                  weg=e["KS_WEG"], stand_fehler=e["KS_STAND_FEHLER"],
                  teile=int(e["KS_TEILE"]), teile_schwer=int(e["KS_TEILE_SCHWER"]),
                  buendel=buendel, buendel_grund=buendel_grund, **last)
    Path(args.ausgabe).write_text(json.dumps(befund, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Weg-Befund: {args.ausgabe}; Bündel {buendel}: {buendel_grund}")
    return 0

def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Testweg (lokal/GitHub) fuer den GitHub-Testlauf.")
    unter = parser.add_subparsers(dest="befehl", required=True)

    last = unter.add_parser("last-lesen", help="Last genau einmal lesen; unbekannt statt rot")
    last.add_argument("--prometheus-url")
    last.add_argument("--ausgabe", default=os.environ.get("GITHUB_OUTPUT"))
    last.add_argument("--zusammenfassung", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    last.set_defaults(func=cmd_last_lesen)

    befund = unter.add_parser("befund", help="Weg-/Last-Befund fuer die Zaehlung schreiben")
    befund.add_argument("--ausgabe", required=True)
    befund.set_defaults(func=cmd_befund)

    wahl = unter.add_parser("waehlen", help="Weg, Teile und Matrix bestimmen")
    wahl.add_argument("--variable", default=os.environ.get("KS_TEST_WEG", ""),
                      help="Repo-Variable (Vorgabe: KS_TEST_WEG)")
    wahl.add_argument("--eingabe", default=os.environ.get("KS_WEG_EINGABE", ""),
                      help="Dispatch-Eingang weg (Vorgabe: KS_WEG_EINGABE)")
    wahl.add_argument("--budget", default=os.environ.get("KS_HOSTED_BUDGET_USD", ""),
                      help="Budget in $ (Vorgabe: KS_HOSTED_BUDGET_USD)")
    wahl.add_argument("--stand", help="Datei mit der Monatssumme in $ (stand-summe)")
    wahl.add_argument("--stand-fehler", default=os.environ.get("KS_STAND_FEHLER", ""),
                      help="Grund, warum die Budget-Kette nicht lesbar war (Vorgabe: "
                           "KS_STAND_FEHLER; nie rot, github mit Budget wird lokal)")
    wahl.add_argument("--ausgabe", default=os.environ.get("GITHUB_OUTPUT"),
                      help="GITHUB_OUTPUT (Vorgabe: Umgebung)")
    wahl.add_argument("--zusammenfassung", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    wahl.set_defaults(func=cmd_waehlen)

    vortest = unter.add_parser("vortest-waehlen", help="Einzel-Job-Weg fuer den PR-Vortest")
    vortest.add_argument("--variable", default=os.environ.get("KS_TEST_WEG", ""))
    vortest.add_argument("--eingabe", default=os.environ.get("KS_WEG_EINGABE", ""))
    vortest.add_argument("--ausgabe", default=os.environ.get("GITHUB_OUTPUT"))
    vortest.add_argument("--zusammenfassung", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    vortest.set_defaults(func=cmd_vortest_waehlen)

    teile = unter.add_parser("teile-pruefen", help="Einzel-Jobs eines Laufs pruefen")
    teile.add_argument("--jobs", required=True, help="Jobs-API-Antwort (JSON-Datei)")
    teile.add_argument("--soll", required=True, help="erwartete Teilezahl")
    teile.add_argument("--weg", required=True, choices=("lokal", "github", "kombi"))
    teile.add_argument("--zusammenfassung", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    teile.set_defaults(func=cmd_teile_pruefen)

    summe = unter.add_parser("stand-summe", help="Monatssumme aus den Stand-Artefakten")
    summe.add_argument("--artefakte", required=True, help="Ordner mit geladenen Stand-JSON")
    summe.add_argument("--ausgabe", required=True, help="Ziel-Datei (Summe in $)")
    summe.add_argument("--jetzt", help="ISO-Zeitpunkt (Tests; Vorgabe: jetzt UTC)")
    summe.add_argument("--sperre-ausgabe", help="Sperr-Zeile; fehlende Datei bedeutet unbekannt")
    summe.set_defaults(func=cmd_stand_summe)

    probe = unter.add_parser("sperre-gegenprobe", help="Juengsten roten Lauf auf Ablehnung pruefen")
    probe.add_argument("--jobs", required=True)
    probe.add_argument("--ausgabe", required=True)
    probe.add_argument("--jetzt", help="ISO-Zeitpunkt (Tests; Vorgabe: jetzt UTC)")
    probe.set_defaults(func=cmd_sperre_gegenprobe)

    sammeln = unter.add_parser("stand-sammeln", help="Stand fortschreiben")
    sammeln.add_argument("--artefakte", required=True, help="Ordner mit geladenen Stand-JSON")
    sammeln.add_argument("--jobs", required=True, help="Jobs-API-Antwort dieses Laufs")
    sammeln.add_argument("--lauf", default=os.environ.get("GITHUB_RUN_ID", ""),
                         help="Lauf-Nummer (Vorgabe: GITHUB_RUN_ID oder run_id aus der Antwort)")
    sammeln.add_argument("--ausgabe", required=True, help="Ziel-Datei (neuer Stand, JSON)")
    sammeln.add_argument("--jetzt", help="ISO-Zeitpunkt (Tests; Vorgabe: jetzt UTC)")
    sammeln.set_defaults(func=cmd_stand_sammeln)

    marke = unter.add_parser("stand-unbekannt",
                             help="Verbrauch dieses Laufs als unbekannt in die Kette schreiben")
    marke.add_argument("--ausgabe", required=True, help="Ziel-Datei (Stand-Marke, JSON)")
    marke.add_argument("--grund", default=os.environ.get("KS_STAND_GRUND", ""),
                       help="Grund (Vorgabe: KS_STAND_GRUND; nie ein leeres CLI-Argument, "
                            "Windows PowerShell 5.1)")
    marke.add_argument("--jetzt", help="ISO-Zeitpunkt (Tests; Vorgabe: jetzt UTC)")
    marke.set_defaults(func=cmd_stand_unbekannt)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except StandUnbekannt as exc:
        _log(f"::error::Hosted-Stand unbekannt: {exc}")
        return 1
    except (WegFehler, OSError) as exc:
        _log(f"FEHLER Testweg: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
