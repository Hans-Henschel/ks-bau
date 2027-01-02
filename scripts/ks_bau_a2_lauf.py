#!/usr/bin/env python3
"""A2-Messlauf (W-KSBAU-6 B′7.3, Plan E7-5/E7-6): die feste Menge, die der Workflow unter `strace` laufen laesst.

notwendigkeit: muss (Abnahme A2 des Hauptplans). Dieses Skript ist Produkt (wird nach `kalter-stern` uebernommen),
der Workflow `.github/workflows/ks-bau-a2-messung.yml` ist Haus-eigen.

Unterbefehle:
  koeder                      gibt einen Koeder-Pfad `/ks-koeder-werkstatt-<Zufall>` aus
  lauf --job mess|koeder ...  startet die feste Menge (siehe unten), nacheinander, ohne Zeitgrenze
  zugriff --pfad P            greift einmal lesend auf P zu (die Positiv-Kontrolle laeuft es unter `strace`)
  kontrolle --protokoll P --koeder K   bewertet das Protokoll der Positiv-Kontrolle: genau `Treffer: 1`, sonst Exit 2
  nachweis --protokoll P --klon K      verlangt je Hook-Aufruf den Start seines Python-Kerns im Protokoll, sonst Exit 2
  einlass-vorab                        CPU + Vorgriff gegen Schwelle (Konstanten von startkoordination), Exit 2 = Einlass wuerde warten
  zaehler-stand --klon K [--liste]     Zaehler-Liste (Arten C3, C23, C24, C5, SH, HOOK; nur Produkt-Dateien) gegen
                                       config/ks_bau_zaehler_stand.txt + _offen.txt: 0 gleich, 1 Abweichung, 2 Dateifehler

Feste Menge (E7-6; die Hook-Aufrufe werden aus `.claude/settings.json` erzeugt, nie abgetippt):
  mess   `ks_bau_lauf_messung.py messen` (alle Proben), jeder konfigurierte Hook-Aufruf mit seinen Argumenten und
         einer Ereignis-Eingabe, `git status`, `git log -1`, die drei kleinen Tests der Messlatte, `papier_check.py`
         gegen den Beispiel-Ordner. TMPDIR/TEMP/TMP und `pytest --basetemp` liegen unter `<Beispiel>/lauf-tmp`
         (schon erlaubter Praefix; Tests legen Temp-Baeume mit Muster-Namen an).
  koeder `ks_bau_lauf_messung.py zaehler`, jeder Hook-Aufruf, `git`. Keine `--help`-Proben, keine Tests: sie
         starten Skripte, die beim Import den Papier-Ort lesen (Plan E7-6); KS_MAIN_ROOT und KS_PAPIER_ROOT zeigen
         auf den Koeder, der nie erlaubt ist.

  beispiel --quelle Q --ziel Z   legt die Probe-Papiere (`*.md` aus Q) als aktive Papiere unter dem Papier-Ort von Z ab

Exit-Codes von `lauf` (Plan E7-6: „Exit != 0 eines Hook-Skripts ist kein Treffer, aber ein Befund, nie gruen durch
Weglassen“; Plan B′7.4: „`messen` ohne roten Befund“ gehoert zu „A2 gruen“):
  0 alle Proben Exit 0 · 1 mindestens eine Probe (auch ein Hook) mit Exit != 0, das ist ein Befund ·
  2 nicht messbar: semgrep fehlt, Argumente, 0 Probe-Papiere, oder eine Probe lief nicht (Exit 126/127, negativ,
  nicht startbar, bei einem Hook auch: Traceback oder Durchlass-Meldung der Huelle in der Ausgabe). Alle Proben laufen
  trotzdem zu Ende; das Ergebnis-JSON wird nach den Proben immer geschrieben. Rangfolge: 2 vor 1 vor 0.

Erwarteter Exit (`erwartet` je Probe): Vorgabe 0; verglichen wird exakt (`ERWARTETER_EXIT_AUSNAHMEN`). Einzige Ausnahme:
`popup_block.sh` lehnt `RemoteTrigger` absichtlich mit Exit 2 ab (Hans 2026-12-29, H9); ein
durchgewinkter RemoteTrigger (Exit 0) ist ein Befund, ebenso jeder andere Exit. H8 meldet Pop-ups nur.

Abstuerze hinter den Huellen: viele Shell-Huellen enden bei Python-Fehlern mit 0. Seit #5640 melden
`einordnung_waechter.sh`, `stash_block.sh` und `mainfolder_protect_block.sh` ihren Ausfall laut auf stdout-JSON,
seit W13-B3 auch `popup_block.sh` (HF18),
auch bei einer Ausfall-Sperre (` ausgefallen: `). Der Messlauf nimmt Standardausgabe und Fehlerausgabe jedes Hooks
auf, reicht sie weiter und wertet `ABSTURZ_MARKEN` als „nicht gelaufen“ (Exit 2).
Huellen mit verworfenem stderr (R4-Fund, Plan E7-6): `einordnung_waechter.sh` und `ruhig_marke.sh` verwerfen stderr
ihres Python-Kerns selbst (`2>/dev/null`) und enden mit 0; ein Traceback des Kerns kommt dort nicht an. Fuer jede solche Huelle
(erkannt am Huellen-Text: Zeile mit `"$PYBIN"` und `2>/dev/null`, Kern aus der `SCRIPT=`-Zeile, `huellen_mit_verworfenem_stderr`)
bekommt die feste Menge zusaetzlich eine Probe `kern-NN-<Ereignis>`, die den Python-Kern direkt mit derselben Eingabe
startet; sein Exit und sein Traceback zaehlen wie bei jedem Hook.
Beide Kerne fangen eigene Fehler ab: `ruhig_marke.py` endet mit 0 und schreibt `ruhig_marke: ...` auf stderr
(zaehlt als Absturz-Marke, `KS_RUHIG_DIR` zeigt auf `<Ablage>/ruhig`); `einordnung_waechter.py` versucht eine Zeile
`absturz` an `KS_EINORDNUNG_WAECHTER_PROTOKOLL` anzuhaengen und endet seit #5640 mit 4 statt 0 (Wurzel-Importfehler:
weiter 3). Exit 4 der direkten Einordnungs-Kern-Probe ergibt auch ohne Protokollzeile „nicht gelaufen“.
Das Protokoll ist im Messlauf eine eigene Datei unter `lauf-tmp/hook-ablage` (schon erlaubter Praefix, vor dem Lauf
geleert); eine neue Zeile `absturz` nach einer Hook-Probe ergibt ebenfalls „nicht gelaufen“.
Huellen mit stummem Durchlass (`nachzug_melder.sh`, `wieder_melder.sh`, `selbstanklage_waechter.sh`;
sie enden bei fehlendem Skript oder Python still mit 0; `popup_block.sh` meldet seit W13-B3 laut) meldet der
Messlauf selbst nicht. Dafuer gibt es den positiven Nachweis (Plan E7-6: „jeden in `.claude/settings.json` konfigurierten
Hook-Aufruf“): `nachweis --protokoll <strace> --klon <Klon>` bildet aus den Einstellungen und dem Huellen-Text je
Hook-Aufruf den Python-Kern (auch ausserhalb von `scripts/hooks/`, z. B. `scripts/nachzug.py`) und verlangt je Aufruf einen
gelungenen `execve` (`= 0`) mit diesem Kern als vollstaendigem Argument unter dem Klon im Protokoll, und zwar mit genau
den Argumenten, die die Huelle bei der konfigurierten Zeile an den Kern weitergibt (`kern_args_der_huelle`, aus
Einstellungen und Huellen-Text; die direkten Kern-Proben `kern-NN-...` ohne Argumente). Ein fremder Start desselben
Kerns mit anderen Argumenten (z. B. `nachzug.py --help` der Messlatte) ersetzt keinen Hook-Aufruf. Geteilte
`strace -f`-Zeilen (`<unfinished ...>` / `<... execve resumed>`) werden je Prozess-Nummer zusammengefuegt
(`zeilen_zusammenfuegen`). Mehrere Aufrufe desselben Kerns mit denselben Argumenten brauchen entsprechend viele
Starts, und die direkten Kern-Proben zaehlen mit (sie starten den Kern ebenfalls), ersetzen den Huellen-Aufruf
also nie. Fehlt ein Start: Name nennen, Exit 2 („nicht messbar“).
Huelle ohne erkennbaren Kern: lauter Fehler, Exit 2. Gekuerzte `execve`-Argumente (`...`) gelten als nicht belegt; der
Workflow setzt dafuer `strace -s 4096`.
GRENZE (bleibt): der Nachweis belegt den START des Kerns, nicht sein Ende; stuerzt ein Kern hinter einer stummen Huelle
nach dem Start ab, bleibt das ohne Spur (nur die zwei Huellen mit verworfenem stderr haben eine direkte Kern-Probe);
`einordnung_waechter.sh` meldet seit #5640 den Ausfall auf stdout und protokolliert ihn zusaetzlich in einer Datei.

Messlatte (Art `messlatte`): Exit 1 ist ihr roter Befund; Exit 2 oder 3 heisst „nicht messbar“ (Plan B′7.4: „und das
Ergebnis Exit 2, nie gruen“) und ergibt hier „nicht gelaufen“, Gesamt-Exit 2.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import ks_bau_strace_auswertung as auswertung
from start_hilfe import verborgen_kwargs

# Wert: 1.190.0 | Quelle: PyPI-Seite https://pypi.org/pypi/semgrep/json, `info.version` = neueste Version, Dateien
# hochgeladen 2026-12-17, `requires_python` >=3.10, abgerufen 2026-12-21 | Folge: die Messlatte
# (`ks_bau_lauf_messung.py zaehler`, Art `file_wurzel_als_papier_ort`) laeuft mit dieser Version; ob sie dieselben
# Befunde meldet wie eine lokale Version, ist UNGEMESSEN (lokal ist kein semgrep installiert, `pip list` 2026-12-18;
# Messweg: erster Hosted-Lauf B′7.4). Eine andere installierte Version bricht den Lauf ab (kein stilles Weiterlaufen).
SEMGREP_VERSION = "1.190.0"
KOEDER_PRAEFIX = "/ks-koeder-werkstatt-"
JOBS = ("mess", "koeder")
# Wert: 126, 127 | Quelle: POSIX-Shell-Vertrag (126 = gefunden, nicht ausfuehrbar; 127 = nicht gefunden) | Folge: die
# Probe lief nicht, Gesamt-Exit 2 (nicht messbar); ein negativer Exit (Signal) und ein Startfehler zaehlen ebenso.
NICHT_GELAUFEN_EXIT = (126, 127)
# Wert: 2, 3 | Quelle: `ks_bau_lauf_messung.py` (Exit 1 = roter Befund, 2 = nicht_messbar, 3 = Selbsttest der Probe
# gescheitert; Kopf dort) und Plan B′7.4 („Exit 2 = nicht messbar“) | Folge: die Messlatte mit Exit 2 oder 3 lief nicht
# (Gesamt-Exit 2); Exit 1 bleibt ein Befund (Gesamt-Exit 1).
MESSLATTE_NICHT_MESSBAR_EXIT = (2, 3)
# Wert: je Hook-Skript ein erwarteter Exit != 0 | Quelle: `popup_block.sh` reicht Exit 2 des Pruefkerns durch, wenn der
# Werkzeug-Name RemoteTrigger ist (Hans 2026-12-29 H9; H8-Pop-ups melden nur). RemoteTrigger -> 2, Bash -> 0. Die uebrigen PreToolUse-Gruppen (Hauptordner-Sperre, Stash-Sperre, Uebergabe-Waechter, Einordnung,
# Absender-Vormerker, Helfer-Erinnerung, Melder) lassen die Beispiel-Eingabe durch: Exit 0 | Folge: nur dieser Hook
# bekommt `erwartet` 2; jede Abweichung (auch ein durchgewinkter RemoteTrigger mit 0) ist ein Befund.
ERWARTETER_EXIT_AUSNAHMEN = {"popup_block.sh": (2, "lehnt RemoteTrigger absichtlich ab")}
# Ausgabe-Stuecke, an denen ein Hook-Absturz hinter der Huelle erkannt wird (Huelle endet mit 0): Python-Traceback und
# die Durchlass-Meldungen der Huellen (helferstart_erinnerung.sh: Pruefkern/Python fehlt; uebergabe_waechter.sh und
# absender_vormerker.sh: Pruefung nicht gestartet).
# `ruhig_marke: ` ist die Fehlerzeile von `ruhig_marke.py` (`_hinweis`; der Kern faengt eigene Fehler ab und endet mit 0);
# `vormerkung_fehler: ` die von `absender_vormerker.py` (`_fehler`; Total-Guard, Exit 0, „weckt wie bisher“): ohne `cwd`
# in der Eingabe fiele dieser Hook still durch (gemessen 2026-12-21: `daten['cwd']` wirft KeyError -> diese Zeile).
# `interner Fehler ` (U3 a5) ist die Fehlerzeile von `helferstart_erinnerung.py` (`interner Fehler <Typ>: ... - Durchlass`,
# Systemgrenze, Exit 0). `Einlass/Warten: ` ist KEINE bloesse Marke: die Diagnose traegt auch die Wartezeile
# `[startkoordination] wartet auf Einlass ...`; reines Warten ist kein Absturz (`einlass_warten`), ein Absturz ist eine Zeile
# mit Ausnahmetyp (`EINLASS_AUSNAHME`).
# `disziplin_melder: Ausfall` ist die Fehlerzeile von `disziplin_melder.py` (Exit 0, `{}`): ohne Marke bliebe ein
# Lauf gruen, in dem keine Regel ankam.
ABSTURZ_MARKEN = ("Traceback (most recent call last)", "Pruefkern nicht gefunden", "kein Python gefunden",
                  "Pruefung nicht gestartet", "Hook nicht gestartet", "ruhig_marke: ", "vormerkung_fehler: ",
                  "interner Fehler ", " ausgefallen: ", "disziplin_melder: Ausfall")
EINLASS_DIAGNOSE = "Einlass/Warten: "
EINLASS_AUSNAHME = re.compile(r"\b\w*(?:Error|Exception): ")
# Ablage der zwei stummen Kerne im Messlauf (Unterordner von `lauf-tmp`, schon erlaubter Praefix): Marken von
# `ruhig_marke.py` (KS_RUHIG_DIR) und Absturz-Protokoll von `einordnung_waechter.py` (KS_EINORDNUNG_WAECHTER_PROTOKOLL).
HOOK_ABLAGE = "hook-ablage"
WAECHTER_PROTOKOLL = "einordnung_waechter_protokoll.jsonl"
# Arten, deren Standard- und Fehlerausgabe aufgenommen und auf Absturz-Marken geprueft werden: der Hook ueber seine Huelle
# und der Python-Kern einer Huelle, die stderr verwirft, direkt.
HOOK_ARTEN = ("hook", "hook_kern")
# Gleichschritt mit `ks_bau_lauf_messung.SMALL_TESTS` (Test T7-18 prueft es); hier nicht importiert, damit das Skript
# nur die Standardbibliothek und den Auswerter braucht.
PYTEST_AUSWAHL = ("tests/test_ks_paths.py", "tests/test_doc_paths.py", "tests/test_cli_adapter_envelope.py")
# Beispiel-Eingaben je Hook-Ereignisart (E7-6). Eine Art ohne Eintrag ist ein lauter Fehler, nie ein Weglassen.
_BASIS_EINGABE = {"session_id": "a2-messlauf"}
EREIGNIS_EINGABE = {
    "PreToolUse": {"tool_name": "Bash", "tool_input": {"command": "git status"}},
    # `background_tasks` traegt jedes echte Stop-Ereignis; `ruhig_marke.py` meldet ohne die Liste „keine Marke“.
    "Stop": {"stop_hook_active": False, "background_tasks": []},
    "SessionStart": {"source": "startup"},
    "SubagentStart": {"agent_id": "a2-helfer", "agent_type": "general-purpose"},
    "UserPromptSubmit": {"prompt": "Beispiel-Eingabe fuer den Messlauf"},
    "Notification": {"message": "Beispiel-Hinweis fuer den Messlauf"},
}
# Werkzeug je Matcher-Wort der PreToolUse-Gruppen, damit die Eingabe zur Gruppe passt.
_WERKZEUG_EINGABE = {
    "Bash": {"command": "git status"},
    "PowerShell": {"command": "git status"},
    "Edit": {"file_path": "messlauf-beispiel.txt", "old_string": "a", "new_string": "b"},
    "Write": {"file_path": "messlauf-beispiel.txt", "content": "a"},
    "MultiEdit": {"file_path": "messlauf-beispiel.txt", "edits": []},
    # U3 a4: Modell und Begruendungszeile, damit `helferstart_erinnerung.pruefe` (None, None) liefert und der Hook bis
    # `einlass_helfer` laeuft (am Export gemessen); ohne `model` weist er mit `deny` ab und der Einlass bleibt ungemessen.
    "Agent": {"description": "Messlauf", "subagent_type": "general-purpose", "model": "haiku",
              "prompt": "Weg: nativ, weil Messlauf · Auftrag: lesen · Modell: haiku"},
}


def koeder_pfad(zufall=None):
    """Koeder-Pfad `/ks-koeder-werkstatt-<Zufall>`: ein Ort, den nichts im Lauf je anfassen darf."""
    return KOEDER_PRAEFIX + (zufall if zufall is not None else secrets.token_hex(4))


def lauf_tmp(beispiel):
    """Temp-Wurzel des Mess-Jobs unter dem Beispiel-Ordner (schon erlaubter Praefix, keine neue Erlaubnis)."""
    return str(beispiel).rstrip("/\\") + "/lauf-tmp"


def _pruefe_job(job, beispiel, koeder):
    if job not in JOBS:
        raise ValueError("job muss mess oder koeder sein: %r" % (job,))
    if job == "mess" and not beispiel:
        raise ValueError("der Mess-Job braucht den Beispiel-Ordner")
    if job == "koeder" and not (koeder and koeder.startswith(KOEDER_PRAEFIX)):
        raise ValueError("der Koeder-Job braucht einen Koeder-Pfad %s<Zufall>" % KOEDER_PRAEFIX)


def hook_ablage(job, klon, beispiel=None):
    """Ordner fuer die Spuren der zwei stummen Kerne: unter dem Beispiel-Ordner (Mess-Job) bzw. dem Klon (Koeder-Job),
    beide sind in `erlaubt_praefixe` erlaubt, der Koeder nie."""
    return lauf_tmp(beispiel if job == "mess" else klon) + "/" + HOOK_ABLAGE


def waechter_protokoll(job, klon, beispiel=None):
    """Datei, auf die `KS_EINORDNUNG_WAECHTER_PROTOKOLL` im Messlauf zeigt (eine Zeile `absturz` = Kern abgestuerzt)."""
    return hook_ablage(job, klon, beispiel) + "/" + WAECHTER_PROTOKOLL


def umgebung(job, klon, beispiel=None, koeder=None):
    """Zusatz-Einstellungen des Jobs; Wert None = aus der geerbten Umgebung entfernen."""
    _pruefe_job(job, beispiel, koeder)
    # U3 a7: ohne `KS_START_DIR` legt `startkoordination.ordner()` auf Linux `C:\ProgramData/ks_startkoordination`
    # relativ zum `cwd` an; hier liegt der Zustand unter der Hook-Ablage (erlaubter Praefix, nie unter dem Koeder).
    ablage = {"GITHUB_STEP_SUMMARY": None,  # E7-30: kein geerbtes GitHub-Schreibziel der Proben
              "KS_RUHIG_DIR": hook_ablage(job, klon, beispiel) + "/ruhig",
              "KS_EINORDNUNG_WAECHTER_PROTOKOLL": waechter_protokoll(job, klon, beispiel),
              "KS_START_DIR": hook_ablage(job, klon, beispiel) + "/start",
              # <Ort> der Orts-Liste liegt unter der Hook-Ablage (erlaubter Praefix, nie am echten Ort)
              "KS_SYSTEM_ORT": hook_ablage(job, klon, beispiel) + "/system-ort"}
    if job == "koeder":
        return {"CLAUDE_PROJECT_DIR": klon, "KS_MAIN_ROOT": koeder, "KS_PAPIER_ROOT": koeder, **ablage}
    temp = lauf_tmp(beispiel)
    return {"CLAUDE_PROJECT_DIR": klon, "KS_PAPIER_ROOT": beispiel, "KS_MAIN_ROOT": None,
            "TMPDIR": temp, "TEMP": temp, "TMP": temp, **ablage}


def absturz_zeilen(protokoll):
    """Zahl der Zeilen `absturz` im Protokoll des Einordnungs-Waechters (JSON-Zeile mit `urteil: absturz`; auch die
    Huelle schreibt sie bei Python-Fehlern); fehlt die Datei, 0."""
    try:
        zeilen = Path(protokoll).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return 0
    zahl = 0
    for zeile in zeilen:
        try:
            urteil = json.loads(zeile).get("urteil")
        except (ValueError, AttributeError):
            urteil = "absturz" if '"absturz"' in zeile else None
        zahl += urteil == "absturz"
    return zahl


def erlaubt_praefixe(job, klon, beispiel=None):
    """`--erlaubt` des Auswerters. Der Koeder steht nie darin."""
    if job not in JOBS:
        raise ValueError("job muss mess oder koeder sein: %r" % (job,))
    return [klon] + ([beispiel] if job == "mess" else [])


def _pre_tool_eingabe(matcher):
    """Werkzeug-Name und -Eingabe einer PreToolUse-Gruppe: das erste benannte Werkzeug des Matchers, sonst Bash."""
    # H9 im Popup-Matcher gezielt treiben, statt den nun nur gemeldeten H8-Namen.
    if matcher and "RemoteTrigger" in matcher.split("|"):
        return "RemoteTrigger", {}
    for wort in (matcher or "").split("|"):
        if wort in _WERKZEUG_EINGABE:
            return wort, _WERKZEUG_EINGABE[wort]
    if matcher and matcher.replace("|", "").isalnum():
        return matcher.split("|")[0], {}
    return "Bash", _WERKZEUG_EINGABE["Bash"]


def erwarteter_exit(befehl):
    """Erwarteter Exit eines Hook-Befehls: Vorgabe 0, benannte Ausnahme aus `ERWARTETER_EXIT_AUSNAHMEN`."""
    for skript, (code, _grund) in ERWARTETER_EXIT_AUSNAHMEN.items():
        if "/" + skript in befehl:
            return code
    return 0


def absturz_marke(ausgabe):
    """Erste Absturz-Marke in der Ausgabe eines Hooks, sonst None. Eine Diagnose `Einlass/Warten: ...` zaehlt nur mit
    Ausnahmetyp (`<Name>Error: `, `<Name>Exception: `); reines Warten ist kein Absturz (U3 a5)."""
    ausgabe = ausgabe or ""
    marke = next((m for m in ABSTURZ_MARKEN if m in ausgabe), None)
    if marke is not None:
        return marke
    for zeile in ausgabe.splitlines():
        if EINLASS_DIAGNOSE in zeile and EINLASS_AUSNAHME.search(zeile.split(EINLASS_DIAGNOSE, 1)[1]):
            return EINLASS_DIAGNOSE + "<Ausnahme>"
    return None


def einlass_warten(ausgabe):
    """Text der Diagnose `Einlass/Warten: ...`, wenn der Einlass gewartet hat (Wartezeile `wartet auf Einlass`), sonst
    None. Wartezeit ist kein Absturz; sie steht im Ergebnis (U3 a5, Beispiel 3)."""
    for zeile in (ausgabe or "").splitlines():
        if EINLASS_DIAGNOSE in zeile and "wartet auf Einlass" in zeile:
            return zeile.split(EINLASS_DIAGNOSE, 1)[1].strip()
    return None


def einlass_vorab(cpu_leser=None, oeffner=None):
    """(Exit, Text): Vorpruefung des Einlasses vor `strace` (U3 a8). `startkoordination.entscheiden()` laesst den Helfer
    (Rang 2) erst ein, wenn Messwert + Vorgriff < Schwelle; ein unbekannter Messwert wartet, es gibt keine Frist. Hier
    wird dieselbe Rechnung vorab gezeigt (Schwelle, Kerne und Vorgriff aus dem Modul, keine abgetippte Zahl); reicht die
    Summe an die Schwelle oder fehlt der Messwert, ist der Lauf nicht messbar (Exit 2) statt unsichtbar im Einlass zu haengen.
    `KS_START_KOORDINATION=aus` wird nie gesetzt (die Messung soll den echten Weg messen)."""
    try:                                         # Sammel-Nachbesserung 5 (gc-9b9939b34f55-r0-s1-v0-7): fehlt `psutil`, scheitert schon der Import
        import lastsicht
        import startkoordination as sk
        befund = lastsicht.host_cpu_lesen(cpu_leser=cpu_leser, oeffner=oeffner)
    except Exception as exc:                     # Systemgrenze: laut, nie gruen
        return 2, "nicht messbar: CPU-Lesung gescheitert: %s: %s" % (type(exc).__name__, exc)
    messwert, schwelle = befund.get("prozent"), sk.SCHWELLE
    vorgriff, kerne = sk.VORGRIFF_JE_STELLE["helfer"], sk.KERNE_GESAMT
    if schwelle is None:
        return 0, "Einlass ohne Schwelle (Beobachtung), kein Warten; CPU %s %%, Kerne %d" % (messwert, kerne)
    if messwert is None:
        return 2, "nicht messbar: CPU-Messwert fehlt (%s; %s): der Einlass wuerde warten (Grund grenze)" % (
            befund.get("grund_psutil") or "psutil ohne Wert", befund.get("grund_prometheus") or "Prometheus ohne Wert")
    text = "CPU %.1f %% + Vorgriff %.1f %% gegen Schwelle %.1f (Kerne %d)" % (messwert, vorgriff, schwelle, kerne)
    if messwert + vorgriff >= schwelle:
        return 2, "nicht messbar: " + text + ": der Einlass wuerde warten"
    return 0, text


SEMGREP_ART = "file_wurzel_als_papier_ort"   # Wert: Stand 0 | Quelle: Plan B′7.3b (d) (5), Messlatte `zaehle()` | Folge: jeder Treffer rot


def messen_bewerten(ergebnis, art="messen", rc=None):
    """(Exit, Text, Zahlen je Art): bewertet das Ergebnis von `messen` (Mess-Job) oder `zaehler` (`art="zaehler"`, Koeder-Job);
    `ergebnis` ist die Ergebnis-Datei oder ihr Inhalt (U3 a9, Router-Entscheid E7-13). Dynamisch Exit 1 -> 1 (Befund);
    statisch Exit 0 -> 0; statisch Exit 1 nur dann 0 (offene Grenze), wenn keine Art `nicht_messbar` ist und
    `nicht_messbar_gruende` leer bleibt (`zaehle()` ordnet Rot vor `nicht messbar`); alles andere, auch eine fehlende oder
    unlesbare Datei und ein Prozess-Exit, der nicht zum Ergebnis passt: 2 (nicht messbar, nie gruen)."""
    if isinstance(ergebnis, (str, Path)):
        try:
            daten = json.loads(Path(ergebnis).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return 2, "nicht messbar: Ergebnis %s nicht lesbar: %s" % (art, exc), {}
    else:
        daten = ergebnis
    if not isinstance(daten, dict):
        return 2, "nicht messbar: Ergebnis %s ist kein Objekt" % art, {}
    statisch = daten if art == "zaehler" else daten.get("statisch")
    dynamisch = None if art == "zaehler" else daten.get("dynamisch")
    if not isinstance(statisch, dict) or (art != "zaehler" and not isinstance(dynamisch, dict)):
        return 2, "nicht messbar: Ergebnis %s ohne statischen/dynamischen Teil" % art, {}
    if rc is not None and daten.get("exit_code") != rc:
        return 2, "nicht messbar: Prozess-Exit %s passt nicht zum Ergebnis (exit_code %r)" % (rc, daten.get("exit_code")), {}
    arten = {**(statisch.get("rote_arten") or {}), **(statisch.get("information") or {})}
    zahlen = {n: {k: a.get(k) for k in ("status", "dateien", "treffer")} for n, a in arten.items() if isinstance(a, dict)}
    dyn = dynamisch.get("exit_code") if dynamisch is not None else 0
    if dyn == 1:
        return 1, "Befund: dynamische Probe rot (Exit 1)", zahlen
    # Sammel-Nachbesserung 4 (cr-3): die semgrep-Art steht nicht in der Zaehler-Stand-Liste (Stand 0, Plan (d) (5)); jeder Treffer ist
    # ein Befund (Exit 1) mit Art und Datei, nie eine offene Grenze. Fehlt semgrep, steht die Art als `nicht_messbar` im Ergebnis
    # (Exit 2 unten).
    sg = arten.get(SEMGREP_ART)
    if isinstance(sg, dict) and sg.get("status") == "treffer" and (sg.get("treffer") or 0) > 0:
        dateien = sorted(sg.get("je_datei") or {}) or ["(Datei nicht genannt)"]
        return 1, "Befund: Art %s Stand 0, %s Treffer in %s" % (SEMGREP_ART, sg["treffer"], ", ".join(dateien)), zahlen
    if dyn != 0:
        return 2, "nicht messbar: dynamische Probe Exit %r" % (dyn,), zahlen
    statisch_exit = statisch.get("exit_code")
    if statisch_exit == 0:
        offen0 = sorted(n for n, a in zahlen.items() if a["status"] == "nicht_messbar")
        gruende0 = statisch.get("nicht_messbar_gruende")
        if offen0 or gruende0:
            return 2, "nicht messbar: Zaehler gruen gemeldet, aber nicht jede Art gemessen (%s; Gruende %s)" % (
                ", ".join(offen0) or "keine Art", json.dumps(gruende0, ensure_ascii=True, sort_keys=True)), zahlen
        return 0, "Zaehler gruen: " + json.dumps(zahlen, ensure_ascii=True, sort_keys=True), zahlen
    if statisch_exit == 1:
        offen = sorted(n for n, a in zahlen.items() if a["status"] == "nicht_messbar")
        gruende = statisch.get("nicht_messbar_gruende")
        if offen or gruende:
            return 2, "nicht messbar: Zaehler rot, aber nicht jede Art gemessen (%s; Gruende %s)" % (
                ", ".join(offen) or "keine Art", json.dumps(gruende, ensure_ascii=True, sort_keys=True)), zahlen
        je_art = "; ".join("%s: %s Dateien, %s Treffer" % (n, a["dateien"], a["treffer"]) for n, a in sorted(zahlen.items()))
        return 0, "offene Grenze (Zaehler rot, alle Arten gemessen): " + je_art, zahlen
    return 2, "nicht messbar: Zaehler Exit %r" % (statisch_exit,), zahlen


def huellen_mit_verworfenem_stderr(hooks_ordner):
    """{Huellen-Name: Name des Python-Kerns} fuer jede `*.sh` im Ordner, die den Kern mit `2>/dev/null` startet.
    Ermittelt aus dem Huellen-Text, nie abgetippt: eine Zeile mit `"$PYBIN"` und `2>/dev/null`; der Kern steht in der
    `SCRIPT=`-Zeile. Eine solche Huelle ohne erkennbaren Kern ist ein lauter Fehler (ValueError), nie ein Weglassen."""
    gefunden = {}
    for huelle in sorted(Path(hooks_ordner).glob("*.sh")):
        zeilen = [z for z in huelle.read_text(encoding="utf-8", errors="replace").splitlines()
                  if not z.lstrip().startswith("#")]
        if not any('"$PYBIN"' in z and "2>/dev/null" in z for z in zeilen):
            continue
        kerne = [m[1] for z in zeilen for m in [re.match(r'\s*SCRIPT="[^"]*/([\w.-]+\.py)"', z)] if m]
        if len(kerne) != 1:
            raise ValueError("Huelle %s verwirft stderr, ihr Python-Kern ist nicht eindeutig erkennbar: %r"
                             % (huelle.name, kerne))
        gefunden[huelle.name] = kerne[0]
    return gefunden


def hook_aufrufe(settings_pfad, klon=None):
    """Jeder in der Einstellungs-Datei konfigurierte Hook-Aufruf -> [{ereignis, matcher, befehl, eingabe}].
    `befehl` ist der Befehl wie konfiguriert (mit Argumenten, `$CLAUDE_PROJECT_DIR` bleibt stehen);
    `eingabe` die Ereignis-Eingabe als JSON-Text, mit `cwd` = `klon` (Vorgabe: der Baum der Einstellungs-Datei): jeder
    echte Hook-Aufruf traegt `cwd`, und `absender_vormerker.py`/`uebergabe_waechter.py` lesen es als Pflichtfeld.
    Erzeugt aus der Datei, nie abgetippt."""
    daten = json.loads(Path(settings_pfad).read_text(encoding="utf-8"))
    arbeitsordner = str(klon if klon is not None else Path(settings_pfad).parent.parent)
    aufrufe = []
    for ereignis, gruppen in daten.get("hooks", {}).items():
        if ereignis not in EREIGNIS_EINGABE:
            raise ValueError("keine Beispiel-Eingabe fuer die Hook-Art %s: ergaenzen, nie weglassen" % ereignis)
        for gruppe in gruppen:
            for hook in gruppe.get("hooks", []):
                if hook.get("type") != "command":
                    raise ValueError("Hook-Typ %r in %s nicht abgedeckt" % (hook.get("type"), ereignis))
                eingabe = dict(_BASIS_EINGABE, hook_event_name=ereignis, cwd=arbeitsordner, **EREIGNIS_EINGABE[ereignis])
                if ereignis == "PreToolUse":
                    eingabe["tool_name"], eingabe["tool_input"] = _pre_tool_eingabe(gruppe.get("matcher"))
                aufrufe.append({"ereignis": ereignis, "matcher": gruppe.get("matcher"),
                                "befehl": hook["command"], "eingabe": json.dumps(eingabe, ensure_ascii=True)})
    return aufrufe


def proben(job, klon, beispiel=None, koeder=None, python=None, settings=None):
    """Die feste Menge des Jobs, in Lauf-Reihenfolge: [{name, art, argv, cwd, eingabe, ereignis}].
    Die Hook-Aufrufe stammen aus `settings` (Vorgabe: `.claude/settings.json` im Klon)."""
    _pruefe_job(job, beispiel, koeder)
    python = python or sys.executable
    skripte = str(Path(klon) / "scripts")

    def probe_bilden(name, art, argv, **mehr):
        return dict({"name": name, "art": art, "argv": argv, "cwd": klon, "eingabe": None, "ereignis": None,
                     "erwartet": 0}, **mehr)

    messlatte = str(Path(skripte) / "ks_bau_lauf_messung.py")
    # U3 a9: die Messlatte legt ihr Ergebnis in die Hook-Ablage (erlaubter Praefix); `lauf` bewertet es selbst.
    datei = hook_ablage(job, klon, beispiel) + "/messlatte-ergebnis.json"
    liste = [probe_bilden("messen", "messlatte", [python, messlatte, "messen", "--repo-root", klon, "--result-file", datei],
                          ergebnis_datei=datei) if job == "mess"
             else probe_bilden("zaehler", "messlatte", [python, messlatte, "zaehler", "--wurzel", klon, "--result-file", datei],
                               ergebnis_datei=datei)]
    if job == "mess":
        # Eigene erste Probe im selben strace-/Runner-Protokoll wie messen.
        # Kein ungemessener Vorschritt; nur die drei ignorierten Erzeugnisse.
        erzeugen = "import regeln_index; regeln_index.stelle_erzeugnisse_bereit()"
        argv = [python, "-c", "import sys; sys.path.insert(0, %r); %s" % (skripte, erzeugen)]
        liste.insert(0, probe_bilden("erzeugnisse", "erzeugnisse", argv))
    settings = Path(settings or Path(klon) / ".claude" / "settings.json")
    # Huellen-Text und Einstellungen stammen aus demselben Baum (Einstellungen -> `.claude/..` -> Baum-Wurzel).
    huellen = huellen_mit_verworfenem_stderr(settings.parent.parent / "scripts" / "hooks")
    for nr, hook in enumerate(hook_aufrufe(settings, klon=klon), 1):
        liste.append(probe_bilden("hook-%02d-%s" % (nr, hook["ereignis"]), "hook", ["bash", "-c", hook["befehl"]],
                           eingabe=hook["eingabe"], ereignis=hook["ereignis"],
                           erwartet=erwarteter_exit(hook["befehl"])))
        huelle = re.search(r"scripts/hooks/([\w.-]+\.sh)", hook["befehl"])
        if huelle and huelle[1] in huellen:
            kern = str(Path(skripte) / "hooks" / huellen[huelle[1]])
            liste.append(probe_bilden("kern-%02d-%s" % (nr, hook["ereignis"]), "hook_kern", [python, kern],
                               eingabe=hook["eingabe"], ereignis=hook["ereignis"]))
    # --no-optional-locks: lesender Aufruf nimmt keine Index-Sperre (Wächter tests/test_git_ohne_sperre.py)
    liste.append(probe_bilden("git-status", "git", ["git", "--no-optional-locks", "status", "--short"]))
    liste.append(probe_bilden("git-log", "git", ["git", "log", "-1", "--format=%H"]))
    if job == "mess":
        basis = lauf_tmp(beispiel) + "/pytest"
        liste.append(probe_bilden("pytest", "pytest", [python, "-m", "pytest", "-q", "--basetemp", basis,
                                                *[str(Path(klon) / p) for p in PYTEST_AUSWAHL]]))
        liste.append(probe_bilden("papier_check", "papier_check", [python, str(Path(skripte) / "papier_check.py")]))
    return liste


def papier_ort(beispiel):
    """Papier-Ort im Beispiel-Ordner (Name aus `wurzeln.REL_VORHABEN`, eine Quelle, nie abgetippt)."""
    import wurzeln
    return str(beispiel).rstrip("/\\") + "/" + wurzeln.REL_VORHABEN


def papiere_zaehlen(beispiel):
    """Zahl der aktiven Probe-Papiere (flache `*.md` ohne `_`-Anfang) unter dem Papier-Ort; fehlt er, 0."""
    ort = Path(papier_ort(beispiel))
    return len([p for p in ort.glob("*.md") if p.is_file() and not p.name.startswith("_")]) if ort.is_dir() else 0


def beispiel_bilden(quelle, ziel):
    """Kopiert die `*.md` aus `quelle` als aktive Papiere unter den Papier-Ort von `ziel`; gibt ihre Zahl zurueck."""
    ort = Path(papier_ort(ziel))
    ort.mkdir(parents=True, exist_ok=True)
    for datei in sorted(Path(quelle).glob("*.md")):
        shutil.copy2(datei, ort / datei.name)
    return papiere_zaehlen(ziel)


def _semgrep_version(programm):
    """Systemgrenze: `<programm> --version` ohne Konsolenfenster (SYS-FENSTER-01; auf Linux ohne Wirkung)."""
    return subprocess.run([programm, "--version"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                          **verborgen_kwargs())


def semgrep_pruefen(which=shutil.which, run=None):
    """None, wenn `semgrep --version` die festgelegte Version nennt; sonst der Fehlertext (nie still gruen)."""
    programm = which("semgrep")
    if not programm:
        return "semgrep fehlt: nicht auf PATH (Messabhaengigkeit; pip install semgrep==%s)" % SEMGREP_VERSION
    if not which("pysemgrep"):
        return "semgrep fehlt: Schwesterprogramm pysemgrep nicht auf PATH (`semgrep scan` startet es darueber)"
    try:
        antwort = (run or _semgrep_version)(programm)
    except OSError as exc:
        return "semgrep fehlt: `semgrep --version` nicht startbar: %s" % exc
    if antwort.returncode != 0:
        return "semgrep fehlt: `semgrep --version` antwortet nicht (Exit %s)" % antwort.returncode
    if SEMGREP_VERSION not in (antwort.stdout or "").split():
        return ("semgrep fehlt in der festgelegten Version: installiert %r, verlangt %s"
                % ((antwort.stdout or "").strip(), SEMGREP_VERSION))
    return None


def _starte(probe, env):
    """Systemgrenze: startet eine Probe. Hook: Standard- und Fehlerausgabe werden aufgenommen, durchgereicht und mit dem
    Exit-Code als (Exit, Ausgabe) zurueckgegeben (Absturz-Erkennung in `lauf`); jede andere Probe: nur der Exit-Code."""
    if probe["art"] in HOOK_ARTEN:
        lauf = subprocess.run(probe["argv"], input=probe["eingabe"], text=True, encoding="utf-8", errors="replace",
                              env=env, cwd=probe["cwd"], capture_output=True, **verborgen_kwargs())
        sys.stdout.write(lauf.stdout or "")
        sys.stderr.write(lauf.stderr or "")
        return lauf.returncode, (lauf.stdout or "") + (lauf.stderr or "")
    lauf = subprocess.run(probe["argv"], input=probe["eingabe"], text=True, env=env, cwd=probe["cwd"],
                          stdin=None if probe["eingabe"] is not None else subprocess.DEVNULL,
                          **verborgen_kwargs())
    return lauf.returncode


def lauf(job, klon, *, beispiel=None, koeder=None, runner=None, ergebnis=None, semgrep_pruefer=semgrep_pruefen,
         settings=None):
    """Fuehrt die feste Menge aus. Prueft zuerst semgrep; ohne semgrep startet keine Probe."""
    runner = runner or _starte
    fehler = semgrep_pruefer()
    if fehler:
        print("ABBRUCH: %s" % fehler, file=sys.stderr)
        return 2
    try:
        zusatz = umgebung(job, klon, beispiel=beispiel, koeder=koeder)
        menge = proben(job, klon, beispiel=beispiel, koeder=koeder, settings=settings)
    except (ValueError, OSError) as exc:
        print("ABBRUCH: %s" % exc, file=sys.stderr)
        return 2
    env = {k: v for k, v in os.environ.items()}
    for name, wert in zusatz.items():
        if wert is None:
            env.pop(name, None)
        else:
            env[name] = wert
    if job == "mess":
        zahl = papiere_zaehlen(beispiel)
        if zahl == 0:
            print("ABBRUCH: 0 Probe-Papiere unter %s: nicht messbar, nie bestanden" % papier_ort(beispiel),
                  file=sys.stderr)
            return 2
        Path(lauf_tmp(beispiel)).mkdir(parents=True, exist_ok=True)
    # Ablage der stummen Kerne vorbereiten; ein altes Wächter-Protokoll darf keinen Absturz vortäuschen (und keinen
    # verdecken): der Lauf zählt nur Zeilen, die er selbst erzeugt.
    protokoll = Path(env["KS_EINORDNUNG_WAECHTER_PROTOKOLL"])
    try:
        protokoll.parent.mkdir(parents=True, exist_ok=True)
        Path(env["KS_SYSTEM_ORT"]).mkdir(parents=True, exist_ok=True)
        protokoll.unlink(missing_ok=True)
    except OSError as exc:
        print("ABBRUCH: Ablage der Hook-Spuren nicht bereitzustellen (%s): nicht messbar" % exc, file=sys.stderr)
        return 2
    bekannte_abstuerze = 0
    zeilen, code = [], 0
    for probe in menge:
        if probe.get("ergebnis_datei"):
            # cr-5: ein Ergebnis aus einem frueheren Lauf darf nie gewertet werden; es zaehlt nur, was dieser Lauf erzeugt.
            try:
                Path(probe["ergebnis_datei"]).unlink(missing_ok=True)
            except OSError as exc:
                print("ABBRUCH: altes Ergebnis %s nicht entfernbar (%s): nicht messbar" % (probe["ergebnis_datei"], exc),
                      file=sys.stderr)
                return 2
        start_zeit = time.monotonic()
        try:
            antwort = runner(probe, env)
        except OSError as exc:
            print("Befund: Probe %s nicht startbar: %s" % (probe["name"], exc))
            antwort = None
        dauer = time.monotonic() - start_zeit
        rc, ausgabe = antwort if isinstance(antwort, tuple) else (antwort, "")
        wort = "Hook" if probe["art"] in HOOK_ARTEN else "Probe"
        marke = absturz_marke(ausgabe) if probe["art"] in HOOK_ARTEN and rc is not None else None
        if probe["art"] in HOOK_ARTEN:
            abstuerze = absturz_zeilen(protokoll)
            if abstuerze > bekannte_abstuerze and marke is None:
                marke = "Zeile absturz im Waechter-Protokoll"
            bekannte_abstuerze = abstuerze
        # #5640: eigener Einordnungs-Kern-Ausfall endet mit 4, selbst wenn auch sein Fehler-Log versagt.
        kern_ausfall = (probe["art"] == "hook_kern" and rc == 4
                        and Path(probe["argv"][-1]).name == "einordnung_waechter.py")
        nicht_gelaufen = (rc is None or rc in NICHT_GELAUFEN_EXIT or rc < 0 or marke is not None or kern_ausfall
                          or (probe["art"] == "messlatte" and rc in MESSLATTE_NICHT_MESSBAR_EXIT))
        erwartet = probe.get("erwartet", 0)
        eintrag = {"name": probe["name"], "art": probe["art"], "exit": rc, "erwartet": erwartet,
                   "nicht_gelaufen": nicht_gelaufen}
        warten = einlass_warten(ausgabe) if probe["art"] in HOOK_ARTEN else None
        if warten:
            eintrag["einlass_warten"] = "%s (Wartezeit des Hook-Aufrufs: %.1f s)" % (warten, dauer)
            print("Hinweis: Einlass hat bei %s gewartet (kein Absturz): %s" % (probe["name"], eintrag["einlass_warten"]))
        bewertet = None
        if probe.get("ergebnis_datei") and rc is not None and rc not in NICHT_GELAUFEN_EXIT and rc >= 0:
            # U3 a9: Exit 1 der Messlatte ist nur mit allen Arten gemessen eine offene Grenze, sonst nicht messbar
            bewertet, text, zahlen = messen_bewerten(probe["ergebnis_datei"], art=probe["name"], rc=rc)
            eintrag.update(bewertung=bewertet, zahlen=zahlen)
            print("%s: %s" % (probe["name"], text))
            nicht_gelaufen = eintrag["nicht_gelaufen"] = bewertet == 2
        zeilen.append(eintrag)
        if bewertet is not None:
            if bewertet == 2:
                print("Befund: Probe %s lief nicht (Exit %s): nicht messbar" % (probe["name"], rc))
                code = 2
            elif bewertet == 1:
                print("Befund: Probe %s ist rot (Exit %s)" % (probe["name"], rc))
                code = max(code, 1)
        elif marke is not None:
            print("Befund: %s %s lief nicht (Absturz hinter der Huelle: %r, Exit %s): nicht messbar" % (
                wort, probe["name"], marke, rc))
            code = 2
        elif nicht_gelaufen:
            print("Befund: %s %s lief nicht (Exit %s): nicht messbar" % (wort, probe["name"], rc))
            code = 2
        elif rc != erwartet:
            print("Befund: %s %s endete mit Exit %s (erwartet %s)" % (wort, probe["name"], rc, erwartet))
            code = max(code, 1)
    if ergebnis:
        Path(ergebnis).write_text(json.dumps({"job": job, "proben": zeilen, "exit": code}, ensure_ascii=True,
                                             indent=1) + "\n", encoding="utf-8")
    print("Messlauf %s: %d Proben, Exit %d" % (job, len(zeilen), code))
    return code


def kontrolle_zeilen(koeder):
    """Protokoll-Zeilen eines absichtlichen Zugriffs auf den Koeder-Pfad (Form wie `strace -f -y -e trace=%file`)."""
    return ['4711 openat(AT_FDCWD</>, "%s/positivkontrolle", O_RDONLY|O_CLOEXEC) = -1 ENOENT '
            '(No such file or directory)' % koeder]


def kontrolle_bewerten(protokoll, koeder, erlaubt=()):
    """(Exit, Text): 0 nur bei genau einem Treffer (Exit 1 des Auswerters) ohne nicht auswertbare Zeilen."""
    with Path(protokoll).open(encoding="utf-8", errors="surrogateescape") as strom:
        erg = auswertung.auswerten(strom, list(erlaubt), auswertung.STANDARD_MUSTER, koeder)
    text = "Treffer: %d; nicht auswertbar: %d; Exit: %d" % (
        len(erg["treffer"]), len(erg["nicht_auswertbar"]), erg["exit_code"])
    if len(erg["treffer"]) == 1 and not erg["nicht_auswertbar"] and erg["exit_code"] == 1:
        return 0, text
    return 2, "Positiv-Kontrolle fehlgeschlagen (erwartet: Treffer: 1; nicht auswertbar: 0; Exit: 1): " + text


_HUELLE_KERN = re.compile(r'"\$(?:SCRIPT_DIR|ROOT)/(?:[\w.-]+/)*([\w.-]+\.py)"')
_HUELLE_IM_BEFEHL = re.compile(r"scripts/hooks/([\w.-]+\.sh)")
_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"(\.\.\.)?')
# Kern-Aufruf in einer Huelle: Interpreter (`"$PYBIN"` oder `python`), danach `"$SCRIPT"` oder der Kern-Pfad; der Rest
# der Anweisung (bis `;`, `|`, `&`, `<`, `>`, `)`) sind die Argumente.
_HUELLE_AUFRUF = re.compile(r'(?:"\$PYBIN"|\bpython3?)\s+(?:"\$SCRIPT"|"\$(?:SCRIPT_DIR|ROOT)/[\w./-]*\.py")'
                            r'(?P<rest>[^;|&<>)]*)')
_HUELLE_ARM = re.compile(r"^\s*(?P<muster>[\w*|-]+)\)\s*(?P<koerper>.*)$")
_WORT = re.compile(r'"[^"]*"|\'[^\']*\'|\S+')


def _huellen_zeilen(huelle):
    return [z for z in Path(huelle).read_text(encoding="utf-8", errors="replace").splitlines()
            if z.strip() and not z.lstrip().startswith("#")]


def _wort_wert(wort, variablen, rest):
    """Wert eines Huellen-Worts als Liste: `"$@"` = restliche Argumente, `"$NAME"` = gesetzte Variable, sonst Literal."""
    roh = wort.strip("\"'")
    if wort == '"$@"':
        return list(rest)
    treffer = re.fullmatch(r"\$(\w+)", roh)
    if treffer:
        if treffer[1] not in variablen:
            raise ValueError("Variable $%s in der Huelle nicht belegt" % treffer[1])
        return [variablen[treffer[1]]]
    return [roh]


def _anweisungs_args(koerper, args):
    """Argumente, die eine Anweisungsfolge (`W="$1"; shift; exec "$PYBIN" "$SCRIPT" ... "$@"`) an den Kern gibt;
    None, wenn sie keinen Kern-Aufruf enthaelt."""
    rest, variablen = list(args), {}
    for anweisung in koerper.split(";"):
        zuweisung = re.fullmatch(r'\s*(\w+)="\$1"\s*', anweisung)
        if zuweisung:
            variablen[zuweisung[1]] = rest[0] if rest else ""
            continue
        if anweisung.strip() == "shift":
            rest = rest[1:]
            continue
        aufruf = _HUELLE_AUFRUF.search(anweisung)
        if aufruf:
            woerter = _WORT.findall(aufruf["rest"])
            if woerter and re.fullmatch(r"\d", woerter[-1]) and aufruf["rest"].rstrip().endswith(woerter[-1]):
                woerter = woerter[:-1]                    # `2>/dev/null`: die `2` vor `>`
            return [w for wort in woerter for w in _wort_wert(wort, variablen, rest)]
    return None


def kern_args_der_huelle(huelle, args):
    """Argumente, die die Huelle bei der konfigurierten Aufrufzeile (`args` = Argumente hinter der Huelle) an ihren
    Python-Kern weitergibt, ermittelt aus dem Huellen-Text, nie abgetippt: direkte Aufruf-Zeile (`"$@"` reicht alle
    weiter, Literale stehen fest) oder `case`-Zweig, dessen Muster auf das erste Argument passt. Ohne eindeutigen
    Kern-Aufruf: ValueError (lauter Fehler, nie ein Weglassen)."""
    zweige, flach = [], []
    for zeile in _huellen_zeilen(huelle):
        arm = _HUELLE_ARM.match(zeile)
        if arm and _HUELLE_AUFRUF.search(arm["koerper"]):
            zweige.append((arm["muster"].split("|"), arm["koerper"]))
        elif _HUELLE_AUFRUF.search(zeile):
            flach.append(zeile)
    if zweige and flach:
        raise ValueError("Huelle %s: Kern-Aufruf in und ausserhalb von case-Zweigen" % Path(huelle).name)
    if flach:
        if len(flach) != 1:
            raise ValueError("Huelle %s: Kern-Aufruf nicht eindeutig (%d Zeilen)" % (Path(huelle).name, len(flach)))
        return tuple(_anweisungs_args(flach[0], args))
    erstes = args[0] if args else ""
    for muster, koerper in zweige:
        if any(m == "*" or m == erstes for m in muster):
            return tuple(_anweisungs_args(koerper, args))
    raise ValueError("Huelle %s: kein Kern-Aufruf fuer die Argumente %r erkennbar" % (Path(huelle).name, list(args)))


def zeilen_zusammenfuegen(zeilen):
    """Fuegt die von `strace -f` geteilten Zeilen (`... <unfinished ...>` und `<... execve resumed>) = 0`) je
    Prozess-Nummer zusammen und gibt je Aufruf den vollen Text ohne Prozess-Nummer zurueck. Muster und Bausteine
    aus `ks_bau_strace_auswertung.auswerten()` (PREFIX, RESUMED, unfinished_marker); eine Fortsetzung ohne Anfang und ein
    Anfang ohne Fortsetzung ergeben keinen Aufruf (der Nachweis zaehlt sie nicht, nie gruen durch Weglassen)."""
    offen = {}
    for roh in zeilen:
        text = roh.strip()
        if not text:
            continue
        treffer = auswertung.PREFIX.match(text)
        pid, rest = treffer[1] or treffer[2] or "", treffer[3]
        if rest.startswith(("+++ ", "--- ")):
            continue
        fortsetzung = auswertung.RESUMED.match(rest)
        if fortsetzung:
            anfang = offen.pop(pid, None)
            if anfang is not None and anfang[0] == fortsetzung[1]:
                yield anfang[1] + rest[fortsetzung.end():]
            continue
        marke = auswertung.unfinished_marker(rest)
        if marke >= 0:
            name = auswertung.CALL.match(rest)
            offen[pid] = (name[1] if name else "", rest[:marke])
        else:
            yield rest


def kern_der_huelle(huelle):
    """Name des Python-Kerns einer Huelle, aus ihrem Text (Zeilen ohne Kommentar, Pfad `"$SCRIPT_DIR/..."` oder
    `"$ROOT/..."`); der Kern darf auch ausserhalb von `scripts/hooks/` liegen. Nicht eindeutig: ValueError."""
    zeilen = [z for z in Path(huelle).read_text(encoding="utf-8", errors="replace").splitlines()
              if not z.lstrip().startswith("#")]
    kerne = sorted({m[1] for z in zeilen for m in _HUELLE_KERN.finditer(z)})
    if len(kerne) != 1:
        raise ValueError("Huelle %s: ihr Python-Kern ist nicht eindeutig erkennbar: %r" % (Path(huelle).name, kerne))
    return kerne[0]


def konfigurierte_huellen_args(befehl):
    """Argumente hinter der Huelle in einem konfigurierten Hook-Befehl (ohne `|| exit 0` o. ae.), z. B. `--start`."""
    treffer = _HUELLE_IM_BEFEHL.search(befehl)
    rest = befehl[treffer.end():].lstrip('"')
    rest = re.split(r"\|\||&&|;", rest)[0]
    return tuple(shlex.split(rest))


def erwartete_kern_starts(settings_pfad):
    """{Kern: {"verlangt": Zahl der Starts, "aufrufe": [Probe-Namen], "starts": {Argumente: [Probe-Namen]}}} fuer jeden
    konfigurierten Hook-Aufruf. Je Aufruf ein Start der Huelle mit genau den Argumenten, die die Huelle bei der
    konfigurierten Zeile weitergibt (`kern_args_der_huelle`, aus Einstellungen und Huellen-Text); hat die Huelle eine
    direkte Kern-Probe (`kern-NN-...`, verworfener stderr), kommt ein zweiter Start ohne Argumente dazu (so startet
    `proben` sie), denn auch sie startet den Kern: sie ersetzt den Huellen-Aufruf nie. Eine Huelle ohne erkennbaren
    Kern oder ein Aufruf ohne Huelle `scripts/hooks/*.sh` ist ein lauter Fehler (ValueError), nie ein Weglassen."""
    settings = Path(settings_pfad)
    ordner = settings.parent.parent / "scripts" / "hooks"
    verworfen = huellen_mit_verworfenem_stderr(ordner)
    erwartet = {}
    for nr, hook in enumerate(hook_aufrufe(settings), 1):
        name = "hook-%02d-%s" % (nr, hook["ereignis"])
        treffer = _HUELLE_IM_BEFEHL.search(hook["befehl"])
        if not treffer:
            raise ValueError("Hook-Aufruf %s: keine Huelle scripts/hooks/*.sh erkennbar: %r" % (name, hook["befehl"]))
        huelle = ordner / treffer[1]
        if not huelle.is_file():
            raise ValueError("Hook-Aufruf %s: Huelle fehlt: %s" % (name, huelle))
        eintrag = erwartet.setdefault(kern_der_huelle(huelle), {"verlangt": 0, "aufrufe": [], "starts": {}})
        starts = [(name, kern_args_der_huelle(huelle, konfigurierte_huellen_args(hook["befehl"])))]
        if treffer[1] in verworfen:
            starts.append(("kern-%02d-%s" % (nr, hook["ereignis"]), ()))
        eintrag["aufrufe"].append(name)
        for start_name, args in starts:
            eintrag["verlangt"] += 1
            eintrag["starts"].setdefault(args, []).append(start_name)
    return erwartet


def gelungene_execve(zeilen):
    """Je gelungenem `execve` (Rueckgabe 0) die vollstaendig belegten Argument-Strings; gekuerzte Strings (`"..."...`)
    und eine gekuerzte Liste zaehlen nicht. Rueckgabe: ([[Argument, ...], ...], Zahl der Zeilen mit Kuerzung)."""
    aufrufe, gekuerzt = [], 0
    for zeile in zeilen_zusammenfuegen(zeilen):          # geteilte Zeilen je Prozess-Nummer zusammen (strace -f)
        text = zeile.rstrip()
        start = text.find("execve(")
        if start < 0 or not re.search(r"\)\s+=\s+0\s*$", text):
            continue
        pos = start + len("execve(")
        pfad = _STRING.match(text, pos)
        liste = re.compile(r",\s*\[").match(text, pfad.end()) if pfad else None
        if not liste:
            continue
        pos, elemente, kurz = liste.end(), [], bool(pfad[2])
        while pos < len(text):
            while pos < len(text) and text[pos] in " ,":
                pos += 1
            if text.startswith("...", pos):                # gekuerzte Liste
                kurz, pos = True, pos + 3
                continue
            wert = _STRING.match(text, pos)
            if not wert:
                break
            if wert[2]:
                kurz = True
            else:
                elemente.append(wert[1])
            pos = wert.end()
        if kurz:                                       # gekuerzte Liste oder Zeichenkette: Argumente nicht belegt
            gekuerzt += 1
        else:
            aufrufe.append(elemente)
    return aufrufe, gekuerzt


def nachweis_bewerten(protokoll, klon, settings=None):
    """(Exit, Text): 0 nur, wenn jeder konfigurierte Hook-Aufruf einen gelungenen `execve` seines Python-Kerns im
    Protokoll hat; sonst 2 mit dem Namen jedes betroffenen Aufrufs. Nie gruen durch Weglassen."""
    klon = str(klon).replace("\\", "/").rstrip("/")
    try:
        erwartet = erwartete_kern_starts(settings or Path(klon) / ".claude" / "settings.json")
        with Path(protokoll).open(encoding="utf-8", errors="surrogateescape") as strom:
            aufrufe, gekuerzt = gelungene_execve(strom)
    except (ValueError, OSError) as exc:
        return 2, "Nachweis nicht messbar: %s" % exc
    belegt = {}
    for elemente in aufrufe:
        if elemente and elemente[0].rsplit("/", 1)[-1] == "timeout":
            continue        # Start des Zeitprogramms: traegt den Kern-Pfad, ist aber nicht der Start des Waechters
        for i, arg in enumerate(elemente):
            if arg.startswith(klon + "/") and arg.rsplit("/", 1)[-1] in erwartet:
                # Kern plus genau seine Argumente: ein fremder Start desselben Kerns (z. B. `--help`) zaehlt nicht
                schluessel = (arg.rsplit("/", 1)[-1], tuple(elemente[i + 1:]))
                belegt[schluessel] = belegt.get(schluessel, 0) + 1
                break
    fehlen = []
    for kern, e in sorted(erwartet.items()):
        for args, namen in sorted(e["starts"].items()):
            if belegt.get((kern, args), 0) < len(namen):
                fehlen.append("Kern %s mit Argumenten %r: %d Start(s) verlangt, %d belegt; Aufrufe: %s" % (
                    kern, list(args), len(namen), belegt.get((kern, args), 0), ", ".join(namen)))
    if fehlen:
        zusatz = " (%d execve-Zeile(n) mit gekuerzten Argumenten zaehlen nicht)" % gekuerzt if gekuerzt else ""
        return 2, "Nachweis fehlt, nicht messbar%s:\n  %s" % (zusatz, "\n  ".join(fehlen))
    return 0, "Nachweis: %d Kern(e) fuer %d Hook-Aufrufe gestartet" % (
        len(erwartet), sum(len(e["aufrufe"]) for e in erwartet.values()))


ZAEHLER_STAND = "config/ks_bau_zaehler_stand.txt"
ZAEHLER_OFFEN = "config/ks_bau_zaehler_offen.txt"
# Wert: Arten C3, C23, C24, C5, SH (git grep) und HOOK (strukturell gelesene Hook-Aufrufe) | Quelle: Plan B′7.3b (d) (1);
# Namen und Muster der Messlatte, hier nur die Zuordnung Art -> Muster-Name (kein Muster-Text, kein eigener Zaehler).
_ZAEHLER_GREP_ARTEN = (("C3", "C3_MUSTER", False), ("C23", "C23_MUSTER", True), ("C24", "C24_MUSTER", False),
                       ("C5", "C5_MUSTER", False), ("SH", "SH_MUSTER", False))


def zaehler_liste(klon, regeln=None):
    """Sortierte Zeilen `<Art>\\t<Datei>\\t<Treffer>` der Produkt-Dateien (Plan B′7.3b (d) (1)): die fuenf `git grep`-Arten
    aus `_git_grep_zaehlung()` der Messlatte, dazu `HOOK` aus `_hook_werkstatt_zaehlung()`. Haus-eigene Dateien
    (`ks_bau_sortierung.seite()` != produkt) zaehlen nicht. Die Messlatte bleibt die einzige Quelle der Muster."""
    import ks_bau_lauf_messung as messlatte
    import ks_bau_sortierung as sortierung
    klon = Path(klon)
    regeln = json.loads((Path(regeln) if regeln else klon / sortierung.REGEL_DATEI).read_text(encoding="utf-8"))
    zeilen = []
    for art, muster_name, fest in _ZAEHLER_GREP_ARTEN:
        for datei, zahl in messlatte._git_grep_zaehlung(klon, getattr(messlatte, muster_name), festes_muster=fest).items():
            if sortierung.seite(datei, regeln) == "produkt":
                zeilen.append("%s\t%s\t%d" % (art, datei, zahl))
    rote, _kandidaten = messlatte._hook_werkstatt_zaehlung(klon)
    for datei, zahl in rote.items():
        if sortierung.seite(datei, regeln) == "produkt":
            zeilen.append("HOOK\t%s\t%d" % (datei, zahl))
    return sorted(zeilen)


def _stand_zeilen(pfad):
    """Eintragszeilen einer Stand-Datei (ohne Leer- und `#`-Zeilen); fehlt die Datei: OSError (laut)."""
    return [z for z in Path(pfad).read_text(encoding="utf-8").splitlines() if z.strip() and not z.startswith("#")]


def zaehler_stand(klon, *, git=None):
    """(Exit, Meldungen): Liste gegen `stand.txt` + `offen.txt` (Plan B′7.3b (d) (2)). 2 = Dateifehler (Schluessel doppelt,
    Zeile ohne drei Felder, Datei fehlt, Git-Fehler) vor dem Vergleich; 1 = Abweichung mit den Diff-Zeilen
    (`+`/`-<Art>\\t<Datei>\\t<Zahl>`); 0 = gleich. Der Vergleich ist `git diff --no-index --exit-code`, keine eigene Rechnung."""
    klon = Path(klon)
    try:
        eintraege = {}
        for name in (ZAEHLER_STAND, ZAEHLER_OFFEN):
            for zeile in _stand_zeilen(klon / name):
                felder = zeile.split("\t")
                if len(felder) != 3 or not felder[2].isdigit():
                    return 2, ["%s: Zeile ohne <Art>\\t<Datei>\\t<Zahl>: %r" % (name, zeile)]
                schluessel = tuple(felder[:2])
                if schluessel in eintraege:
                    return 2, ["Schluessel doppelt (Stand und Offen tragen disjunkte Schluessel): %s %s (%s und %s)" % (
                        schluessel + (eintraege[schluessel], name))]
                eintraege[schluessel] = name
        soll = sorted(_stand_zeilen(klon / ZAEHLER_STAND) + _stand_zeilen(klon / ZAEHLER_OFFEN))
        offen = sum(int(z.split("\t")[2]) for z in _stand_zeilen(klon / ZAEHLER_OFFEN))
        ist = zaehler_liste(klon)
    except (OSError, ValueError) as exc:
        return 2, ["nicht messbar: %s" % exc]
    except Exception as exc:                     # ZaehlerFehler der Messlatte (git grep): laut, nie gruen
        return 2, ["nicht messbar: %s: %s" % (type(exc).__name__, exc)]
    import tempfile
    with tempfile.TemporaryDirectory() as ordner:
        for name, zeilen in (("soll.txt", soll), ("ist.txt", ist)):
            with open(Path(ordner) / name, "w", encoding="utf-8", newline="\n") as strom:
                strom.write("".join(z + "\n" for z in zeilen))
        lauf_ = (git or subprocess.run)(["git", "diff", "--no-index", "--exit-code", "--no-color", "--no-ext-diff",
                                         "-U0", "soll.txt", "ist.txt"], cwd=ordner, capture_output=True, text=True,
                                        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                                        **verborgen_kwargs())
    if lauf_.returncode not in (0, 1):
        return 2, ["nicht messbar: git diff --no-index Exit %s: %s" % (lauf_.returncode, (lauf_.stderr or "").strip())]
    if lauf_.returncode == 1:
        zeilen = [z for z in lauf_.stdout.splitlines() if z and z[0] in "+-" and not z.startswith(("+++", "---"))]
        return 1, ["Zaehler-Stand weicht ab (+ = neu oder hoeher in der Liste, - = Rueckgang gegen Stand/Offen):"] + zeilen + [
            "Treffer in offen.txt: %d" % offen]
    return 0, ["Zaehler-Stand: %d Zeilen gleich" % len(ist), "Treffer in offen.txt: %d" % offen]


def main(argv=None, runner=None, semgrep_pruefer=semgrep_pruefen):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="aktion", required=True)
    sub.add_parser("koeder", help="Koeder-Pfad ausgeben")
    lauf_p = sub.add_parser("lauf", help="feste Menge ausfuehren")
    lauf_p.add_argument("--job", required=True, choices=JOBS)
    lauf_p.add_argument("--klon", required=True, help="frischer Klon von ks-bau main")
    lauf_p.add_argument("--beispiel", help="Beispiel-Ordner mit Probe-Papieren (Mess-Job)")
    lauf_p.add_argument("--koeder", help="Koeder-Pfad (Koeder-Job)")
    lauf_p.add_argument("--ergebnis", help="Ergebnis-JSON ablegen")
    zugriff = sub.add_parser("zugriff", help="einmal lesend auf einen Pfad zugreifen (Positiv-Kontrolle)")
    zugriff.add_argument("--pfad", required=True)
    bsp = sub.add_parser("beispiel", help="Probe-Papiere als aktive Papiere ablegen")
    bsp.add_argument("--quelle", required=True, type=Path)
    bsp.add_argument("--ziel", required=True, type=Path)
    kontrolle = sub.add_parser("kontrolle", help="Protokoll der Positiv-Kontrolle bewerten")
    kontrolle.add_argument("--protokoll", required=True, type=Path)
    kontrolle.add_argument("--koeder", required=True)
    kontrolle.add_argument("--erlaubt", action="append", default=[])
    nachweis = sub.add_parser("nachweis", help="je Hook-Aufruf den Start seines Python-Kerns im Protokoll verlangen")
    nachweis.add_argument("--protokoll", required=True, type=Path)
    nachweis.add_argument("--klon", required=True)
    sub.add_parser("einlass-vorab", help="Einlass-Vorpruefung (CPU + Vorgriff gegen Schwelle), Exit 2 = nicht messbar")
    stand = sub.add_parser("zaehler-stand", help="Zaehler-Liste gegen config/ks_bau_zaehler_stand.txt + _offen.txt")
    stand.add_argument("--klon", required=True)
    stand.add_argument("--liste", action="store_true", help="nur die aktuelle Liste ausgeben (fuer den Nachtrag des Standes)")
    args = parser.parse_args(argv)
    if args.aktion == "einlass-vorab":
        code, text = einlass_vorab()
        print(text, file=sys.stderr if code else sys.stdout)
        return code
    if args.aktion == "zaehler-stand":
        if args.liste:
            try:
                text = "".join(z + "\n" for z in zaehler_liste(args.klon))
            except Exception as exc:                 # laut, nie eine leere Liste als Ergebnis
                print("nicht messbar: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
                return 2
            sys.stdout.buffer.write(text.encode("utf-8"))
            return 0
        code, zeilen = zaehler_stand(args.klon)
        print("\n".join(zeilen), file=sys.stderr if code == 2 else sys.stdout)
        return code
    if args.aktion == "nachweis":
        code, text = nachweis_bewerten(args.protokoll, args.klon)
        print(text, file=sys.stderr if code else sys.stdout)
        return code
    if args.aktion == "koeder":
        print(koeder_pfad())
        return 0
    if args.aktion == "beispiel":
        zahl = beispiel_bilden(args.quelle, args.ziel)
        print("Probe-Papiere: %d unter %s" % (zahl, papier_ort(args.ziel)))
        return 0 if zahl else 2
    if args.aktion == "zugriff":
        try:
            with open(args.pfad, "rb"):
                pass
        except OSError:
            pass                                    # der Zugriff selbst ist die Messung, nicht sein Ausgang
        return 0
    if args.aktion == "kontrolle":
        code, text = kontrolle_bewerten(args.protokoll, args.koeder, args.erlaubt)
        print(text)
        return code
    return lauf(args.job, args.klon, beispiel=args.beispiel, koeder=args.koeder, runner=runner,
                ergebnis=args.ergebnis, semgrep_pruefer=semgrep_pruefer)


if __name__ == "__main__":
    raise SystemExit(main())
