#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""eskalation — situationsgesteuerte Eskalation fuer den Bau-Graphen (W-GRAPH-5).

Die gesamte Entscheidungs-Substanz der Welle W-GRAPH-5 wohnt HIER, nicht im
Prototyp-Skript `graph_prototype_w_graph2.py` (das laut eigenem Kopf eine
Wegwerf-Datei ist). Der Prototyp importiert dieses Modul; der Produktiv-Graph
(W-GRAPH-6) wird dasselbe Modul importieren — kein Umzug, keine Bruecke.

REINHEIT (harte Zusicherung, von Tests belegt):
  * KEIN Subprozess, KEIN git, KEIN Modell-Aufruf, KEIN Unterbrechungs-
    /Warte-Aufruf von LangGraph (Konzept-Grenze §F, maschinell gegreppt).
  * Nur Stdlib; die Modellwahl liest keine Mess-Wertung (Hand-Kategorie, Kontingent, Name).
  * `entscheide()` ist eine reine Abbildung Zustand -> Entscheidung. Sie
    mutiert NICHTS; das Fortschreiben der Zaehler macht der Eskalations-Knoten
    im Graphen (genau EINE schreibende Stelle).

Der Graph liefert die beiden Dinge, die dieses Modul selbst nicht messen darf,
als State-Felder mit:
  * `test_gate_ok`  — Ergebnis von `_check_test_gate()` (braucht `git rev-parse`)
  * `test_output_tail` — die letzten nicht-leeren pytest-Ausgabezeilen
    (Fingerabdruck-Zutat bei TEST_ROT)
So bleibt dieses Modul subprozessfrei und vollstaendig testbar.

Aufbau:
  A1.1 `Situation` + `classify`      — was ist passiert?
  A1.2 `REAKTIONEN`                  — Konfiguration (Tabelle), keine Prosa
  A1.3 `fingerprint`                 — derselbe Fehler auf demselben Code-Stand?
  A1.4 `kandidaten` + `aufruf_name` — Modellwahl nach Hand-Kategorie
  A1.4c `EFFORT_LEITER`              — Denkstufen-Vokabular JE CLI
  A1.5 `entscheide`                  — die eine Entscheidungs-Funktion
  A1.6 `DEFAULT_POLICY` + `lade_policy` — Reissleine + Konfigurations-Ort
  A1.7 Budgets                       — drei getrennte Zaehler + harte Grenzen
  A1.8 Rueckstufung nach Erfolg

KEINE STILLEN LIMITS (P0): jeder Wert unten steht mit Zahl, Quelle und
Konsequenz im Kommentar. Wo eine Mechanik BEWUSST nicht verdrahtet ist
(Bau-Denkstufe, ROUTER-NACHTRAG N5), sagt der Entscheidungs-`grund` das laut.
"""
from __future__ import annotations

import argparse
import hashlib
import functools
import json
import os
import re
import sys
import time
from enum import Enum
from pathlib import Path
from typing import NamedTuple, Optional

_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parent

for _p in (str(_HERE), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import gegencheck  # noqa: E402  (Geschwister-Modul, reine Stdlib, keine Seiteneffekte)

# Optionaler Konfigurations-Ort (A1.6). An __file__ verankert, NICHT an CWD.
POLICY_PATH = _REPO_ROOT / "config" / "eskalation_policy.json"

#: Bau-Exit des Geheimnis-Riegels (Adapter-Exit 3: Geheimnis-Verdacht vor dem
#: Senden oder auf der Modell-Ausgabe).
#: Quelle: scripts/build.py:176 `EX_SECRET = 4` — bewusst als eigene, benannte
#: Konstante statt `import build`: der Import ist gemessen NICHT seiteneffektfrei
#: (haengt vier Eintraege an sys.path, stellt stdout/stderr auf utf-8 um).
#: Die Gleichheit mit `build.EX_SECRET` nagelt `tests/test_eskalation.py::test_bau_ex_secret_ist_an_build_genagelt` fest (keine zweite
#: Wahrheit fuer die Zahl).
BAU_EX_SECRET = 4
#: Bau-Exit des belegten Kontingent-Endes (Konto leer).
#: Quelle: scripts/build.py `EX_KONTINGENT = 7` — eigene, benannte Konstante
#: aus demselben Grund wie BAU_EX_SECRET (kein `import build`); die Gleichheit
#: mit `build.EX_KONTINGENT` nagelt ein Test fest. Der Graph vergleicht den
#: Bau-Exit ebenfalls gegen diesen Namen (W-KONT-BAUSCHLEIFE-1).
BAU_EX_KONTINGENT = 7
# Quelle: build.EX_RUN_ERROR / build.WAHL_KEIN_MODELL_FREI und
# build.AUSSCHLUSS_ART_MODELL / build.AUSSCHLUSS_ART_KONTO. Kein Import von
# build (Seiteneffekte); Gleichheits-Tests sichern den gemeinsamen Vertrag.
BAU_EX_RUN_ERROR = 1
#: Quelle: Stille-Ausfaelle t3035/t1822; nur "still" mit Commit dieser Runde
#: zaehlt als Ergebnis. Gleichheit mit adapter_puls.GRUND_STILL per Test.
BAU_ABBRUCH_MIT_ERGEBNIS = ("still",)
# Quelle: build.EX_ENVELOPE; kein Import wegen der oben genannten
# Seiteneffekte. Der Gleichheits-Test sichert den gemeinsamen Exit-Vertrag.
BAU_EX_ENVELOPE = 3
BAU_WAHL_KEIN_MODELL_FREI = "kein_modell_frei"
BAU_AUSSCHLUSS_ART_MODELL = "modell"
BAU_AUSSCHLUSS_ART_KONTO = "konto"


# =========================================================================== #
# A1.1 — Situations-Arten
# =========================================================================== #
class Situation(str, Enum):
    """Nur Arten, die der Ablauf TATSAECHLICH unterscheiden kann (je am Code belegt).

    GRUEN                — Gegencheck-Exit 0 (gegencheck.py:78) UND Test-Gate gruen
    PRUEF_NO_GO          — Exit 2 (gegencheck.py:80), inhaltliches Urteil
    PRUEF_NO_GO_UNBELEGT — Exit 2, NO-GO ohne strukturierten Einwand/Beleg
    PRUEF_UNPARSBAR      — Exit 4 oder Exit 2 ohne lesbaren Befund
    PRUEF_INFRA_TIMEOUT  — Exit 1 + ein Finding mit adapter_exit == 4
    PRUEF_INFRA_FEHLT    — Exit 1 + ein Finding mit adapter_exit == 5
    PRUEF_INFRA_LIMIT    — Exit 1 + stderr_tail zeigt Kontingent/Anmeldung (W2/S2.1)
    PRUEF_INFRA_SERVER   — Exit 1 + stderr_tail zeigt Anbieter-Serverfehler (W2/S2.1)
    PRUEF_LEERLAUF       — Exit 1 + Modell-rc != 0 + KEINE Ausgabe + KEIN stderr_tail (W2/S2.2)
    PRUEF_INFRA_TRANSIENT— Exit 1 + stderr_tail vorhanden, aber keinem Muster zuordenbar
    PRUEF_INFRA_SONST    — Exit 1, sonstige Ursache (adapter_exit 1/2 oder rc != 0)
    PRUEF_INFRA_ROT_TOR  — Rot-Beleg nicht pruefbar (rot_tor_exit == 3), terminal
    PRUEF_SECRET         — Exit 3 (gegencheck.py:81) — schlaegt alles
    TEST_INFRA           — Datei-Sperre im Fremd-Test (Befund 140), kein Code-Fehler
    TEST_ROT             — test_returncode != 0, ohne Infrastruktur-Beleg
    TEST_STALE           — gestempelter test_commit_sha != aktueller HEAD
    BAU_FEHLER           — build_returncode != 0 (ausser Exit 3 oder Exit 1
                           mit Abbruch still und Commit dieser Runde: Test-Wertung)
    BAU_ENVELOPE         — build_returncode == 3: keine verwertbare Quittung
                           (ausser Commit dieser Runde: dann Test-Wertung)
    BAU_MELDUNG          — build_returncode == 3 UND `bau_meldung` gesetzt: der
                           Bauer hat regelgerecht ohne Dateien gemeldet (#1528);
                           terminal, ausser belegtem Werkzeug-Ausfall oder
                           meldung_art leer MIT Commit dieser Runde (#6048)
    BAU_WERKZEUG_AUSFALL — nativer Pi-Sperrbeleg ohne Runden-Commit: genau eine
                           Wiederholung im Lauf, gleiches Modell, Zaehler infra
    NACHBAU_LEER         — Bauer-Meldung `files: []` im Nachbau nach TEST_ROT,
                           BAU_FEHLER oder PRUEF_NO_GO (Quelle test);
                           entschieden am Ergebnis des Wiederholungs-Tests
    BAU_KONTINGENT       — build_returncode == 7 (build.EX_KONTINGENT): belegtes
                           Kontingent-Ende des Bau-Laufs — Infra-Lage (leeres
                           Konto), VOR dem BAU_FEHLER-Zweig, kein Baufehler
    BAU_SECRET           — build_returncode == 4 (build.EX_SECRET): der
                           Geheimnis-Riegel des Baus hat gestoppt — P0-Ereignis,
                            terminal, kein weiterer Bau-Lauf
    BAU_KEIN_MODELL      — Exit 1 + bau_wahl_lage == "kein_modell_frei":
                           Normalbetrieb hat bewusst kein Modell gestartet
    UNBEKANNT            — alles andere; fail-closed -> Abbruch-Weg
    """

    GRUEN = "GRUEN"
    PRUEF_NO_GO = "PRUEF_NO_GO"
    # Audit-NO-GO ohne benannte falsche Aussage oder mit reiner Pruefblockade
    # ist ein Pruefer-Ausfall, kein Befund ueber den Code.
    PRUEF_NO_GO_UNBELEGT = "PRUEF_NO_GO_UNBELEGT"
    PRUEF_UNPARSBAR = "PRUEF_UNPARSBAR"
    # #4822: Modell-Ausgabe ueberschreitet den Adapter-Vertrag, keine Infra-Panne.
    PRUEF_ANTWORT_ZU_LANG = "PRUEF_ANTWORT_ZU_LANG"
    PRUEF_INFRA_TIMEOUT = "PRUEF_INFRA_TIMEOUT"
    PRUEF_INFRA_FEHLT = "PRUEF_INFRA_FEHLT"
    PRUEF_INFRA_LIMIT = "PRUEF_INFRA_LIMIT"
    PRUEF_INFRA_SERVER = "PRUEF_INFRA_SERVER"
    PRUEF_LEERLAUF = "PRUEF_LEERLAUF"
    PRUEF_INFRA_TRANSIENT = "PRUEF_INFRA_TRANSIENT"
    PRUEF_INFRA_SONST = "PRUEF_INFRA_SONST"
    PRUEF_INFRA_ROT_TOR = "PRUEF_INFRA_ROT_TOR"
    PRUEF_SECRET = "PRUEF_SECRET"
    TEST_INFRA = "TEST_INFRA"
    TEST_ROT = "TEST_ROT"
    TEST_STALE = "TEST_STALE"
    BAU_FEHLER = "BAU_FEHLER"
    BAU_ENVELOPE = "BAU_ENVELOPE"
    BAU_MELDUNG = "BAU_MELDUNG"
    BAU_WERKZEUG_AUSFALL = "BAU_WERKZEUG_AUSFALL"
    NACHBAU_LEER = "NACHBAU_LEER"
    BAU_KONTINGENT = "BAU_KONTINGENT"
    BAU_SECRET = "BAU_SECRET"
    BAU_KEIN_MODELL = "BAU_KEIN_MODELL"
    UNBEKANNT = "UNBEKANNT"


#: Erlaubte Quellen (welcher Knoten kehrt gerade zurueck). Ohne diese Angabe
#: koennte ein alter, noch im State stehender roter Testwert eine frische
#: Pruef-Situation ueberschreiben.
QUELLEN = ("bau", "test", "pruefung")

ZIELE = ("bauen", "testen", "pruefen", "ende")
ACHSEN = ("keine", "effort", "modell")
#: SYS-BAUMODELLWAHL-01 Welle B (E1): dritter "prozess"-Slot fuer dispatchte
#: Prozessarbeit (recon/konzept/audit/sonstige), die der Router bisher fest an
#: native Claude-Subagenten gab. Die eine Auswahl-Engine soll auch DIESE Arbeit
#: ueber Modell+Runner waehlen koennen (Konzept §9.1) — dazu muss der Slot hier
#: zugelassen sein. Additiv: die Reaktions-/Eskalations-Leiter (build/test/pruef)
#: kennt weiterhin nur "pruefer"/"bauer"; "prozess" traegt (heute) keine eigene
#: Eskalations-Reaktion, es ist ein reiner AUSWAHL-Slot (kandidaten). "" bleibt.
SLOTS = ("pruefer", "bauer", "prozess", "")
ZAEHLER = ("inhalt", "infra", "stale", "kontingent", "")
RICHTUNGEN = ("hoch", "runter", "")


# =========================================================================== #
# A1.2 — Die Reaktions-Tabelle: Konfiguration, keine Prosa
# =========================================================================== #
class Reaktion(NamedTuple):
    """EINE Zeile der Tabelle fuer EINE Stufe.

    ziel     — Wiederhol-Ziel ("bauen"|"testen"|"pruefen"|"ende")
    achse    — Eskalations-Achse ("keine"|"effort"|"modell")
    slot     — auf wen die Achse wirkt ("pruefer"|"bauer"|"")
    zaehler  — welches Budget verbraucht wird ("inhalt"|"infra"|"stale"|"kontingent"|"")
               ("kontingent" ist NUR Anzeige: ein leeres Konto ist nie ein
               Abbruchgrund — das Ende kommt aus dem endlichen Konto-Pool
               von build.py (BAU_KEIN_MODELL))
    terminal — nie wiederholen, sofort Abbruch-Weg
    richtung — Richtung auf der Denkstufen-Leiter ("hoch"|"runter"|"")
    """

    ziel: str
    achse: str
    slot: str
    zaehler: str
    terminal: bool
    richtung: str


#: Je Situations-Art eine LISTE von Reaktionen — Index 0 = Stufe 1, Index 1 =
#: Stufe 2. Genau das ist der Unterschied zwischen "Leiter" und "Zuordnung":
#: die Reaktion darf pro Stufe verschieden sein. Terminal-Arten haben nur eine
#: Zeile (sie werden nie wiederholt).
DEFAULT_REAKTIONEN = {
    # Ein inhaltliches NO-GO ist ein Befund ueber den CODE, nicht ueber den
    # Pruefer -> erst nachbessern, erst beim zweiten identischen NO-GO baut ein
    # anderes Modell.
    "PRUEF_NO_GO": [
        dict(ziel="bauen", achse="keine", slot="", zaehler="inhalt",
             terminal=False, richtung=""),
        dict(ziel="bauen", achse="modell", slot="bauer", zaehler="inhalt",
              terminal=False, richtung=""),
    ],
    # Ohne EINWAND-Liste, Alt-Beleg (blockers/note) und ohne Begruendungstext
    # im Rohtext ist das Veto unbelegt (reines Parser-NO-GO, Pruefblockade):
    # tauschen statt Neubau, bestehendes Infra-Budget. Text im Rohtext zaehlt
    # seit E2 (#2221) als Beleg -> PRUEF_NO_GO; das Router-Urteil faellt am
    # Antwort-Halt des Graphen.
    "PRUEF_NO_GO_UNBELEGT": [
        dict(ziel="pruefen", achse="modell", slot="pruefer", zaehler="infra",
             terminal=False, richtung=""),
        dict(ziel="pruefen", achse="modell", slot="pruefer", zaehler="infra",
             terminal=False, richtung=""),
    ],
    # Der Code hat sich nicht geaendert — neu bauen waere sinnlos. Problem ist
    # die AUSDRUCKSFORM des Pruefers (gegencheck.py:300-301).
    "PRUEF_UNPARSBAR": [
        dict(ziel="pruefen", achse="effort", slot="pruefer", zaehler="inhalt",
             terminal=False, richtung="hoch"),
        dict(ziel="pruefen", achse="modell", slot="pruefer", zaehler="inhalt",
             terminal=False, richtung=""),
    ],
    # #4822 W-FIX-12: dasselbe Modell erneut starten verbraucht nur Infra.
    # Direkt tauschen, ohne Infra-Anrechnung; max_modell_wechsel bleibt wirksam.
    "PRUEF_ANTWORT_ZU_LANG": [
        dict(ziel="pruefen", achse="modell", slot="pruefer", zaehler="",
             terminal=False, richtung=""),
    ],
    # Belegte Gegenevidenz gegen blindes Hochschalten: gpt-5.4-mini lief bei
    # xhigh in einen Timeout, glm-5-turbo war als Bauer flaky (Juli-Messung).
    # Bei Zeitueberschreitung ist HOEHER die falsche Richtung.
    "PRUEF_INFRA_TIMEOUT": [
        dict(ziel="pruefen", achse="effort", slot="pruefer", zaehler="infra",
             terminal=False, richtung="runter"),
        dict(ziel="pruefen", achse="modell", slot="pruefer", zaehler="infra",
             terminal=False, richtung=""),
    ],
    # Ein fehlendes Binary (adapter_exit 5) heilt nicht durch Wiederholen.
    "PRUEF_INFRA_FEHLT": [
        dict(ziel="ende", achse="keine", slot="", zaehler="infra",
             terminal=True, richtung=""),
    ],
    # #3236: no alternative checker/model can repair Git/Node/report failures.
    # Existing FEHLT covers missing model binaries only; SONST retries audits.
    "PRUEF_INFRA_ROT_TOR": [
        dict(ziel="ende", achse="keine", slot="", zaehler="infra",
             terminal=True, richtung=""),
    ],
    # Eine Panne ist kein inhaltlicher Fehler — erst identisch wiederholen,
    # dann Pruefer tauschen. Zaehlt auf "infra", nicht auf "inhalt".
    "PRUEF_INFRA_SONST": [
        dict(ziel="pruefen", achse="keine", slot="", zaehler="infra",
             terminal=False, richtung=""),
        dict(ziel="pruefen", achse="modell", slot="pruefer", zaehler="infra",
             terminal=False, richtung=""),
    ],
    # Das Pruef-Werkzeug hat seine innere Ersatz-Kette bereits beendet.
    # Kein eigener Graph-Ersatz danach: der Ausfall bleibt, ein Mensch entscheidet.
    "PRUEF_INFRA_LIMIT": [
        dict(ziel="ende", achse="keine", slot="", zaehler="",
             terminal=True, richtung=""),
    ],
    "PRUEF_INFRA_SERVER": [
        dict(ziel="pruefen", achse="keine", slot="", zaehler="infra",
             terminal=False, richtung=""),
        dict(ziel="pruefen", achse="modell", slot="pruefer", zaehler="infra",
             terminal=False, richtung=""),
    ],
    "PRUEF_LEERLAUF": [
        dict(ziel="pruefen", achse="keine", slot="", zaehler="infra",
             terminal=False, richtung=""),
        dict(ziel="pruefen", achse="modell", slot="pruefer", zaehler="infra",
             terminal=False, richtung=""),
    ],
    "PRUEF_INFRA_TRANSIENT": [
        dict(ziel="pruefen", achse="keine", slot="", zaehler="infra",
             terminal=False, richtung=""),
        dict(ziel="pruefen", achse="modell", slot="pruefer", zaehler="infra",
             terminal=False, richtung=""),
    ],
    # Der Geheimnis-Riegel (gegencheck.py:312) ist ein P0-Ereignis. Ein
    # Wiederholen waere ein zweiter Versuch, an Geheimnisse zu kommen.
    "PRUEF_SECRET": [
        dict(ziel="ende", achse="keine", slot="", zaehler="",
             terminal=True, richtung=""),
    ],
    # #3236 E22, Befund 140: Sperren heilt kein Modellwechsel. Erneut testen;
    # der bestehende Infra-Deckel beendet erfolglose Wiederholungen laut.
    "TEST_INFRA": [
        dict(ziel="testen", achse="keine", slot="", zaehler="infra",
             terminal=False, richtung=""),
    ],
    "TEST_ROT": [
        dict(ziel="bauen", achse="keine", slot="", zaehler="inhalt",
             terminal=False, richtung=""),
        dict(ziel="bauen", achse="modell", slot="bauer", zaehler="inhalt",
             terminal=False, richtung=""),
    ],
    # Der Stempel ist veraltet — KEIN Fehler, sondern ein ungueltiges Urteil.
    # Verbraucht kein Eskalations-Kontingent, hat aber einen eigenen Deckel
    # (max_stale), sonst kreist der Lauf endlos bei wanderndem HEAD.
    "TEST_STALE": [
        dict(ziel="testen", achse="keine", slot="", zaehler="stale",
             terminal=False, richtung=""),
        dict(ziel="testen", achse="keine", slot="", zaehler="stale",
             terminal=False, richtung=""),
    ],
    # Der Bau kam gar nicht zustande; hier ist Hochschalten die richtige erste
    # Antwort. ACHTUNG: die Bau-Denkstufe ist in W-GRAPH-5 BEWUSST NICHT
    # verdrahtet (ROUTER-NACHTRAG N5) — siehe `_bau_effort_hinweis()`.
    # Eine verlorene Quittung ist kein inhaltlicher Fehler am Code.
    # Beide Stufen wechseln sofort das gerade gescheiterte Bau-Modell.
    "BAU_ENVELOPE": [
        dict(ziel="bauen", achse="modell", slot="bauer", zaehler="infra",
             terminal=False, richtung=""),
        dict(ziel="bauen", achse="modell", slot="bauer", zaehler="infra",
             terminal=False, richtung=""),
    ],
    # #6048: ein nativer Waechter-Ausfall ist kein Modell-/Inhaltsfehler.
    # Die laufweite Wiederhol-Grenze steht vor den allgemeinen Budgets.
    "BAU_WERKZEUG_AUSFALL": [
        dict(ziel="bauen", achse="keine", slot="", zaehler="infra",
             terminal=False, richtung=""),
    ],
    "BAU_FEHLER": [
        dict(ziel="bauen", achse="effort", slot="bauer", zaehler="inhalt",
             terminal=False, richtung="hoch"),
        dict(ziel="bauen", achse="modell", slot="bauer", zaehler="inhalt",
             terminal=False, richtung=""),
    ],
    # W-KONT-4-INTEG (B1): das Bau-Konto ist belegt leer (build.py Exit 7) —
    # bauer-seitig: SOFORT das Modell
    # wechseln, nie das leere Konto wiederholen, NICHT als Baufehler zaehlen.
    # Eigener Zaehler "kontingent", NUR Anzeige (W-KONT-BAUSCHLEIFE-1, B3 /
    # Ruecknahme von Entscheidung 6 A, Hans 2026-10-06): ein leeres Konto ist
    # nie ein Abbruchgrund — das Ende
    # kommt aus dem endlichen Konto-Pool von build.py (BAU_KEIN_MODELL).
    "BAU_KONTINGENT": [
        dict(ziel="bauen", achse="modell", slot="bauer", zaehler="kontingent",
             terminal=False, richtung=""),
    ],
    # W-KONT-GRAPH-B1-SECRET-1: Bau-Exit 4 (build.py:176, Adapter-Exit 3) ist
    # der Geheimnis-Riegel — vor dem Senden oder auf der Modell-Ausgabe. Wie
    # beim Pruef-Riegel (gegencheck.py:312) ist ein Wiederholen ein zweiter
    # Versuch, an Geheimnisse zu kommen: terminal, kein weiterer Bau-Lauf.
    "BAU_SECRET": [
        dict(ziel="ende", achse="keine", slot="", zaehler="",
             terminal=True, richtung=""),
    ],
    # #1528: der Bauer hat mit gueltiger Quittung `files: []` + Bericht gemeldet
    # (nichts zu aendern / nicht erfuellbar), ohne belegten Werkzeug-Ausfall
    # und ohne leer+Runden-Commit. Kein Werkzeug-Fehler: terminal,
    # der Router/Hans entscheidet.
    "BAU_MELDUNG": [
        dict(ziel="ende", achse="keine", slot="", zaehler="",
             terminal=True, richtung=""),
    ],
    # W-FIX-2 #4779: bereits gelaufenen Test werten, kein zweiter Testlauf.
    "NACHBAU_LEER": [
        dict(ziel="ende", achse="keine", slot="", zaehler="",
             terminal=False, richtung=""),
    ],
    "BAU_KEIN_MODELL": [
        dict(ziel="ende", achse="keine", slot="", zaehler="",
             terminal=True, richtung=""),
    ],
    # Fail-closed: was nicht klassifiziert ist, wird nicht behandelt.
    "UNBEKANNT": [
        dict(ziel="ende", achse="keine", slot="", zaehler="",
             terminal=True, richtung=""),
    ],
    # GRUEN ist kein Fehlschlag: kein Wiederhol-Sprung, dafuer Rueckstufung (A1.8).
    "GRUEN": [
        dict(ziel="ende", achse="keine", slot="", zaehler="",
             terminal=False, richtung=""),
    ],
}


def _baue_reaktionen(roh):
    """dict-of-lists -> dict[Situation, tuple[Reaktion, ...]], fail-closed geprueft."""
    namen = {s.value for s in Situation}
    fehlend = namen - set(roh)
    if fehlend:
        raise ValueError(
            "Reaktions-Tabelle unvollstaendig: keine Zeile fuer %s"
            % ", ".join(sorted(fehlend))
        )
    out = {}
    for name, zeilen in roh.items():
        if name not in namen:
            raise ValueError(
                "Reaktions-Tabelle: unbekannte Situations-Art %r "
                "(erlaubt: %s)" % (name, ", ".join(sorted(namen)))
            )
        if not zeilen:
            raise ValueError("Reaktions-Tabelle: %s hat keine Stufe" % name)
        stufen = []
        for i, z in enumerate(zeilen, start=1):
            if z.get("ziel") not in ZIELE:
                raise ValueError(
                    "Reaktions-Tabelle %s Stufe %d: ziel=%r unbekannt (erlaubt: %s)"
                    % (name, i, z.get("ziel"), "|".join(ZIELE))
                )
            if z.get("achse") not in ACHSEN:
                raise ValueError(
                    "Reaktions-Tabelle %s Stufe %d: achse=%r unbekannt (erlaubt: %s)"
                    % (name, i, z.get("achse"), "|".join(ACHSEN))
                )
            if z.get("slot", "") not in SLOTS:
                raise ValueError(
                    "Reaktions-Tabelle %s Stufe %d: slot=%r unbekannt (erlaubt: %s)"
                    % (name, i, z.get("slot"), "|".join(x or "''" for x in SLOTS))
                )
            if z.get("zaehler", "") not in ZAEHLER:
                raise ValueError(
                    "Reaktions-Tabelle %s Stufe %d: zaehler=%r unbekannt (erlaubt: %s)"
                    % (name, i, z.get("zaehler"), "|".join(x or "''" for x in ZAEHLER))
                )
            if z.get("richtung", "") not in RICHTUNGEN:
                raise ValueError(
                    "Reaktions-Tabelle %s Stufe %d: richtung=%r unbekannt (erlaubt: %s)"
                    % (name, i, z.get("richtung"),
                       "|".join(x or "''" for x in RICHTUNGEN))
                )
            stufen.append(Reaktion(
                ziel=z["ziel"], achse=z["achse"], slot=z.get("slot", ""),
                zaehler=z.get("zaehler", ""), terminal=bool(z.get("terminal", False)),
                richtung=z.get("richtung", ""),
            ))
        out[Situation(name)] = tuple(stufen)
    return out


REAKTIONEN = _baue_reaktionen(DEFAULT_REAKTIONEN)


# =========================================================================== #
# A1.4c — Denkstufen-Leiter JE CLI (die Vokabulare sind belegt verschieden)
# =========================================================================== #
#: OpenCode: `--variant minimal|low|high|max` (cli_adapter.py:121-122).
#: Claude:   `--effort medium|xhigh|max`
#:           (docs/referenz/REFERENZ_SYS-BENCH-01_CLI-Betrieb.md:16).
#: agy:      `--thinking-level low|medium|high` (`agy --help`, B8).
#: Ein Wert, der nicht in der Leiter der ZIEL-CLI steht, wird ABGELEHNT
#: (ValueError) — nie still weggelassen (P0 "keine stillen Limits").
EFFORT_LEITER = {
    "opencode": ("minimal", "low", "high", "max"),
    "claude": ("medium", "xhigh", "max"),
    "agy": ("low", "medium", "high"),
    # E0 M1, Pi 1.4.0: all seven levels; unsupported values fail before run.
    "pi": ("off", "minimal", "low", "medium", "high", "xhigh", "max"),
}

def regel_denkstufe(cli, model, *, leiter=None):
    """Regel feedback_denkstufen_pruefer: medium, DeepSeek high, Sol low.

    Der Startname bestimmt bei agy die Stufe. Ohne Policy darf nur fehlendes
    medium still ausweichen. Mit expliziter Policy-Leiter gilt laut die
    naechsthoehere vorhandene Sprosse, sonst die hoechste. Keine Prozesse.
    """
    if cli not in EFFORT_LEITER:
        pruefe_effort(cli, None)
    import model_registry  # noqa: PLC0415
    model = model_registry.startname(model)
    basis = str(model or "").rsplit("/", 1)[-1].lower()
    fam, _quelle = model_registry.hersteller(model)
    if cli == "agy" and basis.rsplit("-", 1)[-1] in EFFORT_LEITER[cli]:
        wert = basis.rsplit("-", 1)[-1]
    elif fam == "deepseek" or basis.startswith("deepseek-"):
        wert = "high"
    elif re.fullmatch(r"gpt-\d+(?:\.\d+)*-sol(?:-.+)?", basis):
        wert = "low"
    else:
        wert = "medium"
    policy_leiter = leiter is not None
    leiter = tuple(EFFORT_LEITER[cli] if leiter is None else leiter)
    if not leiter:
        raise ValueError("Effort: leere Leiter fuer %s" % cli)
    for sprosse in leiter:
        pruefe_effort(cli, sprosse)
    if wert not in leiter and (wert == "medium" or policy_leiter):
        rang = ("off", "minimal", "low", "medium", "high", "xhigh", "max")
        hoeher = [s for s in leiter if rang.index(s) > rang.index(wert)]
        ersatz = min(hoeher, key=rang.index) if hoeher else max(leiter, key=rang.index)
        if policy_leiter:
            sys.stderr.write("[eskalation] Regel-Denkstufe %s fehlt in Leiter %s fuer %s/%s; verwende %s.\n"
                             % (wert, "|".join(leiter), cli, model, ersatz))
        wert = ersatz
    return pruefe_effort(cli, wert)


def pruefe_effort(cli, wert):
    """Wert gegen die Leiter der Ziel-CLI pruefen. Ungueltig -> ValueError.

    Bewusst KEIN stiller Drop und KEINE stille Umdeutung: ein fuer OpenCode
    gueltiger Wert ("low") an einem Claude-Slot ist ein Fehler, kein Detail.
    """
    leiter = EFFORT_LEITER.get(cli)
    if leiter is None:
        raise ValueError(
            "Effort: unbekannte CLI %r (bekannt: %s)"
            % (cli, ", ".join(sorted(EFFORT_LEITER)))
        )
    if wert not in leiter:
        raise ValueError(
            "Effort: Wert %r gehoert nicht zur Leiter der CLI %r (%s) — "
            "abgelehnt statt still weggelassen."
            % (wert, cli, "|".join(leiter))
        )
    return wert


def effort_wert(cli, stufe, richtung, *, model=None, leiter=None, start=None):
    """Sprosse der Denkstufen-Leiter fuer `cli` auf `stufe` in `richtung`.

    stufe 1/2 = 1/2 Sprossen weg vom Startwert. "runter" senkt (Timeout-Fall),
    "hoch" hebt. An den Enden wird geklemmt — die geklemmte Sprosse ist im
    `grund` sichtbar, also kein stilles Limit.
    """
    policy_leiter = leiter
    leiter = tuple(leiter if leiter is not None else EFFORT_LEITER[cli])
    if start is None:
        start = regel_denkstufe(cli, model, leiter=policy_leiter)
    if start not in leiter:
        raise ValueError(
            "Effort-Startwert %r nicht in der Leiter der CLI %r (%s)"
            % (start, cli, "|".join(leiter))
        )
    idx = leiter.index(start)
    schritt = int(stufe)
    if richtung == "runter":
        idx -= schritt
    elif richtung == "hoch":
        idx += schritt
    idx = max(0, min(len(leiter) - 1, idx))
    return leiter[idx]


# =========================================================================== #
# A1.4b — Namens-Resolver
# =========================================================================== #
#: Wieviele nicht belegte Hersteller in der Sammelmeldung namentlich auftauchen.
#: Wert + Konsequenz wie in `gegencheck.RECHERCHE_MELDUNG_MAX`: die Zahl ist
#: vollstaendig, die Namensliste gekuerzt — eine Zeile je Modell waere eine
#: Fehler-Flut, die niemand liest.
RECHERCHE_MELDUNG_MAX = 8


# =========================================================================== #
# A1.4 — Modellwahl
# =========================================================================== #
def _kategorie_text(cli, model):
    """Kurztext der Hand-Kategorie fuer den Grund-Text (Beleg statt toter Messung)."""
    try:
        if str(_HERE) not in sys.path:
            sys.path.insert(0, str(_HERE))
        import pruefer_rotation                              # noqa: PLC0415
        import modellkarte                                   # noqa: PLC0415
        kat = pruefer_rotation._kategorie_quelle().get((cli, model)) or {}
        # Rang-Label aus der EINEN Quelle invertieren, kein zweiter Hardcode:
        label_je_rang = {v: k for k, v in modellkarte._RANG_MAP.items()}
    except Exception:                                        # noqa: BLE001
        return "Kategorie unbekannt"
    if not kat:
        return "Kategorie unbekannt"
    teile = ["Kategorie %s" % label_je_rang.get(kat.get("rang"), "ohne")]
    if kat.get("einsatz"):
        teile.append("Einsatz %s" % kat["einsatz"])
    if kat.get("abgestellt"):
        teile.append("abgestellt")
    return ", ".join(teile)


def _rufbare_modelle(kandidaten_fn=None, melder=None):
    """[(cli, model)] — woher die Eskalation ihre Adressen nimmt (W6/S6.1+S6.2).

    BIS W6 kam die Liste aus einer Stammliste samt Messdaten — und die
    Aufruf-Schreibweise aus einer Handliste
    mit drei Eintraegen. Zwei Tore hintereinander, die beide nichts
    mit Eignung zu tun haben: ein Modell ohne Stammlisten-Eintrag fiel heraus,
    bevor Messstatus, Gate und Note ueberhaupt geprueft wurden, und ein Modell
    ohne Handeintrag fiel danach heraus.

    WAS DAS PRAKTISCH BEDEUTETE, gemessen in W5: bei drei Eintraegen gibt es je
    Anbieter-Familie genau EIN Modell. Nimmt man das gerade ausgefallene heraus,
    bleibt keines uebrig — ein echter Pruefer-Tausch war auf dem Graph-Weg damit
    unmoeglich, und der Automat brach ehrlich ab. Genau das loest W6.

    Die Adressen kommen aus derselben Zugangs-Registry, die schon der
    Pflicht-Gegencheck benutzt (`model_registry.alle_kandidaten`, W3/S3.1+S3.6).
    Ein Registry-Ausfall liefert bewusst eine leere Menge: ein eingefrorener
    Rueckfall koennte gesperrte oder verschwundene Modelle nennen. Die Aufrufer
    halten ueber ihren vorhandenen Leere-Kandidaten-Pfad laut und fail-closed an.

    W4'-Nachzug (Audit-Fund gpt-5.6-sol): der Abruf wird vorher genau EINMAL
    wiederholt — dieselbe Policy, die W4' im Pruefer-Pfad
    (`gegencheck.waehle_pairing`) gebaut hat. Weder Ausnahme noch leere Liste
    beweisen, dass die Registry dauerhaft tot ist (transienter Aussetzer); sie
    beweisen aber auch keine sichere Kandidatenmenge. Deshalb: ein Retry, dann
    lauter Halt — symmetrisch in beiden Pfaden, kein eingefrorenes Ersatzmodell.
    """
    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    roh = []
    for versuch in (1, 2):
        try:
            if kandidaten_fn is None:
                import model_registry                         # noqa: PLC0415
                kandidaten_fn = model_registry.alle_kandidaten
            roh = list(kandidaten_fn() or [])
            fehler = "leere Zugangsliste"
        except Exception as exc:                              # noqa: BLE001
            roh = []
            fehler = "%s: %s" % (type(exc).__name__, exc)
        if roh:
            break
        if versuch == 1:
            melder("[eskalation] WARNUNG: Zugangsliste nicht auswertbar (%s) — "
                   "einmaliger Retry; kein eingefrorenes Ersatzmodell." % fehler)
        else:
            melder("[eskalation] FEHLER: Zugangsliste auch nach Wiederholung "
                   "nicht auswertbar (%s) — fail-closed ohne Kandidaten; kein "
                   "eingefrorenes Ersatzmodell." % fehler)
    if not roh:
        return []
    return [(k.get("cli"), k.get("model")) for k in roh]


def _zen_reserve_default():
    """Lazy-Default fuer die Zen-Notfall-Reserve (E3): model_registry.zen_reserve_kandidaten.

    Getrennt gehalten, damit Tests die Reserve ueber `reserve_fn=` injizieren
    koennen (die echte Reserve loest ihre Familie katalog-abhaengig auf).
    """
    import model_registry                                     # noqa: PLC0415
    return model_registry.zen_reserve_kandidaten()


#: Tokens und Praedikat ausschliesslich aus der gemeinsamen Modellkarte.
from modellkarte import BAU_FREIGABEN, LAUF_ROLLEN_FREIGABEN, hat_bau_freigabe
PRUEF_FREIGABEN = LAUF_ROLLEN_FREIGABEN["pruefer"]
ROLLEN_FREIGABEN = dict(LAUF_ROLLEN_FREIGABEN)
PRUEF_FREIGABE_MARKE = "[eskalation] PRUEF-FREIGABE"

#: Kennung der lauten Meldungen des Bau-Freigabe-Filters. Der Ersatzbauer-Pfad in
#: `_entscheide_kern` erkennt daran, DASS der Filter gegriffen hat, und nennt die
#: wahre Ursache im Abbruch-Grund (statt "belegt untauglich").
BAU_FREIGABE_MARKE = "[eskalation] BAU-FREIGABE"


def _bau_freigabe_quelle():
    """Rollen-neutral: {(cli, model): frozenset(freigabe)} aus der Hand-Kategorisierung.

    Naht fuer Tests (Muster `build._bau_karte`). BEWUSST NICHT ueber das
    fail-soft `pruefer_rotation._kategorie_quelle` (das bei Ausfall `{}` liefert
    und nur die Kuratierung verliert): eine Erlaubnis-Frage darf einen Lese-
    Ausfall nicht von "niemand ist freigegeben" ununterscheidbar machen. Diese
    Funktion WIRFT bei unlesbarer Karte; `kandidaten` faengt das und geht laut
    fail-closed (leere Menge der betroffenen Rolle).
    """
    if str(_HERE) not in sys.path:
        sys.path.insert(0, str(_HERE))
    import modellkarte                                        # noqa: PLC0415
    return {schluessel: urteil["freigabe"]
            for schluessel, urteil in modellkarte.kategorie_quelle().items()}


# Standard-Kartenquelle zum Erkennen eingespeister Karten (#3299). Der Betrieb
# ersetzt `_bau_freigabe_quelle` nie; nur Tests tauschen es aus (monkeypatch).
_BAU_FREIGABE_QUELLE_STANDARD = _bau_freigabe_quelle


def _karte_eingespeist():
    """True, wenn Freigabe- oder Pruef-Karte nicht aus der Standard-Quelle stammt."""
    return (_bau_freigabe_quelle is not _BAU_FREIGABE_QUELLE_STANDARD
            or gegencheck._karte_eingespeist())


def pruef_einwand_wertungen(finding, stufe):
    """Je Einwand seine echte Klasse und Bindung (paralleles GC-Report-Schema).

    Fehlende Klassen sind laut konservativ Kern; keine finding-weite Bindung
    auf einzelne, moeglicherweise gemischte Einwaende uebertragen.
    W-AR-8: was in `unter_schwelle` steht, ist nicht bindend — auch ein von
    der Gegenpruefung gestrichener Einwand.
    """
    from pruef_stufe import bindet, klasse_normalisieren
    klassen = finding.get("einwand_klassen", [])
    nicht_bindend = {str(e.get("einwand")) for e in (finding.get("unter_schwelle") or [])
                     if isinstance(e, dict)}
    werte = []
    for i, text in enumerate(finding.get("einwaende", [])):
        k = klassen[i] if i < len(klassen) else {}
        klasse = klasse_normalisieren(k.get("klasse"))
        klasse_text = klasse
        if k.get("klasse_quelle") != "pruefer":
            klasse_text += ", vom Prüfer nicht genannt"
        werte.append({"einwand": text, "klasse": klasse, "klasse_text": klasse_text,
                      "bindend": bindet(klasse, stufe) and text not in nicht_bindend})
    return werte


def pruef_urteile(bericht, eskalation_log, *, aktuell_im_log=False):
    """Reine, vollstaendige Urteilsbilanz; Ausfaelle werden nicht gezaehlt.

    Bericht und Historie sind optionale Felder alter Graph-Checkpoints.
    Beim Entscheiden ist die aktuelle Lage noch NICHT im Log. Erst der
    Abbruchknoten uebergibt aktuell_im_log=True nach dessen Fortschreibung.
    Log-Zeilen tragen die ueber urteil_art belegten Fehlerurteile je Finding.
    Auch Infra-Lagen koennen echte Urteile enthalten. Bei alten Checkpoints
    ohne Einzelbilanz werden NO_GO, UNPARSBAR und NO_GO_UNBELEGT unter ihrem
    damaligen Lagenamen genannt: die Lage ist die einzige Information und kann
    mehrdeutig sein. Lieber nennen als ein moegliches Urteil verschweigen.
    """
    eintraege, arten = [], []
    hat_go = hat_besonderen_ausfall = False
    if isinstance(bericht, dict):
        for feld, verworfen in (("findings", False), ("verworfene_befunde", True)):
            for idx, f in enumerate(bericht.get(feld, [])):
                # Graph-Checkpoint/JSON-Grenze: unlesbare Eintraege sind kein Befund.
                if not isinstance(f, dict):
                    continue
                art = gegencheck.urteil_art(f)
                if art is not None:
                    arten.append(art)
                hat_besonderen_ausfall = hat_besonderen_ausfall or bool(
                    f.get("pruefblockade") or f.get("abbruch_grund")
                    or f.get("run_status") == "abgebrochen"
                    or gegencheck.ist_pruefer_leerlauf(f)[0]
                    or (f.get("adapter_exit") == 0 and f.get("returncode") != 0)
                    # #5111: antwortloser run_error, seit W1 Exit 1
                    or (f.get("adapter_exit") == 1 and f.get("returncode") != 0
                        and f.get("run_status") == "run_error"
                        and not str(f.get("raw_output") or "").strip()))
                name = "Slot %s %s/%s: " % (idx, f.get("cli"), f.get("model"))
                if art == "NO-GO":
                    werte = []
                    if ("pruef_stufe" in bericht
                            or bericht.get("pruef_art") in ("plan", "audit")):
                        werte = pruef_einwand_wertungen(f, bericht.get("pruef_stufe"))
                    angaben = ["Klasse %s, %s" % (w["klasse_text"],
                               "bindend" if w["bindend"] else "Bilanz (unter Schwelle)") for w in werte]
                    text = "NO-GO"
                    if angaben:
                        text += " (" + "; ".join(angaben) + ")"
                    if f.get("returncode") != 0:
                        text += " — Lauf unsauber, returncode %s" % f.get("returncode")
                    if werte:
                        # Keine neue Textgrenze: jeder Einwand bleibt zusammen
                        # mit seiner Klasse und Bindung vollstaendig lesbar.
                        text += " — Einwände: " + "; ".join(
                            "%s [Klasse %s, %s]" % (
                                w["einwand"], w["klasse_text"],
                                "bindend" if w["bindend"] else "Bilanz (unter Schwelle)")
                            for w in werte)
                elif art == "UNPARSBAR":
                    text = "UNPARSBAR"
                elif (f.get("adapter_exit") == 0 and f.get("returncode") == 0
                      and f.get("verdict") == "GO" and not f.get("pruefblockade")
                      and not f.get("abbruch_grund") and f.get("run_status") != "abgebrochen"):
                    text = "GO"
                    hat_go = True
                else:
                    if f.get("pruefblockade"):
                        grund = "; ".join(f["pruefblockade"])
                    elif f.get("abbruch_grund"):
                        grund = f["abbruch_grund"]
                    elif gegencheck.ist_pruefer_leerlauf(f)[0]:
                        grund = gegencheck.ist_pruefer_leerlauf(f)[1]
                    elif f.get("note"):
                        grund = f["note"]
                    else:
                        grund = "adapter_exit %s, returncode %s" % (f.get("adapter_exit"), f.get("returncode"))
                    text = "Prüfer-Ausfall (%s)" % grund
                if verworfen:
                    text += " (verworfener Versuch)"
                eintraege.append(name + text)
    zaehler = {}
    historie = eskalation_log or []
    if aktuell_im_log:
        historie = historie[:-1]
    for e in historie:
        if "pruef_urteil_arten" in e:
            arten_log = e["pruef_urteil_arten"]
        else:
            # Systemgrenze: gespeicherter Checkpoint aus aelterem Code-Stand.
            # Die alte Lage kann auch einen Ausfall meinen; wir nennen sie
            # dennoch unter ihrem eigenen Namen, statt ein moegliches NO-GO
            # zu verdecken. Ein vorhandenes (auch leeres) Einzelurteil-Feld
            # hat dagegen immer Vorrang und wird nie aus der Lage ergaenzt.
            alte_urteile = {Situation.PRUEF_NO_GO.value,
                            Situation.PRUEF_UNPARSBAR.value,
                            Situation.PRUEF_NO_GO_UNBELEGT.value}
            lage = e.get("situation")
            if lage in alte_urteile:
                zaehler[lage] = zaehler.get(lage, 0) + 1
            continue
        for art in arten_log:
            if art in ("NO-GO", "UNPARSBAR"):
                name = "PRUEF_NO_GO" if art == "NO-GO" else "PRUEF_UNPARSBAR"
                zaehler[name] = zaehler.get(name, 0) + 1
    return {"eintraege": eintraege, "frueher": zaehler,
            "urteil_arten": arten, "hat_urteil": bool(arten or zaehler),
            "anzeigen": bool(arten or zaehler or hat_go or hat_besonderen_ausfall)}


def pruef_urteile_text(bilanz):
    """Gemeinsamer Befund-Satz fuer Terminal-Grund und Graph-Deutung."""
    teile = []
    if bilanz["anzeigen"] and bilanz["eintraege"]:
        teile.append("Urteile der Prüfer: " + " | ".join(bilanz["eintraege"]))
    if bilanz["frueher"]:
        teile.append("Frühere Urteile dieses Laufs: " + ", ".join(
            "%d× %s" % (n, s) for s, n in bilanz["frueher"].items()))
    return ". ".join(teile)


def kandidaten(rolle, ausschluss_familien=(), *, kandidaten_fn=None,
               melder=None, rotation_pfad=None,
               zen_reserve=False, reserve_fn=None, pruef_art=None, freigabe_fn=None,
               kontingent=None, statistik=None, pruefer_eingaben=None):
    """Eskalations-Ziele fuer `rolle` ("pruefer"|"bauer"|"prozess"), bester zuerst.

    SYS-BAUMODELLWAHL-01 Welle B (E1): `rolle="prozess"` ist der Auswahl-Slot fuer
    dispatchte Prozessarbeit (recon/konzept/audit/sonstige), die der Router bisher
    fest an native Claude-Subagenten gab. Der Slot bringt KEINE zweite Rotations-
    Mechanik mit (Ein-Werkzeug): er benutzt dieselbe `pruefer_rotation.sortiere`,
    die seit SYS-MODELLKARTE-01 W2 rollen-neutral nach dem Kategorie-Rang ordnet
    (es gibt keine rollen-spezifische Mess-Note mehr).
    Fuer "prozess" bedeutet das: reine Modell-Pool-Ordnung (Konzept §2b) — genau
    die gewollte Modellflexibilitaet, keine eigene Guete-Achse.

    SYS-MODELLWAHL-01 E3: `zen_reserve=True` zieht die Zen-Notfall-Reserve
    (`reserve_fn` oder `model_registry.zen_reserve_kandidaten`) mit in die
    Kandidatenmenge — ABER nur bei antwortender Registry (Normal-Topf nicht leer);
    ein toter Read bleibt fail-closed OHNE Reserve. Der Aufrufer setzt das erst,
    wenn der Normal-Topf nach Familien-Ausschluss erschoepft ist; die Reserve
    durchlaeuft dieselbe Fremdheits-/Unbelegt-Pruefung (kein Regel-Bypass).
    Default False = byte-gleich zum bisherigen Verhalten.

    DIE MODELLWAHL LIEST KEINE MESS-WERTUNG (W-LANGFUSE-WERTUNG-ABBAU-1 E1).
    Sie sortiert nur nach Kontingent-Sperre, `abgestellt`, Hand-Kategorie,
    weichem Einsatz-Vorzug und Name (`pruefer_rotation.sortiere`) und schliesst
    nichts wegen Messung aus (Hans-Leitsatz 2026-08-06: "Alle Modelle werden
    einbezogen"). Die frueheren Beleg-Felder `tier`, `warnung`, `wert`,
    `rang_stufe` gibt es nicht mehr.
    Ausnahme nur zur Anzeige: modell_hinweise.json wird als Hinweis-Zeile
    gemeldet; die Reihenfolge entsteht weiter allein aus pruefer_rotation.sortiere
    (W3-E2, #3451). Hinweise schliessen nichts aus.

    FUER ALLE ROLLEN BLEIBEN GENAU ZWEI WERTUNGS-FREIE AUSSCHLUESSE, beide
    Fremdheits- und keine Wertungs-Fragen: ein Modell **ohne belegten Hersteller**
    (`familie() is None` — nie "vermutlich fremd") und ein Modell aus einer
    Familie in `ausschluss_familien`.

    E3 (SYS-MODELLWAHL-NEU-01 W-MW-2): dazu tritt der Kontingent-Ausschluss —
    ein Konto mit Status `leer` (`kontingent_stand.bewerte`) wird uebersprungen
    und in `statistik["kontingent_leer"]` gemeldet. `kontingent=None` liest den
    Stand selbst, `False` liest nicht, sonst wird der hineingereichte Stand
    benutzt. `ungewiss`+`hinten` bleibt waehlbar und bekommt `kontingent_hinten`.

    FUER `bauer` UND `pruefer` KOMMT EIN DRITTER DAZU (W-MODELLEINSATZ-BAUENTZUG-1,
    Hans-Entscheid 2026-10-04, Audit-NO-GO gpt-6.1-sol): ein Modell **ohne
    Bau-Freigabe** in der Handliste (`bau` oder `bau-aufsicht`, dieselbe
    Definition wie `build.py:1189-1191`; fehlender Karten-Eintrag = keine
    Freigabe) ist kein Bau-Ziel. Das ist eine ERLAUBNIS-Frage, keine Wertung und
    KEIN cli-/Modell-Vorzug: unter den freigegebenen Modellen bleibt die
    Reihenfolge exakt die von `sortiere` (Hans-Entscheid 2026-08-28 "kein Modell
    bevorzugt/benachteiligt" unberuehrt). Der Filter sitzt HIER und nicht beim
    Aufrufer, weil sowohl der Ersatzbauer-Pfad (`_entscheide_kern`, Slot bauer)
    als auch die Graph-Erstwahl (`graph_prototype_w_graph2.erstwahl`) diese
    Funktion direkt rufen und `[0]` als Bau-Modell nehmen. Der Ausschluss ist
    LAUT (`BAU_FREIGABE_MARKE`); ist die Karte unlesbar, ist die Bauer-Menge leer
    (fail-closed, laut) — nie ein Rueckfall auf ein Modell ohne Freigabe.
    Pruefer brauchen analog die Freigabe `gegencheck.STANDARD_FREIGABE`.
    Nur `prozess` ist NICHT betroffen und liest die Karte nicht.

    Die Rangfolge selbst steht EINMAL im Repo (`pruefer_rotation.sortiere`) und
    wird hier benutzt, nicht nachgebaut — sonst drifteten der direkte Pruef-Weg
    (W5) und der Graph-Weg (W6) mit der Zeit auseinander.
    """
    if rolle not in ("pruefer", "bauer", "prozess"):
        raise ValueError(
            "kandidaten: rolle=%r unbekannt (pruefer|bauer|prozess)" % rolle)
    aus = set(ausschluss_familien or ())

    melder = melder or (lambda text: sys.stderr.write(text + "\n"))
    # Die EINE Filter-Schleife aller Wege. `pruefer_eingaben` (Pruef- und
    # Kontra-Lauf, `gegencheck.kandidaten_pruefer`) liefert zusaetzliche
    # Filter-Werte; ohne sie gelten die Vorgaben des Eskalations-Ziels.
    e = pruefer_eingaben
    marke = "[eskalation]" if e is None else "[gegencheck]"
    wort = gegencheck.STANDARD_FREIGABE if e is None else e["freigabe"]

    # Freiwillige Diagnose-Ausgabe; Signatur und Kandidaten bleiben unveraendert.
    ausgeschlossen = []
    if statistik is not None:
        statistik["ausgeschlossen"] = ausgeschlossen
    if e is None:
        rufbare = [dict(cli=c, model=m)
                   for c, m in _rufbare_modelle(kandidaten_fn, melder)]
    else:
        rufbare = list(e["roh"])
    # E3 (SYS-MODELLWAHL-01): die Zen-Notfall-Reserve wird NUR bei antwortender
    # Registry (rufbare nicht leer) zugezogen — ein toter Read liefert [] und
    # bleibt fail-closed OHNE Reserve-Griff. Die Reserve durchlaeuft danach dieselbe
    # Fremdheits-/Unbelegt-Pruefung wie jeder Kandidat (kein Regel-Bypass).
    if zen_reserve and rufbare:
        vorhanden = {(k["cli"], k["model"]) for k in rufbare}
        for k in (reserve_fn or _zen_reserve_default)():
            paar = (k.get("cli"), k.get("model"))
            if paar not in vorhanden:
                rufbare.append(dict(cli=paar[0], model=paar[1]))
                vorhanden.add(paar)
    # Eine rollen-neutrale Quelle und ein Filter fuer beide Erlaubnis-Fragen.
    # Prozessarbeit liest die Karte nicht; unlesbar bleibt fail-closed.
    freigaben = None
    if e is not None:
        freigaben = {p: u.get("freigabe", ()) for p, u in e["karte"].items()}
    elif rolle in ROLLEN_FREIGABEN and rufbare:
        try:
            freigaben = _bau_freigabe_quelle()
        except Exception as exc:                                # noqa: BLE001
            ausgeschlossen.extend((k["cli"], k["model"], "Modellkarte unlesbar: %s" % exc)
                                  for k in rufbare)
            if rolle == "pruefer":
                melder("%s: FEHLER — Handliste nicht lesbar (%s: %s). "
                       "(fail-closed: KEIN Prüfer-Kandidat)"
                       % (PRUEF_FREIGABE_MARKE, type(exc).__name__, exc))
                return []
            melder("%s: FEHLER — Handliste nicht lesbar (%s: %s). Eine defekte "
                   "Karte ist KEINE Erlaubnis -> kein Bau-Kandidat (fail-closed), "
                   "kein Rueckfall auf ein Modell ohne Freigabe."
                   % (BAU_FREIGABE_MARKE, type(exc).__name__, exc))
            return []
    import kontingent_stand                                  # noqa: PLC0415
    stand = kontingent_stand.stand_wert(kontingent)
    stand_lesbar = bool(stand and stand.get("lesbar"))
    import pruefer_rotation
    sperren = pruefer_rotation.lies_sperren(rotation_pfad) if e is None else e["sperren"]
    gebremst = pruefer_rotation.nur_gebremste_konten(sperren)
    # #6084: belegtes Guthaben schliesst bei jeder automatischen Wahl aus; die
    # reine Gegenrechnung startet keinen Kandidaten.
    guthaben_aus = kontingent is not False if e is None else e["guthaben_aus"]
    smoke_ausschluss = e is not None and e["smoke_ausschluss"]

    # Ein Beleg-Vertrag (`gegencheck._pruef_beleg`) fuer jede Pruefer-Wahl.
    pruef_karte = None
    karte_fn = None
    if e is not None:
        pruef_karte, karte_fn = e["karte"], e["karte_fn"]
    elif rolle == "pruefer":
        # R3 (#3299): ohne Aufrufer-Art handelt es sich um Audit-Ersatz im Graphen.
        # CI-Wurzel-Fix: eingespeiste Freigabe-Karte ohne Beleg-Quelle ist die
        # Systemgrenze, der Belegleser pruefte sonst gegen die ECHTE Karte.
        beleg_art = gegencheck.FREIGABE_PRUEF_ART[pruef_art if pruef_art is not None else "audit"]
        if beleg_art is not None and not (freigabe_fn is None and _karte_eingespeist()):
            try:
                pruef_karte = gegencheck._pruefkarte()
            except Exception as exc:  # noqa: BLE001
                melder("%s: Prüf-Freigabe ohne Beleg — Modellkarte nicht lesbar: %s"
                       % (PRUEF_FREIGABE_MARKE, exc))
                return []
    beleg_marke = PRUEF_FREIGABE_MARKE if e is None else "[gegencheck] HINWEIS"

    kontingent_leer, guthaben_leer, kontingent_aus = [], [], []
    kontingent_gemeldet = set()
    roh, unbelegt, ohne_freigabe, bau_gesperrt = [], [], [], []
    sperr_nr, cli_urteile = {}, {}
    for k in rufbare:
        cli, model = k.get("cli"), k.get("model")
        # #575: eine bewusst gesperrte CLI wird von der Pruefer-Wahl nie gezogen.
        if e is not None:
            if cli not in sperr_nr:
                sperr_nr[cli] = gegencheck._gesperrt_grund(cli) if cli else None
                if sperr_nr[cli]:
                    melder("[gegencheck] übersprungen: %s gesperrt (#%s)" % (cli, sperr_nr[cli]))
            if sperr_nr[cli]:
                ausgeschlossen.append((cli, model, "CLI gesperrt (#%s)" % sperr_nr[cli]))
                continue
        fam = gegencheck.familie(model)
        if fam is None:
            # AUDIT-BLOCKER 1 (gpt-5.6-terra, 2026-08-09, angenommen): Das war
            # ein STILLER Ausschluss. Die Registry verlangt an dieser Stelle
            # ausdruecklich die laute Recherche-Meldung statt eines stillen
            # Rausfalls (model_registry.py:498-500) — und der Pflicht-Gegencheck
            # macht es seit W5 genau so. Ohne die Meldung schrumpft die
            # Eskalationsmenge unsichtbar.
            unbelegt.append("%s/%s" % (cli, model))
            ausgeschlossen.append((cli, model, "Hersteller unbelegt"))
            continue
        if fam in aus:
            ausgeschlossen.append((cli, model, "Familie ausgeschlossen: %s" % fam))
            continue  # Fremdheits-Sperre
        if freigaben is not None:
            frei = freigaben.get((cli, model), ())
            if not (hat_bau_freigabe(frei) if rolle == "bauer"
                    else wort in frei if rolle == "pruefer"
                    else ROLLEN_FREIGABEN[rolle] & set(frei)):
                # Erlaubnis-Frage beider Rollen: LAUT genannt, nicht still.
                ohne_freigabe.append("%s/%s" % (cli, model))
                ausgeschlossen.append((cli, model,
                    "keine Freigabe '%s' (Karte: %s)" % (wort, ", ".join(sorted(frei)) or "keine")
                    if rolle == "pruefer" and e is not None else
                    "keine Freigabe %s" % "/".join(sorted(ROLLEN_FREIGABEN[rolle]))))
                continue
        if e is not None and e["erlaubte_clis"] is not None and cli not in e["erlaubte_clis"]:
            grund = gegencheck._lese_cli_grund(cli, pruef_art, wahl=True)
            melder("[gegencheck] HINWEIS: %s/%s ausgeschlossen: %s" % (cli, model, grund))
            ausgeschlossen.append((cli, model, grund))
            continue
        basis = None if pruef_karte is None else pruef_karte.get((cli, model), {}).get("basismodell")
        if pruef_karte is not None:
            ok, grund = gegencheck._pruef_beleg(basis, pruef_art, wort, freigabe_fn, karte_fn)
            if not ok or grund:
                melder("%s: %s (%s/%s): %s" % (beleg_marke, basis, cli, model, grund))
            if not ok:
                ausgeschlossen.append((cli, model, grund))
                continue
        if e is not None:
            if basis and basis in e["bau_basis"]:
                bau_gesperrt.append((cli, model))
                ausgeschlossen.append(
                    (cli, model, "Bau-Modell (Basismodell %s) prüft nicht mit" % basis))
                continue
            if e["cli_filter"] is not None and cli not in cli_urteile:
                # W-PRF-Z1 E2: Faehigkeit ist Diagnose, nie ein Ausschluss.
                cli_urteile[cli] = e["cli_filter"](cli)
                if not cli_urteile[cli][0]:
                    melder("[gegencheck] HINWEIS (Prüfer-Fähigkeit): %s bleibt waehlbar; Diagnose: %s"
                           % (cli, cli_urteile[cli][1]))
                elif "Lese-Grenze unbelegt" in cli_urteile[cli][1]:
                    melder("[gegencheck] HINWEIS: %s" % cli_urteile[cli][1])
        kto = gegencheck.konto(model, cli=cli)
        leer_gesperrt = kto in sperren and kto not in gebremst
        kontingent_wert = None
        if stand_lesbar:
            kontingent_wert = kontingent_stand.bewerte(stand, cli, model, kto)
            if kontingent_wert["status"] == "leer":
                bis = kontingent_stand.zeitpunkt(kontingent_wert)
                if leer_gesperrt and (smoke_ausschluss or sperren[kto].get("grund")
                                      == pruefer_rotation.GRUND_GUTHABEN):
                    bis = kontingent_stand.zeit_wahl([
                        bis, kontingent_stand.merker_zeit(sperren[kto].get("bis"))],
                        spaeteste=True)
                if kto not in kontingent_gemeldet:
                    kontingent_gemeldet.add(kto)
                    melder(kontingent_stand.uebersprungen_meldung(
                        dict(kontingent_wert, bis=bis.isoformat())))
                    melder("%s Konto %s: Wiederwahl ab %s (Stand und Merker)."
                           % (marke, kto, kontingent_stand.bis_kurz(bis)))
                kontingent_leer.append((cli, model, fam, bis))
                ausgeschlossen.append((cli, model, "Kontingent bis %s (laut Stand leer)"
                                       % kontingent_stand.bis_kurz(bis)))
                continue
        if guthaben_aus and sperren.get(kto, {}).get("grund") == pruefer_rotation.GRUND_GUTHABEN:
            bis = kontingent_stand.merker_zeit(sperren[kto]["bis"])
            if kto not in kontingent_gemeldet:
                kontingent_gemeldet.add(kto)
                melder("%s Konto %s: Guthaben leer; Wiederwahl ab %s."
                       % (marke, kto, kontingent_stand.bis_kurz(bis)))
            eintrag = (cli, model, fam, bis)
            kontingent_leer.append(eintrag)
            guthaben_leer.append(eintrag)
            ausgeschlossen.append((cli, model, "Kontingent bis %s (Guthaben leer)"
                                   % kontingent_stand.bis_kurz(bis)))
            continue
        # #3839 E10b: der Praxis-Lauf (smoke) zieht kein Konto mit
        # unabgelaufener Kontingent-Sperre — ein Lauf auf ein nachweislich
        # leeres Konto ist bezahlter Leerlauf.
        if smoke_ausschluss and kto and leer_gesperrt:
            bis = kontingent_stand.merker_zeit(sperren[kto].get("bis"))
            if kto not in kontingent_gemeldet:
                kontingent_gemeldet.add(kto)
                melder("[gegencheck] ausgeschlossen (smoke): %s Kontingent bis %s"
                       % (kto, kontingent_stand.bis_kurz(bis)))
            ausgeschlossen.append((cli, model, "Kontingent bis %s"
                                   % kontingent_stand.bis_kurz(bis)))
            kontingent_aus.append((cli, model, fam, bis))
            continue
        # SYS-KONTINGENT-ROUTE-01: das Konto (Route/Wallet) mittragen — GEKOPPELT
        # mit `sortiere`, das `rang_gesperrt` auf `konto` abgleicht; ohne dieses
        # Feld matcht die Kontingent-Sperre ins Leere.
        eintrag = dict(k, familie=fam, konto=kto)
        if kontingent_wert is not None and kontingent_wert.get("hinten"):
            eintrag["kontingent_hinten"] = True
        roh.append(eintrag)
    if statistik is not None:
        statistik["kontingent_leer"] = list(kontingent_leer)
        statistik["guthaben_leer"] = list(guthaben_leer)
        statistik["ohne_freigabe"] = len(ohne_freigabe)
        statistik["familien"] = {k["familie"] for k in roh}
        statistik["bau_ausgeschlossen"] = list(bau_gesperrt)
        statistik["bau_basis"] = sorted(e["bau_basis"]) if e is not None else []
        statistik["kontingent_ausgeschlossen"] = list(kontingent_aus)

    if bau_gesperrt:
        melder("[gegencheck] HINWEIS: Bau-Modell %r (Basismodell %s) steht "
               "nicht zur Pruefer-Wahl — das Modell, das gebaut hat, prueft "
               "nicht mit (ausgeschlossen: %s). (SYS-FREMD-REPARATUR-01 W1 E5)"
               % (e["bau_modell"], ", ".join(sorted(e["bau_basis"])),
                  ", ".join("%s/%s" % (c, m) for c, m in bau_gesperrt)))

    if unbelegt:
        gezeigt = ", ".join(sorted(unbelegt)[:RECHERCHE_MELDUNG_MAX])
        rest = len(unbelegt) - min(len(unbelegt), RECHERCHE_MELDUNG_MAX)
        melder("%s HINWEIS: %d Modell(e) ohne belegten Hersteller "
               "stehen nicht %s — das ist eine "
               "Recherche-Frage, keine Wertung (model_registry.recherche_meldung): "
               "%s%s" % (marke, len(unbelegt),
                         "als Eskalations-Ziel zur Verfuegung" if e is None
                         else "zur Pruefer-Wahl", gezeigt,
                         " (+%d weitere)" % rest if rest else ""))

    if ohne_freigabe and e is not None:
        melder("[gegencheck] HINWEIS: %d Kandidat(en) ohne Karten-Freigabe "
               "'%s' stehen nicht zur Pruefer-Wahl; es bleiben %d "
               "Kandidat(en)." % (len(ohne_freigabe), wort, len(roh)))
    elif ohne_freigabe and rolle == "pruefer":
        melder("%s: %d Modell(e) ohne Prüf-Freigabe '%s' in der Handliste (%s) "
               "sind KEIN Prüfer-Ziel — Erlaubnis-Frage, keine Wertung; "
               "%d Kandidat(en) mit Freigabe bleiben%s"
               % (PRUEF_FREIGABE_MARKE, len(ohne_freigabe), wort,
                  ", ".join(sorted(ohne_freigabe)), len(roh),
                  "" if roh else " (fail-closed: KEIN Prüfer-Kandidat)"))
    elif ohne_freigabe and rolle == "bauer":
        # P0 "keine stillen Limits": wer mangels Bau-Freigabe kein Bau-Ziel ist,
        # wird genannt. Bleibt niemand uebrig, sagt die Meldung auch das.
        gezeigt = ", ".join(sorted(ohne_freigabe)[:RECHERCHE_MELDUNG_MAX])
        rest = len(ohne_freigabe) - min(len(ohne_freigabe), RECHERCHE_MELDUNG_MAX)
        melder("%s: %d Modell(e) ohne Bau-Freigabe in der Handliste (%s) sind "
               "KEIN Bau-Ziel — Erlaubnis-Frage, keine Wertung; %d Kandidat(en) "
               "mit Freigabe bleiben%s: %s%s"
               % (BAU_FREIGABE_MARKE, len(ohne_freigabe),
                  "/".join(sorted(BAU_FREIGABEN)), len(roh),
                  "" if roh else " (fail-closed: KEIN Bau-Kandidat)",
                  gezeigt, " (+%d weitere)" % rest if rest else ""))

    if str(_HERE) not in sys.path:
        sys.path.insert(0, str(_HERE))
    # SYS-KONTINGENT-SPERRE-01 / -ROUTE-01: gesperrte Konten werden ans Ende
    # sortiert, NICHT ausgeschlossen — sonst hebelte die Sperre die fail-closed-
    # Paarbildung aus. Was oben schon ausgeschlossen ist (Guthaben, smoke), darf
    # nicht als "nur hinten" gemeldet werden.
    smoke_konten = {gegencheck.konto(m, cli=c) for c, m, _f, _b in kontingent_aus}
    hinten = {k: v for k, v in sperren.items()
              if (e is not None and not e["guthaben_aus"]
                  or v.get("grund") != pruefer_rotation.GRUND_GUTHABEN)
              and k not in smoke_konten}
    if hinten:
        # P0 "keine stillen Limits": wer nach hinten sortiert, sagt es laut.
        melder("%s HINWEIS: %d Konto/Route(n) "
               "stehen HINTEN, nicht draussen: %s"
               % (marke, len(hinten), ", ".join(
                   "%s (%s)" % (k, "gebremst" if k in gebremst else "Kontingent-Sperre")
                   for k in sorted(hinten))))
    if e is not None and e["sortier_fn"] is not None:
        geordnet = e["sortier_fn"](roh)
    else:
        geordnet = pruefer_rotation.sortiere(roh, rolle=rolle, gesperrt=sperren)
    import modell_hinweise                                    # noqa: PLC0415
    # Die Reserve wird von gegencheck.kandidaten_pruefer neu sortiert und dort angezeigt.
    if not zen_reserve:
        modell_hinweise.melde(geordnet, rolle, marke, melder)
    return geordnet


#: Die Filter-Schleife unter eigenem Namen: die Pruefer-Reihe ruft den Kern,
#: nicht die Eskalations-Naht `kandidaten` (Zen-Reserve, Graph-Ersatz).
_filter_kern = kandidaten


class Wahl(NamedTuple):
    """Lesendes Ergebnis, auch wenn kein Modell erlaubt oder frei ist."""

    cli: Optional[str]
    model: Optional[str]
    startname: Optional[str]
    konto: Optional[str]
    denkstufe: Optional[str]
    grund: str
    ausgeschlossen: tuple[tuple[str, str, str], ...]
    kontingent_bis: object  # UTC-Zeitpunkt aus kontingent_stand, sonst None.
    # Sonst geeignetes Paar nur in diesem Aufruf versucht/ausgeschlossen,
    # sein Konto weder im Stand noch im Merker noch im Aufruf leer.
    kontingent_frueher_moeglich: bool = False


class WahlReihe(NamedTuple):
    """Die geordnete Menge einer Auswertung; `eintraege[i]` gehoert zu `wahlen[i]`."""

    wahlen: tuple
    eintraege: tuple
    leer: Wahl
    statistik: dict


def waehle(lauf_rolle, **eingaben):
    """Die erste Wahl aus `wahl_reihe()`; Argumente und Vertrag stehen dort."""
    reihe = wahl_reihe(lauf_rolle, **eingaben)
    return reihe.wahlen[0] if reihe.wahlen else reihe.leer


def wahl_reihe(lauf_rolle, *, erlaubte_programme=None, ausschluss_familien=(),
           ausgeschlossene_modelle=(), gesperrte_konten=(), konten_hart=False,
           benutzt=(), bau_modell=None, zusaetzliche_freigabe=None,
           pruef_art=None, bevorzugte_cli_nicht=None, wunsch=None,
           dauerhaft=False, kandidaten_fn=None, kontingent=False,
           rotation_pfad=None, zuletzt=(), melder=None, freigabe_fn=None,
           claude_code_review=False, freigabe_ausnahme=None,
           ausgeschlossene_basismodelle=(), gebremste_konten=(),
           leer_merker_letzter_ausweg=False, pruefer_eingaben=None):
    """Die gemeinsame lesende Wahl der Startwege, ohne Fortschreibung.

    `pruefer_eingaben` kommt nur von `gegencheck.kandidaten_pruefer`: Rohliste,
    Sperren, Karten-Quelle, Freigabe-Wort, Lese-Grenze und Kontingent-Schalter.
    Alle Filter dazu laufen in `kandidaten()`; die Aufrufer-Filter unten
    (Wunsch, Versuche, Rueckkehr-Zeit) gelten dann nicht.

    `kandidaten_fn` liefert Registry-Eintraege wie bei `kandidaten`.
    `ausgeschlossene_modelle`: Namen oder (cli, Modell)-Paare; `benutzt`: Paare.
    `ausgeschlossene_basismodelle`: dieselben Eingabeformen, sperrt alle
    Karten-Zugaenge derselben Basis; ohne Basis nur den genannten Startnamen.
    `wunsch`: ein (cli, Modell)-Paar, wird geprueft, nie ersetzt.
    `zuletzt`: Schluessel-Liste aus dem aeusseren zieh-Schloss, kein eigener Zug.
    Kontingent vorher lesen und hineinreichen; False liest nicht. None ist hier
    nicht erlaubt, weil der lesende Kern keine externe Abfrage anstossen darf.
    Rueckkehr fuer alle Rollen gleich: je sonst zulaessigem Modell die spaetere
    Stand-/ausschliessende Merker-Zeit, davon die frueheste. Aufruf-Gedaechtnis
    bleibt ausgeschlossen; ein leer gemeldetes oder vom Aufrufer ausgeschlossenes
    Konto zaehlt bei leerem Stand oder Leer-Sperr-Merker mit; bei Bau-Rollen
    auch dann, wenn sein Paar schon versucht wurde. `gebremste_konten` stellt
    nur zurueck (auch ohne schreibbaren Merker); Leer-Sperren haben Vorrang.
    `leer_merker_letzter_ausweg` behaelt gemerkt leere Konten als letzten Ausweg,
    nicht aber laut Stand oder im Aufruf leere Konten (Holdout-Ausfuehrer).
    Unlesbare Karte wirft ModellkarteError fuer alle Aufrufer; sie ist keine
    leere Wahl und darf keinen Bericht kein_modell_frei erzeugen.
    """
    import modellkarte as mk
    import model_registry as mr
    import pruefer_rotation as pr
    import kontingent_stand as ks

    if lauf_rolle not in LAUF_ROLLEN_FREIGABEN:
        raise ValueError("Unbekannte Lauf-Rolle: %s" % lauf_rolle)
    if kontingent is None and not dauerhaft:
        raise ValueError("waehle: Kontingent-Stand vorher lesen und hineinreichen")
    if lauf_rolle == "messung" and wunsch is None:
        raise ValueError("waehle: messung braucht ein Wunschmodell (wunsch)")
    if freigabe_ausnahme is not None and wunsch is None:
        raise ValueError("waehle: Freigabe-Ausnahme braucht ein Wunschmodell (wunsch)")
    if melder is None:
        melder = lambda text: sys.stderr.write(text + "\n")
    aus = []
    statistik = {}
    pruef_rolle = LAUF_ROLLEN_FREIGABEN[lauf_rolle] == PRUEF_FREIGABEN
    bau_rolle = LAUF_ROLLEN_FREIGABEN[lauf_rolle] == BAU_FREIGABEN
    if bau_rolle and ((gesperrte_konten and not konten_hart) or bevorzugte_cli_nicht is not None):
        raise ValueError("waehle: Bau-Rolle erlaubt weder weiche Konto-Sperren noch bevorzugt andere CLI")
    # Die bestehende Zuordnung ist autoritativ; audit steht vor holdout.
    rollen_arten = [art for art, rolle in gegencheck.LAUF_ROLLE_JE_PRUEF_ART.items()
                   if rolle == lauf_rolle]
    if rollen_arten:
        if pruef_art is None:
            pruef_art = rollen_arten[0]
        elif pruef_art not in rollen_arten:
            raise ValueError("waehle: Pruef-Art %s widerspricht Lauf-Rolle %s"
                             % (pruef_art, lauf_rolle))
    # smoke hat am Start-Riegel eine breitere Erlaubnis, die automatische
    # Wahl folgt aber wie kandidaten_pruefer den Pruefer-Regeln.
    pruef_wahl = pruef_rolle or lauf_rolle == "smoke"
    slot = "pruefer" if pruef_wahl else "bauer" if bau_rolle else "prozess"
    # Code-Review und ausdrueckliche Ausnahme haben andere Erlaubnis-Tokens;
    # die Rollen-Erlaubnis prueft unten stets darf_starten, kein Bypass.
    if claude_code_review or freigabe_ausnahme is not None:
        slot = "prozess"
    e = pruefer_eingaben
    try:
        karte = (mk.kategorie_quelle() if e is None
                 else gegencheck._pruefkarte(e["karte_fn"]))
    # Eine eingespeiste Karten-Quelle darf jeden Ladefehler werfen.
    except ((OSError, UnicodeError, mk.ModellkarteError) if e is None else Exception) as exc:
        text = "Modellkarte unlesbar (%s): %s" % (type(exc).__name__, exc)
        melder("[wahl] FEHLER: " + text)
        raise mk.ModellkarteError(text) from exc

    # Ein Snapshot, rein ausgewertet: auch ein paralleler Alt-Schreiber kann
    # keine Migration ausloesen. kandidaten bekommt /dev/null (Windows: nul),
    # liest also keinen echten Merker. Danach dieselbe Sortierung.
    sperren = {}
    if e is not None:
        sperren = e["sperren"]
    elif not dauerhaft:
        sperren = dict(pr.sperren_auswerten(pr._lies_roh(rotation_pfad)))
        for konto in gebremste_konten:
            sperren.setdefault(konto, {"grund": pr.GRUND_BREMSE})
    gebremst = pr.nur_gebremste_konten(sperren)
    leer_sperren = set(sperren) - gebremst
    merker_ausschliessen = (bau_rolle or lauf_rolle == "smoke") and not leer_merker_letzter_ausweg
    # Bei der Pruefer-Reihe hat `kandidaten()` schon alles Ausschliessende entfernt.
    ausschliessende_sperren = set() if e is not None else {
        konto for konto in leer_sperren
        if merker_ausschliessen or sperren[konto].get("grund") == pr.GRUND_GUTHABEN}
    if sperren and e is None:
        hinten = set(sperren) - ausschliessende_sperren
        fehlt = ausschliessende_sperren
        melder("[wahl] HINWEIS: %d Konto/Route(n) stehen HINTEN, nicht draussen; "
               "%d Konto/Route(n) ausgeschlossen: %s"
               % (len(hinten), len(fehlt), ", ".join(
                   "%s (%s)" % (k, "gebremst" if k in gebremst else
                               "Guthaben leer" if sperren[k].get("grund") == pr.GRUND_GUTHABEN
                               else "Kontingent-Sperre")
                   for k in sorted(sperren))))
    # Die Alias-Tabelle liest je Anfrage die Karte: je Name einmal pro Wahl.
    alias = functools.lru_cache(maxsize=None)(mk.agent_alias)

    def aufloesen(eingabe):
        """Namen und CLI/Name-Paare immer Alias -> Startname, auch Ausnahmen."""
        if isinstance(eingabe, (tuple, list)):
            c, m = eingabe
            m = m.strip()
            return (c, mr.startname(alias(m) if c == "claude" else m))
        if eingabe is None:
            return None
        return mr.startname(alias(eingabe.strip()))

    basis_ausschluesse = {aufloesen(e) for e in ausgeschlossene_basismodelle}
    ausgeschlossene_basen = {u["basismodell"] for (c, m), u in karte.items()
                             if u.get("basismodell") is not None
                             and (aufloesen((c, m)) in basis_ausschluesse
                                  or aufloesen(m) in basis_ausschluesse)}
    bau_name = aufloesen(bau_modell)
    bau_basis = {u["basismodell"] for (c, m), u in karte.items()
                 if bau_name is not None and u.get("basismodell")
                 and (aufloesen((c, m)) == bau_name or aufloesen(m) == bau_name)}
    if e is None and bau_modell is not None and not bau_basis:
        melder("[wahl] HINWEIS: Bau-Modell %r ohne Basismodell in der Karte; "
               "kein Bau-Basismodell ausgeschlossen (wie kandidaten_pruefer)." % (bau_modell,))
    if e is not None:
        e = dict(e, karte=karte, bau_modell=bau_modell, bau_basis=bau_basis,
                 smoke_ausschluss=pruef_art == "smoke" and not e["gegenrechnung"])
    liste = (kandidaten if e is None else _filter_kern)(slot, ausschluss_familien=ausschluss_familien,
                       **({"kandidaten_fn": kandidaten_fn} if kandidaten_fn is not None else {}),
                       melder=melder, rotation_pfad=os.devnull, pruef_art=pruef_art,
                       **({"freigabe_fn": freigabe_fn} if freigabe_fn is not None else {}),
                       kontingent=False if dauerhaft else kontingent,
                       statistik=statistik,
                       **({"pruefer_eingaben": e} if e is not None else {}))
    aus.extend(statistik.get("ausgeschlossen", ()))
    if e is None:
        liste = pr.sortiere(liste, rolle=slot, gesperrt=sperren, kategorie=karte)
    versucht = {aufloesen(paar) for paar in benutzt}
    ausgeschlossene_startnamen = {aufloesen(e) for e in ausgeschlossene_modelle}
    # CLI-ungebundene Namen: derselbe Vergleich wie beim Test-Schreiber.
    ausgeschlossene_namen = {name.casefold() for name in ausgeschlossene_startnamen
                            if isinstance(name, str)}
    wunsch_paar = aufloesen(wunsch) if wunsch is not None else None

    leere_paare = {(c, m) for c, m, _fam, _zeit in statistik.get("kontingent_leer", ())}

    def grund_dagegen(k, *, rueckkehr=False, ohne_aufruf=False):
        if e is not None:
            return None  # die Reihe ist in kandidaten() fertig gefiltert
        c, m = k["cli"], k["model"]
        paar = (c, m)
        start = aufloesen(paar)
        if erlaubte_programme is not None and c not in erlaubte_programme:
            return "Programm nicht erlaubt"
        if k["familie"] is None or k["familie"] in ausschluss_familien:
            return "Hersteller unbekannt oder Familie ausgeschlossen"
        ausnahme = freigabe_ausnahme if wunsch_paar == start else None
        urteil = mk.darf_starten(lauf_rolle, c, m, karte=karte,
                                 claude_code_review=claude_code_review,
                                 freigabe_ausnahme=ausnahme)
        if not urteil.erlaubt:
            return "keine Freigabe " + "/".join(sorted(LAUF_ROLLEN_FREIGABEN[lauf_rolle]))
        if lauf_rolle == "smoke" and "pruefung" not in karte.get(paar, {}).get("freigabe", ()):
            return "smoke-Wahl verlangt Freigabe pruefung"
        if zusaetzliche_freigabe is not None and not zusaetzliche_freigabe.intersection(karte.get(paar, {}).get("freigabe", ())):
            return "zusaetzliche Freigabe fehlt: " + "/".join(sorted(zusaetzliche_freigabe))
        if not ohne_aufruf and (karte.get(paar, {}).get("basismodell") in ausgeschlossene_basen
                or start in basis_ausschluesse or start[1] in basis_ausschluesse):
            return "Basismodell ausgeschlossen"
        # Bei Bau-Rollen bleibt der Test-Schreiber auch fuer einen neuen
        # Aufruf ausgeschlossen; sonst sind Namen nur Fall-Gedaechtnis.
        if (bau_rolle or not ohne_aufruf) and start[1].casefold() in ausgeschlossene_namen:
            return "Modell ausgeschlossen"
        start_ausgeschlossen = start in ausgeschlossene_startnamen
        leeres_konto = rueckkehr and (paar in leere_paare or k["konto"] in leer_sperren)
        # Nur CLI-gebundene Bau-Paare (Art=konto) zaehlen fuer die
        # Leer-Konto-Ausnahme; reine Namensausschluesse niemals.
        konto_ausschluss = bau_rolle and start_ausgeschlossen
        if not ohne_aufruf and start_ausgeschlossen and not (leeres_konto and konto_ausschluss):
            return "Modell ausgeschlossen"
        if not ohne_aufruf and konten_hart and k["konto"] in gesperrte_konten and not leeres_konto:
            return "Konto im Aufruf ausgeschlossen"
        if not ohne_aufruf and start in versucht and not (leeres_konto and (
                bau_rolle or k["konto"] in gesperrte_konten or konto_ausschluss)):
            return "Paar bereits benutzt"
        if bau_basis and karte.get(paar, {}).get("basismodell") in bau_basis:
            return "Bau-Basismodell prueft nicht mit"
        if lauf_rolle in ("go_nachpruefung", "go_sichtung"):
            familie = gegencheck.familie(m)
            if familie is None or familie in ausschluss_familien:
                return "Hersteller unbekannt oder Familie ausgeschlossen"
            if c not in ("pi", "opencode"):
                return "nur opencode/pi fuer Nachpruefung gemessen"
            if c == "pi":
                ok, text = gegencheck.treue_faehig("pi", "papiere_und_stand")
                if not ok:
                    return text
        elif pruef_wahl and not claude_code_review:
            clis = gegencheck._erlaubte_lese_clis(pruef_art, wahl=True)
            if clis is not None and c not in clis:
                return gegencheck._lese_cli_grund(c, pruef_art, wahl=True)
        if wunsch_paar is not None and start != wunsch_paar:
            return "nicht das Wunschmodell"
        return None

    geeignet = []
    frueher_moeglich = False
    for k in liste:
        grund = grund_dagegen(k)
        if grund is None:
            geeignet.append(k)
        else:
            if (grund in ("Basismodell ausgeschlossen", "Modell ausgeschlossen",
                          "Konto im Aufruf ausgeschlossen", "Paar bereits benutzt")
                    # Der Stand bewertet Modell/Konto zusammen: dieselbe
                    # Route kann fuer eine andere Modellfamilie frei sein.
                    and (k["cli"], k["model"]) not in leere_paare
                    and k["konto"] not in leer_sperren
                    and k["konto"] not in gesperrte_konten
                    and grund_dagegen(k, ohne_aufruf=True) is None):
                frueher_moeglich = True
            # Ein bereits benutztes, zugleich leer gesperrtes Konto ist kein
            # Beleg fuer einen frueher moeglichen Neustart. Die Diagnose muss
            # den ausschliessenden Leer-Merker nennen, ohne die Wahl zu aendern.
            if grund == "Paar bereits benutzt" and merker_ausschliessen and k["konto"] in leer_sperren:
                grund = "Kontingent-Sperr-Merker"
            aus.append((k["cli"], k["model"], grund))
    # Ausschliessende Konto-Sperren muessen vor dem Basismodell-Dedupe
    # wirken: ein unbrauchbarer Zugang darf keinen nutzbaren verdraengen.
    frei = []
    for k in geeignet:
        if k["konto"] in ausschliessende_sperren:
            aus.append((k["cli"], k["model"], "Kontingent-Sperr-Merker"))
        else:
            frei.append(k)
    geeignet = frei
    if bau_rolle:
        gesehen = set()
        dedup = []
        for k in geeignet:
            basis = karte.get((k["cli"], k["model"]), {}).get("basismodell")
            if basis is not None and basis in gesehen:
                aus.append((k["cli"], k["model"], "Basismodell schon vertreten"))
            else:
                if basis is not None:
                    gesehen.add(basis)
                dedup.append(k)
        geeignet = dedup
    if bau_rolle or pruef_rolle or pruef_art == "smoke":
        geeignet = pr.reihum(geeignet, zuletzt)
    frei = geeignet
    # Nach reihum: Regel-Pruefer (auch gebremst/hinten), Ersatz-Familien,
    # gemerkt leer, im Aufruf leer; auch in Leer-Gruppen Regel vor Ersatz.
    # Ungewisser Stand (kontingent_hinten) bleibt vor Ersatz: kein belegter Mangel.
    # Andere Rollen behalten den bisherigen Schluessel unveraendert.
    if not konten_hart:
        for k in frei:
            if k["konto"] in gesperrte_konten:
                melder("zurueckgestellt %s/%s: Konto %s leer" %
                       (k["cli"], k["model"], k["konto"]))
    frei.sort(key=lambda k: (
        ((3 if k["konto"] in gesperrte_konten else
          2 if pr.sperr_rang(k["konto"], sperren) == 2 else
          1 if k["familie"] in gegencheck.PRUEFER_NUR_ERSATZ else 0)
         if pruef_rolle and gegencheck.PRUEFER_NUR_ERSATZ else 0),
        (pruef_rolle and k["familie"] in gegencheck.PRUEFER_NUR_ERSATZ),
        k["konto"] in gesperrte_konten,
        pr.sperr_rang(k["konto"], sperren),
        bevorzugte_cli_nicht is not None and k["cli"] == bevorzugte_cli_nicht,
        bool(k.get("kontingent_hinten"))))
    bis = None
    if not frei and not dauerhaft and e is None:
        wartend = [(k, None) for k in liste]
        wartend.extend((dict(cli=c, model=m, familie=fam, konto=gegencheck.konto(m, cli=c)), zeit)
                       for c, m, fam, zeit in statistik.get("kontingent_leer", ()))
        rueckkehr = []
        for k, zeit in wartend:
            if grund_dagegen(k, rueckkehr=True) is None:
                merker = (ks.merker_zeit(sperren[k["konto"]]["bis"])
                          if k["konto"] in ausschliessende_sperren
                          or (k["konto"] in leer_sperren and konten_hart
                              and k["konto"] in gesperrte_konten) else None)
                rueckkehr.append(ks.zeit_wahl([zeit, merker], spaeteste=True))
        bis = ks.zeit_wahl(rueckkehr)
    wahlen = []
    for platz, k in enumerate(frei, 1):
        if platz == 1 and e is None and (pr.sperr_rang(k["konto"], sperren)
                                         or k["konto"] in gesperrte_konten):
            zustand = ("gebremst" if k["konto"] in gebremst
                       and k["konto"] not in gesperrte_konten else "leer")
            melder("[wahl] HINWEIS: Konto %s %s; letzter Ausweg" % (k["konto"], zustand))
        stufe = (regel_denkstufe(k["cli"], k["model"])
                 if pruef_rolle and (e is None or k["cli"] in EFFORT_LEITER) else None)
        freigabe = "/".join(sorted(PRUEF_FREIGABEN if lauf_rolle == "smoke"
                                   else LAUF_ROLLEN_FREIGABEN[lauf_rolle]))
        if e is not None:
            freigabe = e["freigabe"]
        if claude_code_review:
            freigabe = "code-review"
        if freigabe_ausnahme is not None:
            freigabe = "FREIGABE-AUSNAHME: " + freigabe_ausnahme.strip()
            melder(mk.darf_starten(lauf_rolle, k["cli"], k["model"], karte=karte,
                                  freigabe_ausnahme=freigabe_ausnahme).meldung)
        text = mk.wahl_grund(lauf_rolle, k["cli"], k["model"], k["konto"], stufe,
                             freigabe=freigabe, platz=platz, gesamt=len(frei), ausgeschlossen=aus)
        if pruef_rolle and k["familie"] in gegencheck.PRUEFER_NUR_ERSATZ:
            text += "; nur als Ersatz"
        start = (aufloesen((k["cli"], k["model"]))[1] if e is None
                 else mr.startname(k["model"], aufgabe="pruefung"))
        wahlen.append(Wahl(k["cli"], k["model"], start, k["konto"], stufe, text,
                           tuple(aus), None, frueher_moeglich))
    text = "kein Modell freigegeben oder frei"
    if wunsch is not None:
        text += "; Wunsch %s/%s wird nicht ersetzt" % tuple(wunsch)
    text = mk.wahl_grund(lauf_rolle, "—", "—", "—", None, freigabe=text,
                         platz=0, gesamt=0, ausgeschlossen=aus)
    return WahlReihe(tuple(wahlen), tuple(frei),
                     Wahl(None, None, None, None, None, text, tuple(aus), bis, frueher_moeglich),
                     statistik)


def kontingent_rueckkehr_text(bis, frueher_moeglich=False):
    """Kontingent-Zeit ist keine Untergrenze fuer einen neuen Aufruf."""
    text = ("Ein leeres Konto wird ab %s wieder versucht; "
            "ob dann Kontingent da ist, zeigt erst der Versuch") % bis
    if frueher_moeglich:
        text += ("; ein schon versuchtes oder fuer diesen Aufruf ausgeschlossenes Modell kann "
                 "bei einem neuen Aufruf frueher gehen")
    return text + "."


# =========================================================================== #
# A1.3 — Fehler-Fingerabdruck
# =========================================================================== #
_WS_RE = re.compile(r"\s+")
#: Fuehrende Aufzaehlungszeichen ab — bewusst dieselbe Familie von Praefixen wie
#: gegencheck._BLOCKER_RE (:150) sie stehen laesst ("1." / "-" / "*").
_BULLET_RE = re.compile(r"^\s*(?:\d+[.)]\s*|[-*]\s*|blocker\b[:\s]*)+", re.I)

#: Laenge des Fingerabdrucks in Hex-Zeichen. 12 (48 bit) — genug, um "derselbe
#: Fehler" von "anderer Fehler" zu trennen, kurz genug fuer Log-Zeilen.
FINGERPRINT_LEN = 12


def _normiere(zeile):
    """Kleinschreibung, Whitespace kollabiert, fuehrende Aufzaehlungszeichen ab."""
    s = _BULLET_RE.sub("", str(zeile or ""))
    return _WS_RE.sub(" ", s).strip().lower()


#: ══ ENTFALLEN mit SYS-GRAPH-STUFE2 E1b (2026-08-10, Hans-Go) ═════════════════
#: Hier standen `_FLUECHTIG_ZEITSTEMPEL_RE`, `FLUECHTIG_MARKE` und
#: `_entfluechtige` — eine Maske, die den zeitgestempelten Sicherungspfad aus
#: `build.py:478` vor dem Hashen unkenntlich machte.
#:
#: WARUM ERSATZLOS UND NICHT "sicherheitshalber daneben": Die Maske war eine
#: NEGATIV-Liste (alles aufnehmen, Stoerendes abziehen). Sie war beim ersten
#: Pruef-Durchgang bereits unvollstaendig — der Puls-Melder
#: (`adapter_puls.fortschritt_melder`, `build.py:315`) schrieb weiter wechselnde
#: Sekunden und Byte-Mengen in den Fingerabdruck. Dieselbe Bauart war an einem
#: einzigen Tag VIERMAL unvollstaendig (`PROT_2026-08-10_set-r-2.md` §10d); das
#: ist ein Muster, kein Zufall.
#:
#: Ihre einzige belegte Aufgabe — die Zeile `Rohausgabe gesichert: …` — waehlt
#: die Positiv-Liste (`graph_prototype_w_graph2._E1_GRUND_PRAEFIXE`) gar nicht
#: mehr aus. Eine Maske trotzdem stehen zu lassen hiesse, weder der einen noch
#: der anderen Liste zu trauen, und brauechte bei jedem `build.py`-Umbau wieder
#: Pflege. Geprueft, dass dadurch nichts Fluechtiges zurueckkommt: die vom
#: Graphen erzeugten Pfade sind zeitstempelfrei — die E2-Auftragsdatei heisst
#: `<stem>.e2-runde<N><suffix>` (`graph_prototype_w_graph2.py:947`), also
#: Rundenzahl statt Uhrzeit.
#: ═════════════════════════════════════════════════════════════════════════════


def fingerprint(situation, state, pruef_report):
    """sha256-Kurzform ueber eine deterministisch sortierte Serialisierung.

    Zutaten: Situations-Art · geprueter Commit-Stand (`test_commit_sha`) · die
    normierten `blockers`-Zeilen ALLER Findings (gegencheck.py:298-299) · bei
    TEST_ROT zusaetzlich die letzten nicht-leeren pytest-Ausgabezeilen · bei
    BAU_FEHLER zusaetzlich die FEHLERGRUND-Zeilen von `build.py`
    (SYS-GRAPH-STUFE2 E1, Auswahl seit E1b).

    Zwei Laeufe mit gleichem Fingerabdruck heissen: "exakt derselbe Fehler auf
    demselben Code-Stand".

    SYS-GRAPH-STUFE2 E1 — warum die BAU_FEHLER-Zutat noetig ist: Situation,
    `test_commit_sha` und Pruefer-Blocker aendern sich zwischen zwei
    AUFEINANDERFOLGENDEN Bau-Fehlern nicht DURCH DEN GRAPHEN (er committet
    selbst nicht; `pruefen_node` laeuft dazwischen nicht). Zwei verschiedene
    Bau-Pannen ergaben deshalb denselben Fingerabdruck -> `:1252-1253` liest den zweiten als
    "gleicher Fingerabdruck wie zuvor" -> Stufe steigt auf 2 = Modellwechsel
    (`reihe[1]`) auf ein Problem, das der Graph noch nie gesehen hat. NICHT
    Abbruch: `max_stufen: 2` greift erst beim DRITTEN (`:1260`) — der Preis ist
    ein Modellwechsel und eine volle Runde, nicht das Lauf-Ende.

    E1b (2026-08-10) — WELCHE Zeilen: nicht mehr die letzten fuenf beliebigen,
    sondern nur die mit einem belegten Fehlergrund-Praefix. Ausgewaehlt wird in
    `graph_prototype_w_graph2.e1_fehlergrund` (Praefix-Liste + Begruendung dort
    bei `_E1_GRUND_PRAEFIXE`), gelesen wird hier das Feld `build_fehlergrund`.
    ZWEI Defekte des Vorgaengers sind damit weg, beide gemessen:
      * ZEITABHAENGIG — der zeitgestempelte Sicherungspfad (`build.py:478`) und
        die Puls-Zeile (`build.py:315`, wechselnde Sekunden UND Byte-Menge)
        gingen mit in den Hash: zwei IDENTISCHE Bau-Fehler ergaben
        `417736127c71` gegen `950eaa3638da`. E1 kehrte damit seinen Zweck um.
      * GRUND FIEL AUS DEM FENSTER — der Ringpuffer hielt fuenf Zeilen, die
        `FEHLER:`-Meldungen haengen aber einen bis 500 Zeichen langen Nachsatz
        an (`build.py:350`). Bei fuenfzeiligem Nachsatz enthielt der Schwanz
        KEINE Grund-Zeile mehr — gehasht wurde Fremdtext plus Zeitstempel.

    #5812: ein Beleg `unauswertbare Zeile: art=X type=Y subtype=Z` wird nur
    bei art=pi_antwort_zu_lang oder art=zeile_zu_lang fuer den Hash nach dem
    Untertyp gekuerzt. Nur dort unterscheiden Byte-Zahl und Rohtext keine
    Ursache (z. B. wechselnde toolCallId). Andere Arten (z. B. json_unlesbar)
    behalten den Rohtext als Unterscheidung im Hash.
    `build_fehlergrund` und `build_output_tail` bleiben unveraendert lesbar.
    Zeilen ohne diesen Beleg bleiben unveraendert im Hash. RESTLUECKE:
    sonstiger fluechtiger Modelltext in `adapter_puls.grund_text` bleibt darin;
    Messung siehe `tests/test_graph_stufe2_e1_bauausgabe.py`.

    REISSLEINE (E1-Schalter aus / Alt-Aufrufer): ist `e1_bau_ausgabe_scharf`
    nicht gesetzt ODER `build_fehlergrund` leer/abwesend, wird die Zutat NICHT
    angehaengt — der Fingerabdruck ist dann byte-gleich zum Stand vor E1. Der
    SCHALTER ist die maszgebliche Wache, nicht die Anwesenheit des Feldes: `run()`
    nimmt einen beliebig vorbelegten Zustand entgegen, und ein gefuellter Schwanz
    bei abgeschaltetem E1 haette sonst den Hash veraendert (Gegencheck R2,
    A-Blocker). Kein "leere Zutat anhaengen": eine Zutat mit leerem Wert wuerde
    den Hash ebenfalls aendern und jede bestehende `fingerprint_historie`
    entwerten.

    GRENZE (Gegencheck R2, zutreffend — mit E1b GROESSER, nicht kleiner):
    "verschiedene Ausgabe -> verschiedene Fingerabdruecke" ist NICHT
    erreichbar. Aufgehoben werden nur die Grund-Zeilen, und `_normiere`
    glaettet sie (Kleinschreibung, Leerraum). Seit E1b faellt zusaetzlich der
    Nachsatz weg — zwei Adapter-Fehler mit gleichem Exit und gleichem `grund`
    kollidieren jetzt, obwohl ihr Nachsatz verschieden war. Das ist der PREIS
    der Positiv-Liste und bewusst bezahlt: ein Fingerabdruck, der zu oft
    kollidiert, kostet einen Modellwechsel; einer, der NIE zusammenfaellt,
    macht die Wiederholungs-Erkennung wertlos. E1 verkleinert die
    Kollisionsmenge gegenueber dem Stand ohne Zutat, es beseitigt sie nicht.

    ZWEITE GRENZE (Gegencheck R1, zutreffend): `test_commit_sha` ist NICHT
    unbedingt stabil — `test_node` liest vor jedem Lauf den aktuellen HEAD, und
    HEAD gehoert nicht dem Graphen. Ein externer Commit waehrend des Laufs
    trennt zwei Fingerabdruecke auch ohne E1 — aber ebenso zwei GLEICHE Fehler,
    also faelschlich. E1 macht den Fingerabdruck vom Befund abhaengig statt von
    einem Fremdereignis.
    """
    report = pruef_report or {}
    blocker = []
    for f in report.get("findings") or []:
        if not isinstance(f, dict):
            continue
        for b in f.get("blockers") or []:
            n = _normiere(b)
            if n:
                blocker.append(n)
    zutaten = [
        ("situation", str(getattr(situation, "value", situation))),
        ("commit", str(state.get("test_commit_sha") or "")),
        ("blockers", tuple(sorted(set(blocker)))),
    ]
    if situation == Situation.TEST_ROT:
        tail = [
            _normiere(ln) for ln in (state.get("test_output_tail") or [])
            if _normiere(ln)
        ]
        zutaten.append(("test_tail", tuple(tail)))
    if situation == Situation.BAU_FEHLER and state.get("e1_bau_ausgabe_scharf"):
        # E1b: gehasht wird `build_fehlergrund` (positiv ausgewaehlt), NICHT
        # `build_output_tail`. Das Roh-Feld bleibt im Zustand und bleibt fuer
        # Menschen lesbar — es wandert nur nicht mehr in den Hash.
        bau_grund = [
            _normiere(re.sub(
                r"(unauswertbare Zeile: art=(?:pi_antwort_zu_lang|zeile_zu_lang) type=\S+ subtype=\S+).*",
                r"\1", ln))
            for ln in (state.get("build_fehlergrund") or [])
            if _normiere(ln)
        ]
        # ZWEI Wachen, beide noetig (Gegencheck R2, `gpt-5.6-sol`, A-Blocker):
        #  * der SCHALTER (oben) — sonst haengt die Reissleine allein daran, dass
        #    `build_node` das Feld nicht fuellt. `run(state_in)` nimmt aber einen
        #    beliebigen Zustand entgegen: Schalter aus + gefuellter Schwanz haette
        #    den Fingerabdruck geaendert, obwohl E1 abgeschaltet ist. Der Schalter
        #    entscheidet, nicht die Anwesenheit des Feldes.
        #  * nicht-leer (unten) — eine LEERE Zutat wuerde den Hash ebenfalls
        #    aendern und jede bestehende `fingerprint_historie` entwerten.
        # Asymmetrie zu TEST_ROT ist gewollt: dort gab es nie einen Vorher-
        # Zustand ohne die Zutat, hier schon.
        #  * E1b: die Zutat heisst `bau_grund`, nicht mehr `bau_tail` — anderer
        #    Inhalt, anderer Name. Der Fingerabdruck der SCHARFEN Seite aendert
        #    sich dadurch; das ist gewollt und ohne Folgen, weil E1 noch nie
        #    scharf gelaufen ist (Schalter-Default "aus"). Die REISSLEINE
        #    bleibt byte-gleich — sie haengt am Schalter, nicht am Namen.
        if bau_grund:
            zutaten.append(("bau_grund", tuple(bau_grund)))
    roh = json.dumps(sorted(zutaten), ensure_ascii=False, sort_keys=True,
                     default=list)
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()[:FINGERPRINT_LEN]


# =========================================================================== #
# A1.1 — classify
# =========================================================================== #
def _exit_code(state, report):
    if isinstance(report, dict) and "exit_code" in report:
        return report.get("exit_code")
    return state.get("pruefen_returncode")


def _adapter_exits(report):
    out = []
    for f in (report or {}).get("findings") or []:
        if isinstance(f, dict):
            out.append(f.get("adapter_exit"))
    return out


# --------------------------------------------------------------------------- #
# W2/S2.1 — Fehlergrund-Muster (Quelle: MEMO_Adapter-Fehlergrund-Eskalation.md
# §3 Baustein 1, dort woertlich als Spec hinterlegt; die Lagen-Namen der Spec
# heissen limit_or_auth / server_error / timeout / transient).
#
# WERT + QUELLE + KONSEQUENZ (P0 "keine stillen Limits"):
#   * Die Muster sind die der Spec, UNVERAENDERT uebernommen.
#   * `timeout` fehlt hier bewusst: den traegt schon `adapter_exit == 4` ->
#     Situation.PRUEF_INFRA_TIMEOUT, und DIE hat eine andere Reaktion
#     (Denkstufe runter). Ein zweiter Timeout-Weg wuerde sie verdecken.
#   * Bekannte Unschaerfe: `5\d\d` trifft auch "500 Tokens", `err_` jedes
#     Vorkommen. Diese beiden treffen SERVER (Reaktion wie TRANSIENT).
#     LIMIT ist anders: seit S5.6b/ROUTE-01 sofortiger Wechsel ohne
#     `max_infra_versuche`-Anrechnung. Falsches LIMIT aendert das Verhalten.
#   * W7 E1: MEMO_Pruefer-Ausfaelle.md:1161,1164-1165 belegt NUR Wochen-/
#     Monats-Limit Exhausted. Enger Treffer verhindert "token/context limit
#     exhausted" als Konto-Sperre; Treffer wechselt Konto und merkt es 3 h.
#   * W-FIX-5 (d): `limit is used up` aufgenommen — belegter Wortlaut "Your
#     OpenCode Go limit is used up. Extra usage is on, but your balance is
#     empty." (402), Ausfall-Akte t3660_*/t3586_* (2026-12-04, opencode-go,
#     insgesamt 31 Zeilen laut Sichtung 17.12.). `insufficient credits` (commandcode
#     429) und `quota reached` (agy) trafen schon `insufficient`/`quota`.
#: #5871: Limit-Menge in zwei Teilen. Die reinen Status-Woerter traegt auch eine
#: voruebergehende Anbieter-Stoerung; `_MUSTER_LIMIT_ABSAGE` belegt ein Konto-Limit.
_LIMIT_STATUS = r"rate.?limit|429|too many requests"
_MUSTER_LIMIT_ABSAGE = re.compile(
    r"quota|insufficient|usage limit|billing"
    r"|limit is used up"
    r"|(?:weekly|monthly)(?:/(?:weekly|monthly))?\s+limit\s+exhausted",
    re.IGNORECASE)
_MUSTER_LIMIT = re.compile(_LIMIT_STATUS + "|" + _MUSTER_LIMIT_ABSAGE.pattern,
                           re.IGNORECASE)
#: W-FIX-5 (d): die BELEGTEN Absage-Wortlaute, die als Anbieter-Antwort zaehlen
#: (Akte MEMO_Pruefer-Ausfaelle, Einzeldateien t3340/t1887/t3660/t3586): commandcode
#: `You have insufficient credits to make this request` (429), OpenCode Go
#: `Your OpenCode Go limit is used up` (402). Teilmenge von `_MUSTER_LIMIT` — EINE
#: Signal-Menge fuer Wechsel und Sperre. AUSNAHME belegt: commandcode (400)
#: `insufficient credits ... while your other requests are still running` ist
#: eine Gleichzeitigkeits-Bremse, kein leeres Konto (MEMO t4684, 2026-12-17).
#: #6187: getypt als provider kurz mit eigenem Grund im vorhandenen Merker
#: zurueckstellen; keine Kontingent-Meldung, als letzter Ausweg weiter waehlbar.
_MUSTER_ABSAGE_BELEGT = re.compile(
    r"insufficient credits|limit is used up", re.IGNORECASE)
_MUSTER_ABSAGE_GLEICHZEITIG = re.compile(
    r"while your other requests are still running", re.IGNORECASE)
_MUSTER_SERVER = re.compile(r"UnknownError|5\d\d|err_", re.IGNORECASE)
_MUSTER_PRUEFBLOCKADE = re.compile(
    r"Prüfblockade|Pruefblockade|Werkzeug[- ]?Ausfall|kein\w*\s+Ausf(ü|ue)hrungswerkzeug\w*",
    re.IGNORECASE)

# SYS-KONTINGENT-ROBUST-01 W-KONT-1 (b) — Modell NICHT im Abo enthalten.
#
# WERT + QUELLE + KONSEQUENZ (P0 "keine stillen Limits"):
#   * Getrennt von `_MUSTER_LIMIT` (der KONTO-Achse) — bewusst NICHT additiv dort
#     eingehaengt. "access not included" ist KEIN leeres Kontingent, sondern ein
#     modellbezogener Zugangsfehler: er darf NUR dieses eine Modell ueberspringen,
#     nie das ganze Konto sperren (model_registry.py:387-398 — Konto = gemeinsame
#     Sperreinheit mehrerer Modelle; als Kontingent behandelt verdraengte ein
#     einzelnes fehlendes Modell alle uebrigen nutzbaren desselben Abos).
#   * QUELLE (belegter Wortlaut): tests/fixtures/
#     cli_struct_20260901_opencode_error_json_nolog_stdout.jsonl:1 — data.message
#     "Your current subscription plan does not yet include access to
#     GLM-5.2-Highspeed" (statusCode 429). Zweite bekannte Formulierung: die
#     kuerzere "access not included".
#   * W7 E1/H1: MEMO_Pruefer-Ausfaelle.md:1166-1167 belegt "Model access is
#     disabled"; Messung BAUPLAN_SYS-MODELLWAHL-W7.md §H: selbes Zen-Konto,
#     andere Modelle weiterhin nutzbar. Deshalb Modell-Skip, KEIN Konto-Merker.
#     Beide Zugangsformen sind disjunkt zu `_MUSTER_LIMIT` (kein Limit-Wort).
#   * ENG gehalten: verlangt die Wortfolge "include access" (mit optionalem
#     "yet") ODER "access not included" — kein blosses "access", das auch in
#     harmlosen Meldungen steht.
_MUSTER_MODELL_ZUGANG = re.compile(
    r"do(?:es)?\s+not\s+(?:yet\s+)?include\s+access|access\s+not\s+included"
    r"|access\s+is\s+disabled",
    re.IGNORECASE)

# Wert: external_directory|permission requested|auto-?reject, ohne Beachtung
# der Gross-/Kleinschreibung. Quelle: MEMO_Pruefer-Ausfaelle.md:1342.
# Konsequenz: Ein zufaelliger Treffer verhindert den Leerlauf-Wechsel.
_MUSTER_RECHTE = re.compile(
    r"external_directory|permission requested|auto-?reject", re.IGNORECASE)


def _text(wert):
    """Fremd-Feld als Text — was kein Text ist, ist leer (Audit-Befund 1).

    Die Befunde stammen aus einem fremden Prozess. Ein `.strip()` auf einer
    Zahl waere ein Absturz mitten in der Einordnung; fail-closed heisst hier:
    kein Text, also keine Spur.
    """
    return wert.strip() if isinstance(wert, str) else ""


def ist_nogo_verdikt_zeile(zeile: str) -> bool:
    """Rein: besteht die Zeile (ohne Markdown-Zeichen `*#>_` + Backtick und
    ohne Leerraum) nur aus VERDIKT/VERDICT/GATE/URTEIL, optional `:`, und NO-GO
    (auch `NO GO`, `NO_GO`, Schluss-`.`/`!`; Gross/Klein egal; gelesen nach
    `gegencheck.normalisiere_zeile`)? Einzige Stelle dieser Regel."""
    kern = "".join(z for z in gegencheck.normalisiere_zeile(zeile)
                   if not z.isspace() and z not in "*#>_`").upper()
    for kopf in ("VERDIKT", "VERDICT", "GATE", "URTEIL"):
        if kern.startswith(kopf):
            rest = kern[len(kopf):]
            if rest.startswith(":"):
                rest = rest[1:]
            return rest.rstrip(".!") in ("NO-GO", "NOGO")
    return False


def nogo_begruendung_aus_rohtext(finding) -> str:
    """Rein: der Pruefer-Rohtext (`raw_output`) ohne seine NO-GO-Verdikt-
    Zeilen, nur an den Raendern gestrippt — ungekuerzt, sonst unveraendert.

    Einzige Stelle der Rohtext-Saeuberung (E2 #2221; der Graph nutzt sie).
    Kein dict oder `raw_output` kein str: leer."""
    if not isinstance(finding, dict):
        return ""
    rohwert = finding.get("raw_output")
    if not isinstance(rohwert, str):
        return ""
    return "\n".join(z for z in rohwert.splitlines()
                     if not ist_nogo_verdikt_zeile(z)).strip()


def _rohtext_beleg(finding) -> bool:
    """Begruendungstext im Rohtext, ohne Pruefblockade-Zeilen (E2 #2221).

    Der Graph beurteilt den Inhalt nicht: Text ist ein Einwand, das Router-
    Urteil folgt am Antwort-Halt. Ein Befund mit `pruefblockade` ist nie
    belegt (Werkzeug-Ausfall, kein Einwand)."""
    if finding.get("pruefblockade"):
        return False
    text = nogo_begruendung_aus_rohtext(finding)
    # Wie bei blockers/note: ein Prueffblockade-Muster irgendwo im Text macht
    # ihn zur Blockade-Meldung samt Begleitprosa, nicht zum Einwand.
    return bool(text) and not _MUSTER_PRUEFBLOCKADE.search(text)


def einwand_belegt(finding) -> bool:
    """Strukturierter Einwand, Alt-Beleg (blockers/note) oder Begruendungstext
    im Rohtext (E2 #2221). Reines Parser-NO-GO ohne Text zaehlt nicht."""
    if not isinstance(finding, dict):
        return False
    if finding.get("pruefblockade"):
        # Werkzeug-Ausfall bleibt Ausfall (Pruefer-Tausch), auch mit EINWAND-Zeile.
        return False
    einwaende = finding.get("einwaende")
    if (isinstance(einwaende, list)
            and any(isinstance(e, str) and e.strip() for e in einwaende)):
        return True
    blockers = finding.get("blockers")
    texte = list(blockers) if isinstance(blockers, list) else []
    texte.append(finding.get("note"))
    if any(text and not _MUSTER_PRUEFBLOCKADE.search(text)
           for text in map(_text, texte)):
        return True
    return _rohtext_beleg(finding)


def _nogo_belegt(finding) -> bool:
    """Beleg und Bindung fuer die Eskalation; Sichtbarkeit fragt nur den Beleg."""
    if not einwand_belegt(finding):
        return False
    einwaende = finding.get("einwaende")
    if (isinstance(einwaende, list)
            and any(isinstance(e, str) and e.strip() for e in einwaende)):
        return finding["bindend"] if isinstance(finding.get("bindend"), bool) else True
    return True


def _ist_fehlschlag(f):
    """Traegt DIESER Befund einen Fehlschlag? (Audit-Befund 2)

    Ohne diese Grenze sprach `_stderr_tails` auch fuer GELUNGENE Laeufe: eine
    harmlose Warnung im Fehler-Kanal eines sauberen Pruefers haette den ganzen
    Bericht als "Kontingent leer" etikettiert. Ein Grund gehoert nur dem, der
    auch gescheitert ist.
    """
    if not isinstance(f, dict):
        return False
    if f.get("adapter_exit") not in (0, None):
        return True
    rc = f.get("returncode")
    return isinstance(rc, int) and rc != 0


def _stderr_tails(report):
    """Fehler-Kanal gescheiterter Befunde, ohne belegten Pruefer-Leerlauf.

    #5111: Dessen stderr ist kein Konto-/Server-Beleg; andere Befunde bleiben.
    """
    return [_text(f.get("stderr_tail"))
            for f in (report or {}).get("findings") or []
            if _ist_fehlschlag(f) and not gegencheck.ist_pruefer_leerlauf(f)[0]]


def _ohne_exporter_zeilen(text):
    """W7 E3: LangSmith exporter is not a provider account refusal."""
    return "\n".join(zeile for zeile in text.splitlines()
                     if "failed to export span batch" not in zeile.lower())


def _ist_leerlauf(report):
    """W2/S2.2 — der Leerlauf: bezahlt, aber ohne jede Spur.

    #5111: Auch ein durch gegencheck belegter Pruefer-Leerlauf zaehlt,
    unabhaengig von dessen Diagnose-stderr (kein Konto-/Server-Beleg).
    Sonst drei Bedingungen ZUSAMMEN (Bauplan S2.2): Modell-Rueckgabewert != 0 UND
    keine Ausgabe UND kein verwertbarer `stderr_tail`. Ein Befund genuegt —
    genau dieser Fall ist mit 2 von 3 gemessenen Faellen der Normalfall und
    hiess bisher "sonstige Panne".

    ACHTUNG, Reihenfolge (Audit-Befund 2, 2026-08-06): diese Lage wird erst
    NACH `PRUEF_INFRA_TRANSIENT` geprueft. Bei zwei Pruefern kann ein spurloser
    Befund neben einem Befund MIT Fehlertext stehen — dann traegt der Bericht
    sehr wohl eine Spur, und "spurlos" waere das falsche Etikett.
    """
    for f in (report or {}).get("findings") or []:
        if not isinstance(f, dict):
            continue
        if gegencheck.ist_pruefer_leerlauf(f)[0]:
            return True
        rc = f.get("returncode")
        if not isinstance(rc, int) or rc == 0:
            continue
        if _text(f.get("raw_output")):
            continue
        if _text(f.get("stderr_tail")):
            continue
        return True
    return False


# #3236 E22, Graph-Befund-Akte 140-t1823_20261129T014308Z_191020:
# libuv EPERM=-4048, als Windows-DWORD 4294963248. Wie bei _fremd_tests()
# zaehlt nur der Exit-Code: jeder Ausgabetext kann in einer fehlgeschlagenen
# Assertion zitiert werden und belegt daher keine Infrastruktur-Ursache.
TEST_INFRA_CODES = frozenset((-4048, 4294963248))


def _test_infra(state):
    """Nur Sperr-Exit-Codes belegen INFRA; zitierbare Testausgabe nicht."""
    return state.get("test_returncode") in TEST_INFRA_CODES


def _test_rot(state):
    rc = state.get("test_returncode")
    return rc is not None and rc != 0


def _test_stale(state):
    """Der Graph liefert `test_gate_ok` (braucht `git rev-parse` -> nicht hier).
    STALE = Gate rot, obwohl pytest gruen war."""
    return state.get("test_gate_ok") is False and state.get("test_returncode") == 0


def _bau_fehler(state):
    rc = state.get("build_returncode")
    return rc is not None and rc != 0


def _commit_in_runde(state):
    """Commit-Zaehler ist gegenueber dem gemessenen Rundenstart gestiegen."""
    vor = state.get("bau_commits_vor_runde")
    if not isinstance(vor, int) or isinstance(vor, bool):
        return False
    return int(state.get("bau_commits") or 0) > vor


def bau_ergebnis_ohne_quittung(state):
    """#1528: Bau-Exit 3, aber diese Runde hat einen Commit hinterlassen.

    Wahr genau dann, wenn `build_returncode == BAU_EX_ENVELOPE`,
    `bau_commits_vor_runde` ein `int` ist und `bau_commits` darueber liegt.
    Fehlende Felder -> False (altes Verhalten: Infra-Panne).
    """
    if state.get("build_returncode") != BAU_EX_ENVELOPE:
        return False
    return _commit_in_runde(state)


def bau_ergebnis_trotz_stille(state):
    """#3340: Adapter-Stille mit Commit dieser Runde; Test und Audit entscheiden."""
    return (state.get("build_returncode") == BAU_EX_RUN_ERROR
            and state.get("bau_adapter_abbruch") in BAU_ABBRUCH_MIT_ERGEBNIS
            and _commit_in_runde(state))


def bau_ergebnis_vorhanden(state):
    """Ein Commit dieser Runde traegt trotz fehlender Quittung oder Stille."""
    return bau_ergebnis_ohne_quittung(state) or bau_ergebnis_trotz_stille(state)


def nachbau_log(state):
    """Werkzeug-Ausfall ist keine neue inhaltliche Vorrunde (#6048)."""
    return [eintrag for eintrag in (state.get("eskalation_log") or [])
            if eintrag.get("situation") != "BAU_WERKZEUG_AUSFALL"]


def e2_einwand_aktuell(state, eintrag):
    """Wortlaut gehoert nachweislich zum Bericht des letzten NO-GO."""
    return (bool(state.get("e2_maengel"))
            and bool(state.get("e2_report_fp"))
            and state["e2_report_fp"] == eintrag.get("e2_report_fp"))


def nachbau_leer_lage(state):
    """Leerer Nachbau nach Test-Rot oder Audit-NO-GO mit aussagekraeftigem Test.

    Vorrunde: TEST_ROT, BAU_FEHLER mit Quelle test oder PRUEF_NO_GO mit
    Ziel bauen ohne Abbruch, gespeichertem Einwand (e2_maengel) und jetzt
    gruenem Test. Ohne Wortlaut bleibt BAU_MELDUNG terminal. Der Test ist in der
    Graph-Kette bereits erneut gelaufen. Nur die strukturierte Art entscheidet,
    nie der freie Bericht. Alt-Umschlaege schreibt build_node als Art "".
    Nur handgebaute/alte Zustaende ohne Schluessel gelten laut Korrektur 2
    als leer (unveraenderte Abnahme-Beispiele); build_node setzt ihn immer.
    """
    log = nachbau_log(state)
    return (state.get("build_returncode") == BAU_EX_ENVELOPE
            and bool(state.get("bau_meldung"))
            and state.get("bau_meldung_art", "leer") == "leer"
            and int(state.get("versuche_inhalt") or 0) > 0
            and bool(log) and (log[-1].get("situation") == "TEST_ROT"
                               or (log[-1].get("situation") == "BAU_FEHLER"
                                   and log[-1].get("quelle") == "test")
                               or (log[-1].get("situation") == "PRUEF_NO_GO"
                                   and log[-1].get("ziel") == "bauen"
                                   and not log[-1].get("abbruch")
                                   and state.get("test_returncode") == 0
                                   and e2_einwand_aktuell(state, log[-1])))
            and not bau_ergebnis_vorhanden(state)
            and state.get("test_returncode") is not None
            and not _test_infra(state) and not _test_stale(state))


def classify(state, pruef_report=None, quelle="pruefung"):
    """Zustand -> Situations-Art. Praezedenz strikt in Tabellen-Reihenfolge.

    Ausnahme: PRUEF_SECRET schlaegt alles (gleiche Praezedenz-Logik wie
    `gegencheck.exit_verdict`, :305-322).

    `quelle` sagt, WELCHER Knoten gerade zurueckkehrt. Ohne diese Angabe koennte
    ein alter roter Testwert im State eine frische Pruef-Situation ueberschreiben.
    """
    if quelle not in QUELLEN:
        raise ValueError("classify: quelle=%r unbekannt (%s)"
                         % (quelle, "|".join(QUELLEN)))
    report = pruef_report if isinstance(pruef_report, dict) else {}
    code = _exit_code(state, report)

    # PRUEF_SECRET schlaegt alles — ein Geheimnis-Riegel ist ein P0-Ereignis.
    if code == gegencheck.EX_SECRET:
        return Situation.PRUEF_SECRET

    if quelle != "bau" and state.get("rot_tor_exit") == 3:
        return Situation.PRUEF_INFRA_ROT_TOR

    if quelle in ("bau", "test"):
        # Der Bau lief unmittelbar vor dem Test — sein Fehlschlag ist frisch.
        # W-KONT-GRAPH-B1-SECRET-1: der Geheimnis-Riegel des Baus (Exit 4 =
        # build.EX_SECRET) ist terminal und steht VOR dem Kontingent- und dem
        # BAU_FEHLER-Zweig. Wurzel-Fix an der Klassifikation — kein Sonderpfad
        # neben der Reaktions-Tabelle. PRUEF_SECRET behaelt seinen Vorrang davor.
        if state.get("build_returncode") == BAU_EX_SECRET:
            return Situation.BAU_SECRET
        # W-KONT-4-INTEG: Exit 7 (belegtes Kontingent-Ende, build.EX_KONTINGENT)
        # ist eine Infra-Lage und steht VOR dem BAU_FEHLER-Zweig.
        if state.get("build_returncode") == BAU_EX_KONTINGENT:
            return Situation.BAU_KONTINGENT
        ohne_quittung = bau_ergebnis_vorhanden(state)
        if state.get("build_returncode") == BAU_EX_ENVELOPE:
            belegt = bool(state.get("bau_werkzeug_ausfall"))
            if belegt and not _commit_in_runde(state):
                return Situation.BAU_WERKZEUG_AUSFALL
            if state.get("bau_meldung"):
                ergebnis_werten = (_commit_in_runde(state)
                                   and (belegt or state.get("bau_meldung_art") == "leer"))
                if not ergebnis_werten:
                    if quelle == "test" and nachbau_leer_lage(state):
                        return Situation.NACHBAU_LEER
                    return Situation.BAU_MELDUNG
            if not ohne_quittung:
                return Situation.BAU_ENVELOPE
        if (state.get("build_returncode") == BAU_EX_RUN_ERROR
                and state.get("bau_wahl_lage") == BAU_WAHL_KEIN_MODELL_FREI):
            return Situation.BAU_KEIN_MODELL
        if _bau_fehler(state) and not ohne_quittung:
            return Situation.BAU_FEHLER
        if quelle == "test":
            if _test_infra(state):
                return Situation.TEST_INFRA
            if _test_rot(state):
                return Situation.TEST_ROT
            if _test_stale(state):
                return Situation.TEST_STALE
        return Situation.GRUEN

    # --- quelle == "pruefung" ------------------------------------------------
    # Ein nicht pruefbarer Pflichtlauf ist auch bei widerspruechlichem Exit nie GO.
    if report.get("nicht_pruefbar") == "kontingent":
        return Situation.PRUEF_INFRA_LIMIT
    if code == gegencheck.EX_GO:
        # Exit 0 ist per Vertrag (gegencheck.py:24-42) GO. Das Test-Gate muss
        # zusaetzlich gruen sein, sonst ist der Lauf nicht GRUEN.
        if _test_rot(state):
            return Situation.TEST_ROT
        if _test_stale(state):
            return Situation.TEST_STALE
        return Situation.GRUEN
    if code == gegencheck.EX_NO_GO:
        if report.get("parse_fehler") or not report.get("findings"):
            return Situation.PRUEF_UNPARSBAR
        nogos = [f for f in report["findings"]
                 if isinstance(f, dict) and f.get("verdict") == "NO-GO"]
        if nogos and all(f.get("bindend") is False and f.get("unter_schwelle") for f in nogos):
            if _test_rot(state):
                return Situation.TEST_ROT
            if _test_stale(state):
                return Situation.TEST_STALE
            return Situation.GRUEN
        # Nur strukturierte Belege loesen Neubau aus; sonst Pruefer tauschen.
        if nogos and not any(_nogo_belegt(f) for f in nogos):
            return Situation.PRUEF_NO_GO_UNBELEGT
        return Situation.PRUEF_NO_GO
    if code == gegencheck.EX_UNPARSED:
        # 80-t1365: ausdrueckliche Blockade tauscht den Pruefer, nicht den Bauer.
        if any(isinstance(f, dict) and f.get("pruefblockade")
               for f in report.get("findings") or []):
            return Situation.PRUEF_NO_GO_UNBELEGT
        return Situation.PRUEF_UNPARSBAR
    if code == gegencheck.EX_RUN_ERROR:
        # Exit 1 buendelt VIER Ursachen (gegencheck.py:316). Ohne die
        # Aufschluesselung liesse sich eine Infrastruktur-Panne nicht von einem
        # inhaltlichen Fehler trennen. Ist das JSON unlesbar, koennen wir das
        # NICHT trennen -> fail-closed UNBEKANNT statt geraten.
        if report.get("parse_fehler"):
            return Situation.UNBEKANNT
        # Wie Plan- und Beispiel-Stationen: das NO-GO geht vor der Stoerung.
        if _nogo_neben_stoerung(report):
            return Situation.PRUEF_NO_GO
        exits = _adapter_exits(report)
        # W7b §D: an evidenced provider account refusal beats a timeout.
        # W7's exporter filter is reused, not relaxed. Plain model prose
        # containing 'usage limit' cannot override a time limit.
        # #5871: eine Anbieter-Stoerung ist kein Konto-Limit; das Urteil faellt
        # allein `gegencheck.ist_anbieter_stoerung`, fuer beide Limit-Stellen.
        ohne_stoerung = []
        for f in report.get("findings") or []:
            if (not _ist_fehlschlag(f) or gegencheck.ist_pruefer_leerlauf(f)[0]
                    or gegencheck.ist_anbieter_stoerung(f)[0]):
                continue
            ohne_stoerung.append(f)
            if _text(f.get("abbruch_grund")).startswith("kontingent"):
                return Situation.PRUEF_INFRA_LIMIT
            if any(all(m in zeile for m in ("level=ERROR", "error.error="))
                   and _MUSTER_LIMIT.search(zeile)
                   for zeile in _ohne_exporter_zeilen(
                       _text(f.get("stderr_tail"))).splitlines()):
                return Situation.PRUEF_INFRA_LIMIT
        if 4 in exits:
            return Situation.PRUEF_INFRA_TIMEOUT
        if 5 in exits:
            return Situation.PRUEF_INFRA_FEHLT
        if any(_ist_fehlschlag(f)
               and f.get("abbruch_grund") == "pi_antwort_zu_lang"
               for f in report.get("findings") or []):
            # #4822: benannter Adapter-Grund, unabhaengig von Kind-stderr/rc.
            # Vor dem stderr-Standardpfad, aber hinter Secret/Limit/Timeout/Fehlt.
            return Situation.PRUEF_ANTWORT_ZU_LANG
        if report.get("findings"):
            # W2/S2.1+S2.2: nach GRUND aufgeteilt. LIMIT hat seit S5.6b/
            # ROUTE-01 eine eigene Reaktion (sofortiger Wechsel, kein Infra-
            # Versuch); Fehl-Einordnung ist nicht bloss ein anderes Etikett.
            #
            # Reihenfolge, korrigiert nach Audit-Befund 2 (2026-08-06):
            # erkanntes Muster > irgendein Fehlertext > spurlos > Rest.
            # `PRUEF_LEERLAUF` steht bewusst NACH `TRANSIENT`, weil bei zwei
            # Pruefern ein spurloser Befund neben einem mit Fehlertext stehen
            # kann — dann traegt der BERICHT eine Spur, und "spurlos" waere
            # falsch. Befragt werden nur GESCHEITERTE Befunde (`_ist_fehlschlag`).
            # W7 E3, MEMO_Pruefer-Ausfaelle.md:1131 (429) und :702 (403):
            # LangSmith-Exporter ist kein Anbieter-Fehler. Nur diese Zeilen
            # fuer die Klassifikation ausblenden; Rohbefund bleibt erhalten.
            # Eine echte 429-Zeile daneben muss weiterhin LIMIT ergeben.
            tails = [_ohne_exporter_zeilen(tail) for tail in _stderr_tails(report)]
            # #5871: fuer LIMIT zaehlen nur Befunde ohne Stoerung; in `tails`
            # bleiben alle, damit die TRANSIENT-Lage unten greift.
            if any(_MUSTER_LIMIT.search(_ohne_exporter_zeilen(
                    _text(f.get("stderr_tail")))) for f in ohne_stoerung):
                return Situation.PRUEF_INFRA_LIMIT
            if any(_MUSTER_SERVER.search(t) for t in tails if t):
                return Situation.PRUEF_INFRA_SERVER
            if any(t for t in tails):
                return Situation.PRUEF_INFRA_TRANSIENT
            if _ist_leerlauf(report):
                return Situation.PRUEF_LEERLAUF
            # S2.3 — was in KEINE benannte Lage faellt, bleibt exakt hier:
            # PRUEF_INFRA_SONST, also beim heutigen Verhalten (wiederholen,
            # dann Pruefer tauschen). `UNBEKANNT` bleibt dem unlesbaren JSON
            # und dem befundlosen Bericht vorbehalten (:618-619, unten) — die
            # frueher hier geplante Verschaerfung ist zurueckgezogen
            # (Pruefer-Blocker Runde 3, 2026-08-06).
            return Situation.PRUEF_INFRA_SONST
        return Situation.UNBEKANNT
    return Situation.UNBEKANNT


# =========================================================================== #
# A1.6/A1.7 — Reissleine, Konfigurations-Ort, Budgets
# =========================================================================== #
#: Jeder Wert mit Zahl + Quelle + Konsequenz (P0 "keine stillen Limits").
DEFAULT_POLICY = {
    # Reissleine: False -> `entscheide` liefert immer ziel="ende"/achse="keine";
    # der Ablauf verhaelt sich exakt wie ohne Eskalation (gerade Kette).
    "aktiv": True,
    # Bauplan-Vorgabe BAUPLAN_Bausystem_Zustandsmaschine_LangGraph.md:89:
    # Obergrenze 2 Stufen -> danach proposals-Eintrag.
    "max_stufen": 2,
    # Schutz gegen Kreisen mit STAENDIG NEUEN Fingerabdruecken (die heben die
    # Stufe nicht). 6 = 2 Stufen x 3 Wiederhol-Ziele.
    "max_versuche_gesamt": 6,
    # Audit-Runden: Wert 2 = Schleifen-Schutz des Graphen (frueher AGENTS.md Halte-Liste (5)
    # "hoechstens ZWEI Ueberarbeitungs-Runden"; seit K1 #1981 entscheidet Halt (5) nach Gewicht,
    # nicht nach Rundenzahl). Quelle:
    # Befund 76-t1265 (7 Bau-Runden gegen je ein belegtes NO-GO, weil jeder neue
    # Fingerabdruck die Stufe stehen laesst). Konsequenz: das DRITTE belegte
    # Audit-NO-GO (PRUEF_NO_GO) ohne GO dazwischen bricht ab (der Graph bessert nicht endlos
    # selbst nach) und meldet an den Router, der nach Gewicht entscheidet — unabhaengig vom
    # Fingerabdruck.
    "max_audit_runden": 2,
    # EIGENER Topf: eine Werkzeug-Panne darf keine Eskalations-Stufe verbrennen
    # und keine inhaltliche Blockade melden.
    "max_infra_versuche": 2,
    # EIGENER Topf fuer veraltete Test-Stempel (wanderndes HEAD).
    "max_stale": 2,
    # Wanduhr ab Lauf-Beginn, geprueft VOR jedem Wiederholungs-Sprung.
    "max_laufzeit_s": 3600,
    # Verbrauchs-Deckel fuer Modell-Wechsel (jeder kostet Geld).
    "max_modell_wechsel": 2,
    "reaktionen": DEFAULT_REAKTIONEN,
    "effort_leiter": {k: list(v) for k, v in EFFORT_LEITER.items()},
    "effort_start": {},  # ohne ausdrueckliche Policy gilt die Modell-Regel
}

_POLICY_SCHLUESSEL = frozenset(DEFAULT_POLICY)
_POLICY_INT = ("max_stufen", "max_versuche_gesamt", "max_audit_runden",
               "max_infra_versuche",
               "max_stale", "max_laufzeit_s", "max_modell_wechsel")


def lade_policy(pfad=None):
    """DEFAULT_POLICY, ueberschrieben durch die optionale JSON-Datei.

    Abwesenheit der Datei ist GUELTIG (Default-Konfiguration). Laden ist
    fail-closed: unbekannter Schluessel oder unbekannter Wert in
    ziel/achse/slot/zaehler/richtung -> ValueError mit Klartext, NIE stilles
    Ignorieren.
    """
    p = Path(pfad) if pfad else POLICY_PATH
    policy = dict(DEFAULT_POLICY)
    if not p.is_file():
        return policy
    try:
        roh = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("Eskalations-Policy %s nicht lesbar: %s" % (p, exc)) from exc
    if not isinstance(roh, dict):
        raise ValueError("Eskalations-Policy %s: erwartet ein JSON-Objekt" % p)
    unbekannt = set(roh) - _POLICY_SCHLUESSEL
    if unbekannt:
        raise ValueError(
            "Eskalations-Policy %s: unbekannte Schluessel %s (erlaubt: %s)"
            % (p, ", ".join(sorted(unbekannt)), ", ".join(sorted(_POLICY_SCHLUESSEL)))
        )
    for k in _POLICY_INT:
        if k in roh:
            if not isinstance(roh[k], int) or isinstance(roh[k], bool) or roh[k] < 0:
                raise ValueError(
                    "Eskalations-Policy %s: %s=%r muss eine nicht-negative "
                    "Ganzzahl sein" % (p, k, roh[k])
                )
    if "aktiv" in roh and not isinstance(roh["aktiv"], bool):
        raise ValueError("Eskalations-Policy %s: aktiv=%r muss bool sein"
                         % (p, roh["aktiv"]))
    policy.update(roh)
    # Werte-Pruefung der Tabelle (wirft ValueError bei unbekanntem ziel/achse/...)
    policy["reaktionen"] = policy.get("reaktionen") or DEFAULT_REAKTIONEN
    _baue_reaktionen(policy["reaktionen"])
    for cli, leiter in (policy.get("effort_leiter") or {}).items():
        if cli not in EFFORT_LEITER:
            raise ValueError(
                "Eskalations-Policy %s: effort_leiter fuer unbekannte CLI %r"
                % (p, cli)
            )
        if not leiter:
            raise ValueError("Eskalations-Policy %s: effort_leiter[%r] ist leer"
                             % (p, cli))
    return policy


def eskalation_aktiv(policy=None, cli_wert=None, env=None):
    """Reissleine an drei Orten: Policy-Datei · Kommandozeile · Umgebung.

    `--eskalation off` (cli_wert) und `KS_ESKALATION=off` schalten hart ab;
    beide schlagen die Policy. Rueckgabe True/False.
    """
    env = os.environ if env is None else env
    if str(cli_wert or "").strip().lower() == "off":
        return False
    if str(env.get("KS_ESKALATION", "")).strip().lower() == "off":
        return False
    return bool((policy or DEFAULT_POLICY).get("aktiv", True))


# =========================================================================== #
# A1.5 — die eine Entscheidungs-Funktion
# =========================================================================== #
class Entscheidung(NamedTuple):
    """Ergebnis von `entscheide()`. `grund` ist NIE leer (Zusicherung unten):
    eine Entscheidung ohne Begruendung waere eine stille Entscheidung."""

    ziel: str
    achse: str
    slot: str
    neue_stufe: int
    pruefer_override: list        # [(slot_index, cli, model), ...]
    effort_override: list         # [(slot_index, wert), ...]
    grund: str
    fingerprint: str
    abbruch: bool
    situation: Situation
    zaehler: str
    ruecksetzen: bool             # A1.8: Historie + Overrides leeren
    # W7/S7.1 — WER weichen musste, WER nachrueckt, WARUM. Rein beschreibend:
    # `pruefer_override` bleibt die steuernde Angabe, dieses Feld wird nur
    # weitergereicht, damit der Wechsel im BEFUNDPAKET landet und nicht bloss
    # im Graph-Zustand haengen bleibt. None, wo kein Pruefer ersetzt wird.
    wechsel_vermerk: Optional[dict]
    bau_ausschluss_art: Optional[str] = None
    # E3 (SYS-MODELLWAHL-NEU-01 W-MW-2): Grund/Zeit, wenn eine Wahl nur am
    # leeren Kontingent scheiterte (wie im gegencheck-Bericht benannt).
    nicht_pruefbar: Optional[str] = None
    kontingent_bis: Optional[str] = None


def _ent(**kw):
    kw.setdefault("pruefer_override", [])
    kw.setdefault("effort_override", [])
    kw.setdefault("abbruch", False)
    kw.setdefault("ruecksetzen", False)
    kw.setdefault("zaehler", "")
    kw.setdefault("slot", "")
    kw.setdefault("wechsel_vermerk", None)   # W7/S7.1
    ent = Entscheidung(**kw)
    if not ent.grund.strip():
        raise ValueError("Entscheidung ohne Grund ist verboten (stille Entscheidung)")
    return ent


def _bau_effort_hinweis():
    """LAUT, nicht still (P0): die Bau-Denkstufe ist in dieser Welle bewusst
    NICHT verdrahtet — ROUTER-NACHTRAG N5 (Scope-Disziplin: `build.py` kennt
    zwar `--effort`, das Wiring waere aber eine zusaetzliche Baustelle ohne
    belegten Bedarf). Die Stufe steigt trotzdem, der naechste identische
    Fehlschlag zieht Stufe 2 (Modellwechsel auf den Bauer)."""
    return ("HINWEIS (ROUTER-NACHTRAG N5, kein stilles Limit): die Bau-Denkstufe "
            "ist in W-GRAPH-5 bewusst NICHT verdrahtet — es wird KEIN --effort an "
            "build.py gereicht. Die Stufe zaehlt trotzdem; der naechste identische "
            "Fehlschlag zieht Stufe 2 (Modellwechsel auf den Bauer).")


def _pairing_slots(state, policy=None, pruef_report=None):
    """Die aktuell adressierten Pruefer-Slots als [(cli, model), ...].

    Basis ist ausschliesslich das tatsaechlich gelaufene Paar aus den Findings
    des Vorlauf-Reports. Eine frische Registry-Ziehung waere ein anderes Paar und
    wuerde Effort oder Familien-Ausschluss auf die falschen Modelle anwenden.
    Bereits im State stehende `pruefer_override`-Eintraege ueberlagern die
    Report-Basis unveraendert. Fehlt der Beleg, wird kein Name erfunden.
    """
    report = pruef_report if pruef_report is not None else state.get("pruefen_report")
    slots = []
    for finding in (report or {}).get("findings") or []:
        if not isinstance(finding, dict) or not finding.get("cli") or not finding.get("model"):
            continue
        # #5420: `platz` ist optional (nur bei umbenanntem Start) und gehoert in
        # den Pin, sonst zaehlt die Wiederholung einen anderen Rotations-Platz.
        slots.append([finding["cli"], finding.get("platz") or finding["model"]])
    for eintrag in state.get("pruefer_override") or []:
        try:
            idx, cli, model = eintrag
        except (TypeError, ValueError):
            continue
        if 0 <= int(idx) < len(slots):
            slots[int(idx)] = [cli, model]
    return [(c, m) for c, m in slots]


#: W7/S7.1 — steht im Vermerk, wenn der Vorgaenger aus dem Befund dieses Laufs
#: nicht belegbar ist. KEIN Platzhalter zum Wegschauen: er sagt aus, dass ein
#: Wechsel stattgefunden hat UND dass die alte Besetzung unbelegt ist. Ein
#: geratener Name waere schlimmer (W7-R3/R6), Schweigen ebenfalls (W7-R9).
UNBEKANNT = "unbekannt"


def _wer_lief(pruef_report, slot):
    """W7/S7.1 — WER in diesem Slot TATSAECHLICH gelaufen ist, oder `UNBEKANNT`.

    AUDIT-BLOCKER W7-R3 (openai/gpt-5.6-sol, 2026-08-10, angenommen): Seit W5
    waehlt `gegencheck.waehle_pairing` das Paar dynamisch aus den Zugangslisten.
    Wahrheitsquelle fuer den Vermerk ist deshalb der Befund, nie eine abgeleitete
    oder eingefrorene Liste.

    AUDIT-BLOCKER W7-R6 (openai/gpt-5.6-sol, Runde 5, angenommen): die erste
    Fassung fiel bei fehlendem Befund auf die abgeleitete Besetzung zurueck
    ("wenigstens die beste verfuegbare Angabe"). Das war derselbe Fehler noch
    einmal, nur seltener: eine erfundene Angabe ist keine Angabe. Es gibt
    deshalb KEINEN Rueckfall auf die Handliste.

    AUDIT-BLOCKER W7-R9 (openai/gpt-5.6-sol, Runde 6, Hans-Entscheid 2026-08-10
    "Auflösung C"): R6 riss dabei ein neues Loch — ohne belegbare Identitaet
    entstand GAR KEIN Vermerk, das Modell wurde aber trotzdem getauscht. Ein
    unsichtbarer Wechsel, also genau das, was S7.1 abschafft. Gemessen
    erreichbar: `rc=1` mit einem Befund-Eintrag ohne `cli`/`model`
    (PRUEF_INFRA_SONST, Stufe 1) und `rc=4` mit leerer Befundliste
    (PRUEF_UNPARSBAR, Stufe 1).

    Aufloesung: `UNBEKANNT` statt Schweigen und statt Raten. Der Wechsel steht
    im Befund, und die Angabe sagt ehrlich, dass der Vorgaenger aus diesem Lauf
    nicht belegbar ist — dieselbe Haltung wie bei den Kartenwerten
    ("fehlt der Beleg -> '?', nie erfinden"). Bewusst NICHT gewaehlt wurde der
    fail-closed-Abbruch: er waere eine Verhaltensaenderung an der STEUERUNG und
    stoppte eine Eskalation, die geholfen haette.

    Wahrheitsquelle ist allein der BEFUND des Laufs: dort steht je Slot, wer
    wirklich geantwortet hat.

    SYS-MODELLWAHL-01 W4': Dieselbe Report-Quelle speist jetzt auch Effort und
    Familien-Ausschluss; Berichterstattung und Steuerung driften nicht mehr.
    """
    findings = (pruef_report or {}).get("findings") or []
    if 0 <= slot < len(findings):
        f = findings[slot]
        if isinstance(f, dict) and f.get("cli") and f.get("model"):
            return f["cli"], f["model"]
    return UNBEKANNT, UNBEKANNT


def _schuld_slot(report):
    """Index des Pruefer-Slots, der den Fehlschlag verursacht hat.

    Ordnung: erst ein Lauf-Fehler (adapter_exit != 0), dann ein fehlendes
    Verdikt, dann ein NO-GO. Kein Treffer -> Slot 0 (deterministisch, nie raten).
    """
    findings = (report or {}).get("findings") or []
    for i, f in enumerate(findings):
        if isinstance(f, dict) and f.get("adapter_exit") not in (0, None):
            return i
    for i, f in enumerate(findings):
        if isinstance(f, dict) and f.get("verdict") is None:
            return i
    for i, f in enumerate(findings):
        if isinstance(f, dict) and f.get("verdict") == "NO-GO":
            return i
    return 0


def _erlaubte_pruefer_slots(state, pruef_report):
    """Nur Plan/Audit duerfen einen Slot belegen; Alt-Reports bleiben lesbar."""
    report = pruef_report if pruef_report is not None else state.get("pruefen_report")
    art = (report or {}).get("pruef_art")
    return (1, 2) if art in (None, "plan", "audit") else (2,)


def _effort_fuer_alle_slots(state, stufe, richtung, policy, pruef_report=None):
    """Pro Pruefer-Slot den fuer SEINE CLI gueltigen Wert (A1.4c).

    Heute reicht `gegencheck.py:341` EINEN --effort-Wert an BEIDE Pruefer durch —
    ein fuer die eine CLI gueltiger Wert kann fuer die andere ungueltig sein.
    """
    leitern = policy.get("effort_leiter") or EFFORT_LEITER
    starts = policy.get("effort_start") or {}
    slots = _pairing_slots(state, pruef_report=pruef_report)
    if len(slots) not in _erlaubte_pruefer_slots(state, pruef_report):
        raise ValueError(
            "Effort: Vorlauf-Report belegt nicht ein oder zwei Pruefer-Slots "
            "(%d belegt) — kein stilles Effort-No-Op" % len(slots)
        )
    out = []
    for i, (cli, _model) in enumerate(slots):
        if cli not in leitern:
            # Nie still weglassen: eine unbekannte CLI ist ein Fehler.
            raise ValueError(
                "Effort: Slot %d laeuft auf unbekannter CLI %r (bekannt: %s)"
                % (i, cli, ", ".join(sorted(leitern)))
            )
        start = starts.get(cli)
        if start is None:
            policy_leiter = tuple(leitern[cli]) != tuple(EFFORT_LEITER[cli])
            start = regel_denkstufe(cli, _model,
                                   leiter=leitern[cli] if policy_leiter else None)
        wert = effort_wert(cli, stufe, richtung, model=_model,
                           leiter=leitern[cli], start=start)
        out.append((i, wert))
    return out


def e3_laufzeit_hinweis(state, policy, jetzt):
    """SYS-GRAPH-STUFE2 E3 — der Melde-Text, wenn die Gesamtzeit gerissen ist.

    Reine Funktion (kein State-Schreiben, keine Uhr — `jetzt` kommt herein),
    damit sie ohne Attrappe pruefbar ist. Gibt "" zurueck, wenn nichts zu melden
    ist: kein Startstempel · Schalter aus · Grenze nicht gerissen.

    WARUM ueberhaupt gemeldet statt abgebrochen (Hans-Einwand 2026-08-05, der
    diese Etappe umgedreht hat): ein Gesamtlaufzeit-Abbruch ist genau das, was
    `adapter_puls.py:15` fuer den Adapter ausschliesst — abgebrochen wird, weil
    etwas fehlschlaegt oder erkennbar kreist, NICHT weil die Uhr ablaeuft. Dazu
    kam die Pruefung VOR der Situations-Leiter und war absolut: die fuer
    `PRUEF_INFRA_SONST` vorgesehenen Stufen kamen im Erstlauf nie zum Zug.

    KEINE Zusicherung ueber Terminierung — das ist eine Entscheidung ueber das
    KRITERIUM. Was den Lauf weiterhin begrenzt: `max_versuche_gesamt` (Summe
    aus inhalt+infra+stale — leere Konten zaehlen NICHT mit, ein leeres Konto
    ist nie ein Abbruchgrund; das Ende kommt aus dem endlichen Konto-Pool von
    build.py (BAU_KEIN_MODELL)),
    `max_infra_versuche`, `max_stale`, `max_stufen`, `max_modell_wechsel` und
    LangGraphs `recursion_limit`; jeder nicht-terminale Ruecksprung erhoeht
    vorher einen Zaehler. Was NICHT begrenzt ist und auch vorher nicht war: ein
    einzelner Unterprozess, der nicht zurueckkehrt.
    """
    start_ts = state.get("lauf_start_ts")
    if start_ts is None or not state.get("e3_laufzeit_melder"):
        return ""
    if not policy.get("aktiv", True):
        # Gegencheck R2 (`gpt-5.6-terra`, zutreffend): bei abgeschalteter
        # Eskalation (A1.6-Reissleine) liefert der Kern eine gerade Kette ohne
        # Stufen und Zaehler. Der Melde-Text verspricht dort eine Begrenzung
        # "ueber die Versuchs-/Stufen-Zaehler", die es gar nicht gibt — und er
        # veraendert einen Grund, der ohne E3 unveraendert waere. Beides falsch,
        # also: bei abgeschalteter Eskalation schweigt der Melder.
        return ""
    laufzeit = jetzt - float(start_ts)
    if laufzeit <= policy["max_laufzeit_s"]:
        return ""
    return (" | ZEIT-MELDER (E3): max_laufzeit_s=%ds ueberschritten "
            "(%.0fs gelaufen) — KEIN Abbruch aus diesem Grund; begrenzt wird "
            "ueber die Versuchs-/Stufen-Zaehler."
            % (policy["max_laufzeit_s"], laufzeit))


#: Wortanfang des Abbruch-Grunds; der Graph ordnet daran den Halt-Anlass zu.
VERTEILER_STOERUNG_ANFANG = "Verteiler-Störung"


def _nogo_neben_stoerung(report):
    """True: belegtes NO-GO, und jeder Ausfall daneben ist eine Verteiler-Stoerung."""
    from verteiler import ist_transportstoerung
    findings = [f for f in report.get("findings") or [] if isinstance(f, dict)]
    ausfaelle = [f for f in findings if _ist_fehlschlag(f)]
    if not all(ist_transportstoerung(f.get("abbruch_grund")) for f in ausfaelle):
        return False
    if not (ausfaelle or ist_transportstoerung(report.get("abbruch_grund"))):
        return False
    return any(f.get("verdict") == "NO-GO" and not _ist_fehlschlag(f) and _nogo_belegt(f)
               for f in findings)


def _verteiler_stoerung(state, pruef_report, quelle):
    """Abbruch-Grund einer Verteiler-Stoerung dieser Runde oder ""."""
    from verteiler import ist_transportstoerung
    if quelle in ("bau", "test"):
        grund = state.get("bau_adapter_abbruch")
        if (state.get("build_returncode") == BAU_EX_RUN_ERROR
                and ist_transportstoerung(grund)):
            return grund
        return ""
    report = pruef_report if isinstance(pruef_report, dict) else {}
    # Nur wo der Lauf an einem Ausfall haengt; ein echtes Urteil eines anderen
    # Pruefers (Exit NO-GO) laeuft den normalen Weg.
    if _exit_code(state, report) != gegencheck.EX_RUN_ERROR:
        return ""
    # Stoerung der Code-Durchsicht: sie steht nicht unter den findings.
    if ist_transportstoerung(report.get("abbruch_grund")):
        return report["abbruch_grund"]
    for f in report.get("findings") or []:
        if (isinstance(f, dict) and _ist_fehlschlag(f)
                and ist_transportstoerung(f.get("abbruch_grund"))):
            return f["abbruch_grund"]
    return ""


def _entscheide_kern(state, pruef_report=None, quelle="pruefung", policy=None,
                     *, jetzt=None):
    """Zustand -> Entscheidung. Rein, ohne Nebenwirkung.

    Ablauf: Reissleine (A1.6) -> `classify` -> GRUEN/Rueckstufung (A1.8) ->
    Terminal-Arten sofort -> Budget-Pruefung (A1.7) -> Fingerabdruck-Vergleich ->
    Stufe bestimmen -> bei achse="modell" die Kandidaten holen (A1.4) mit
    Fremdheits-Ausschluss (A3) -> Entscheidung bauen.

    SYS-GRAPH-STUFE2 E3: ist `e3_laufzeit_melder` gesetzt, bricht die
    Gesamtlaufzeit-Grenze NICHT mehr ab; der gerissene Wert wird stattdessen an
    den Grund der tatsaechlichen Entscheidung gehaengt. Schalter aus (oder Feld
    fehlt) = Abbruch-Weg wie vor E3, Wortlaut unveraendert.
    """
    policy = policy or DEFAULT_POLICY
    jetzt = time.time() if jetzt is None else float(jetzt)
    reaktionen = policy.get("reaktionen")
    tabelle = (REAKTIONEN if reaktionen is DEFAULT_REAKTIONEN
               else _baue_reaktionen(reaktionen or DEFAULT_REAKTIONEN))

    sit = classify(state, pruef_report, quelle)
    fp = fingerprint(sit, state, pruef_report)
    stufe = int(state.get("stufe") or 0)

    if not policy.get("aktiv", True):
        return _ent(
            ziel="ende", achse="keine", neue_stufe=stufe, fingerprint=fp,
            situation=sit,
            grund=("Eskalation abgeschaltet (Reissleine: policy['aktiv']=False / "
                   "--eskalation off / KS_ESKALATION=off). Situation waere %s; der "
                   "Ablauf laeuft wie ohne Eskalation weiter." % sit.value),
        )

    # SYS-RECHNERFREI-01 E3: Verteiler-/Listen-Stoerung ist weder Bauer- noch
    # Pruefer-Ausfall -> benanntes Ende, kein Neubau, kein Modell-Wechsel.
    if sit not in (Situation.BAU_SECRET, Situation.PRUEF_SECRET,
                   Situation.PRUEF_NO_GO):
        stoerung = _verteiler_stoerung(state, pruef_report, quelle)
        if stoerung:
            return _ent(
                ziel="ende", achse="keine", neue_stufe=stufe, fingerprint=fp,
                situation=sit, abbruch=True,
                grund="%s (%s): kein Neubau, kein Modell-Wechsel; Ursache beheben "
                      "und erneut starten." % (VERTEILER_STOERUNG_ANFANG, stoerung),
            )

    # --- A1.8 Rueckstufung nach Erfolg --------------------------------------
    if sit is Situation.GRUEN:
        # WICHTIG: nur ein gruenes PRUEF-Urteil ist ein Erfolg. Ein gruenes
        # GRUEN aus dem Test-Zweig heisst nur "Bau und Test sind sauber,
        # weiter zur Pruefung" — wuerde es zurueckstufen, loeschte jeder
        # Wiederhol-Bau die Fingerabdruck-Historie und die Eskalation koennte
        # NIE eine Stufe steigen.
        erfolg = quelle == "pruefung"
        return _ent(
            ziel="ende", achse="keine",
            neue_stufe=0 if erfolg else stufe,
            fingerprint=fp, situation=sit, ruecksetzen=erfolg,
            grund=("GRUEN (Quelle: %s) — Rueckstufung auf Stufe 0, "
                   "Fingerabdruck-Historie geleert, alle Overrides "
                   "zurueckgesetzt." % quelle) if erfolg else
                  ("GRUEN (Quelle: %s) — Bau und Test sind sauber, weiter zur "
                   "Pruefung. Kein Wiederhol-Sprung, KEINE Rueckstufung "
                   "(Stufe bleibt %d): erst ein gruenes Pruef-Urteil ist ein "
                   "Erfolg." % (quelle, stufe)),
        )

    # #4779: keine Budget-/Fingerabdruck-Stufe und keine Rueckstufung;
    # erst das gruene Pruef-Urteil gilt als Erfolg.
    if sit is Situation.NACHBAU_LEER:
        rot = state.get("test_returncode") != 0
        if rot:
            # Schema-optionales Feld: Alt-Checkpoints/Fremd-Befehl ohne IDs.
            namen = state.get("test_rot_namen") or []
            if namen:
                testtext = ", ".join(namen)
            else:
                tail = state.get("test_output_tail") or []
                letzte = tail[-1] if tail else "keine Ausgabe vorhanden"
                testtext = ("Testname nicht ermittelbar (letzte Ausgabezeile: %s)"
                            % letzte)
            grund = ("NACHBAU_LEER (Quelle: test) ist terminal: Nachbau ohne "
                     "Änderung, Test weiter rot: %s." % testtext)
        else:
            grund = ("NACHBAU_LEER (Quelle: test): Nachbau ohne Änderung, "
                     "Wiederholungs-Test grün, weiter zur Prüfung.")
        grund += " Bauer-Meldung (wörtlich): %s" % state.get("bau_meldung")
        return _ent(ziel="ende", achse="keine", neue_stufe=stufe,
                    fingerprint=fp, situation=sit, abbruch=rot, grund=grund)

    # #6048: genau eine Wiederholung JE LAUF, auch mit Zwischenbefunden.
    # Vor Budgets pruefen, damit der zweite Ausfall seinen Namen behaelt.
    if sit is Situation.BAU_WERKZEUG_AUSFALL and any(
            eintrag.get("situation") == sit.value
            for eintrag in state.get("eskalation_log") or []):
        return _ent(
            ziel="ende", achse="keine", neue_stufe=stufe, fingerprint=fp,
            situation=sit, abbruch=True,
            grund=("BAU_WERKZEUG_AUSFALL nach einer Wiederholung ohne Ausweg: %s"
                   % state.get("bau_werkzeug_ausfall")),
        )

    reihe = tabelle[sit]
    zaehler = reihe[0].zaehler

    # --- Terminal-Arten sofort ----------------------------------------------
    if reihe[0].terminal:
        deutung = _TERMINAL_GRUND[sit]
        if sit == Situation.BAU_KEIN_MODELL and state.get("bau_kontingent_bis"):
            deutung = (
                "Kein Bau-Modell frei; Kontingent: " + kontingent_rueckkehr_text(
                    state["bau_kontingent_bis"],
                    state.get("bau_kontingent_frueher_moeglich", False)) +
                " Kein inhaltlicher Baufehler; ein Mensch entscheidet")
        if sit == Situation.PRUEF_INFRA_LIMIT:
            bilanz = pruef_urteile(pruef_report, state.get("eskalation_log"))
            if bilanz["hat_urteil"]:
                deutung = deutung.replace("kein NO-GO, kein Inhalts-Fehler", pruef_urteile_text(bilanz))
        terminal_grund = ("%s ist terminal (nie wiederholen): %s. Abbruch-Weg "
                          "mit proposals-Eintrag." % (sit.value, deutung))
        if sit == Situation.BAU_MELDUNG:
            terminal_grund += " Bauer-Meldung (wörtlich): %s" % state.get("bau_meldung")
            if _commit_in_runde(state):
                terminal_grund += (
                    " Commit dieser Runde: %s. Falls der Bau trotz Meldung vollständig "
                    "ist: graph_starter.py --von test."
                    % state.get("test_commit_sha"))
        # 80-t1366: Vorab-Fehler des Pruefwerkzeugs bis zum Abbruch durchreichen.
        zeilen = (pruef_report or {}).get("stderr_fehler") or []
        if zeilen:
            terminal_grund += " Ursache aus gegencheck.py: " + " | ".join(zeilen)
        familie_bilanz = (pruef_report or {}).get("keine_zweite_familie")
        if familie_bilanz:
            terminal_grund += " " + gegencheck.zweite_familie_text(familie_bilanz)
        if (pruef_report or {}).get("familien_hinweis"):
            terminal_grund += " " + pruef_report["familien_hinweis"]
        kontingent = (pruef_report or {}).get("nicht_pruefbar") == "kontingent"
        bis = (pruef_report or {}).get("kontingent_bis") if kontingent else None
        if sit == Situation.BAU_KEIN_MODELL:
            bis = state.get("bau_kontingent_bis")
        if bis and sit != Situation.BAU_KEIN_MODELL:
            terminal_grund += " Kontingent: frueheste Rueckkehr %s." % bis
        return _ent(
            ziel="ende", achse="keine", neue_stufe=stufe, fingerprint=fp,
            situation=sit, zaehler=zaehler, abbruch=True,
            grund=terminal_grund,
            nicht_pruefbar="kontingent" if kontingent else None,
            kontingent_bis=bis,
        )

    # --- A1.7 Budgets (jede gerissene Grenze nennt sich im Grund) -----------
    versuche = {
        "inhalt": int(state.get("versuche_inhalt") or 0),
        "infra": int(state.get("versuche_infra") or 0),
        "stale": int(state.get("versuche_stale") or 0),
        "kontingent": int(state.get("versuche_kontingent") or 0),
    }
    start_ts = state.get("lauf_start_ts")
    # `is not None` statt Truthiness: ein Lauf-Start von exakt 0.0 waere sonst
    # still ungeprueft (die Laufzeit-Grenze fiele lautlos aus).
    if start_ts is not None and not state.get("e3_laufzeit_melder"):
        # SYS-GRAPH-STUFE2 E3 — REISSLEINE: Schalter aus (oder Feld fehlt, also
        # Alt-Aufrufer) = exakt der Abbruch-Weg von vor E3, Wortlaut unveraendert.
        # Schalter an: dieser Block wird uebersprungen, die Situations-Leiter
        # laeuft weiter, und `entscheide()` haengt den gerissenen Wert an den
        # Grund der TATSAECHLICHEN Entscheidung (Melde-Weg statt Abbruch-Weg).
        laufzeit = jetzt - float(start_ts)
        if laufzeit > policy["max_laufzeit_s"]:
            return _ent(
                ziel="ende", achse="keine", neue_stufe=stufe, fingerprint=fp,
                situation=sit, zaehler=zaehler, abbruch=True,
                grund=("Grenze max_laufzeit_s=%ds gerissen (%.0fs gelaufen) bei "
                       "Situation %s — Abbruch-Weg."
                       % (policy["max_laufzeit_s"], laufzeit, sit.value)),
            )
    # W-KONT-BAUSCHLEIFE-1 (B3, Ruecknahme von Entscheidung 6 A, Hans
    # 2026-10-06): die Gesamt-Notbremse zaehlt wieder NUR echte Pannen —
    # Summe aus DREI Toepfen. `kontingent` laeuft als reine Anzeige weiter und
    # wird im Grund-Text getrennt ausgewiesen (kein stilles Verschwinden der
    # Zahl).
    # Audit-Runden-Grenze (spezifischer als die Gesamt-Notbremse, steht davor):
    # zaehlt nur belegte Audit-NO-GOs; NUR ein fehlendes Feld (Alt-Zustand)
    # gilt als 0 — ein vorhandener ungueltiger Wert (None, "") wirft laut
    # (int() -> TypeError/ValueError), setzt die Grenze also nie still zurueck.
    audit_runden = int(state.get("audit_nogo_runden", 0))
    if (sit is Situation.PRUEF_NO_GO
            and audit_runden >= policy["max_audit_runden"]):
        return _ent(
            ziel="ende", achse="keine", neue_stufe=stufe, fingerprint=fp,
            situation=sit, zaehler=zaehler, abbruch=True,
            grund=("Grenze max_audit_runden=%d gerissen: %d Ueberarbeitungs-"
                   "Runden gegen belegte Audit-NO-GOs ohne GO — Audit-Runden-Grenze "
                   "erreicht, Router entscheidet nach Gewicht (Halt 5): Einwand aendert "
                   "Ziel oder loest Nicht-Rueckholbares aus -> Hans; sonst Router bessert "
                   "nach oder legt die Gegenposition in die Bilanz — Abbruch-Weg."
                   % (policy["max_audit_runden"], audit_runden)),
        )
    gesamt = versuche["inhalt"] + versuche["infra"] + versuche["stale"]
    if gesamt >= policy["max_versuche_gesamt"]:
        return _ent(
            ziel="ende", achse="keine", neue_stufe=stufe, fingerprint=fp,
            situation=sit, zaehler=zaehler, abbruch=True,
            grund=("Grenze max_versuche_gesamt=%d gerissen (%d Versuche: "
                   "inhalt=%d infra=%d stale=%d; kontingent=%d nicht "
                   "mitgezaehlt) bei Situation %s — Abbruch-Weg."
                   % (policy["max_versuche_gesamt"], gesamt, versuche["inhalt"],
                      versuche["infra"], versuche["stale"],
                      versuche["kontingent"], sit.value)),
        )
    # Kontingent fliesst NICHT in gesamt ein (Ruecknahme von Entscheidung 6 A,
    # W-KONT-BAUSCHLEIFE-1, Hans 2026-10-06): ein leeres
    # Konto ist nie ein Abbruchgrund — das Ende kommt aus dem endlichen
    # Konto-Pool von build.py (BAU_KEIN_MODELL). Der
    # Infra-Topf enthaelt ausschliesslich echte Pannen, auch nach
    # vorangegangenen leeren Konten.
    if (zaehler == "infra"
            and versuche["infra"] >= policy["max_infra_versuche"]):
        return _ent(
            ziel="ende", achse="keine", neue_stufe=stufe, fingerprint=fp,
            situation=sit, zaehler=zaehler, abbruch=True,
            grund=("Grenze max_infra_versuche=%d gerissen (%d Infrastruktur-"
                   "Pannen) bei Situation %s — Abbruch-Weg."
                   % (policy["max_infra_versuche"], versuche["infra"], sit.value)),
        )
    if zaehler == "stale" and versuche["stale"] >= policy["max_stale"]:
        return _ent(
            ziel="ende", achse="keine", neue_stufe=stufe, fingerprint=fp,
            situation=sit, zaehler=zaehler, abbruch=True,
            grund=("Grenze max_stale=%d gerissen (%d veraltete Test-Stempel) bei "
                   "Situation %s — Abbruch-Weg (wanderndes HEAD)."
                   % (policy["max_stale"], versuche["stale"], sit.value)),
        )

    # --- Fingerabdruck-Vergleich + Stufe ------------------------------------
    historie = list(state.get("fingerprint_historie") or [])
    if zaehler == "stale":
        # TEST_STALE verbraucht KEIN Eskalations-Kontingent (eigener Deckel oben).
        neue_stufe = stufe
        fp_hinweis = "veralteter Stempel — keine Stufen-Aenderung"
    elif zaehler == "kontingent":
        neue_stufe = stufe
        fp_hinweis = "leeres Konto — keine Stufen-Aenderung"
    elif all(r.achse == "keine" for r in reihe):
        # Eine reine Wiederhol-Reihe hat keine Eskalations-Achse. Ihre
        # Wiederholungen begrenzt das Versuch-Budget, nicht die Modell-Stufe.
        # Sonst erbt z.B. der erste Inhaltsfehler die Stufe einer Datei-Sperre.
        neue_stufe = stufe
        fp_hinweis = "keine Eskalations-Achse — keine Stufen-Aenderung"
    elif fp in historie:
        neue_stufe = stufe + 1
        fp_hinweis = "gleicher Fingerabdruck %s wie zuvor -> Stufe steigt" % fp
    else:
        neue_stufe = max(stufe, 1)
        fp_hinweis = ("neuer Fingerabdruck %s -> Fortschritt, Stufe bleibt %d"
                      % (fp, neue_stufe))

    if neue_stufe > policy["max_stufen"]:
        return _ent(
            ziel="ende", achse="keine", neue_stufe=neue_stufe, fingerprint=fp,
            situation=sit, zaehler=zaehler, abbruch=True,
            grund=("Obergrenze max_stufen=%d gerissen (Stufe %d angefordert, %s) "
                   "bei Situation %s — Abbruch-Weg mit proposals-Eintrag, KEINE "
                   "Pause im Ablauf."
                   % (policy["max_stufen"], neue_stufe, fp_hinweis, sit.value)),
        )

    idx = min(max(1, neue_stufe), len(reihe)) - 1
    reaktion = reihe[idx]
    basis_grund = ("%s (Quelle: %s) -> Stufe %d, Ziel '%s', Achse '%s'. %s."
                   % (sit.value, quelle, neue_stufe, reaktion.ziel,
                      reaktion.achse, fp_hinweis))
    if sit is Situation.BAU_ENVELOPE:
        basis_grund += " Modell-Wechsel: keine verwertbare Quittung (Bau-Exit 3)."
    if sit is Situation.BAU_WERKZEUG_AUSFALL:
        basis_grund += (" Einmalige Wiederholung mit gleichem Modell; Ausfall: %s"
                        % state.get("bau_werkzeug_ausfall"))

    # --- Achse "keine" -------------------------------------------------------
    if reaktion.achse == "keine":
        return _ent(
            ziel=reaktion.ziel, achse="keine", slot=reaktion.slot,
            neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
            zaehler=zaehler, grund=basis_grund,
        )

    # --- Achse "effort" ------------------------------------------------------
    if reaktion.achse == "effort":
        if reaktion.slot == "bauer":
            return _ent(
                ziel=reaktion.ziel, achse="effort", slot="bauer",
                neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
                zaehler=zaehler,
                grund=basis_grund + " " + _bau_effort_hinweis(),
            )
        slots = _pairing_slots(state, pruef_report=pruef_report)
        if sit is Situation.PRUEF_UNPARSBAR and len(slots) not in _erlaubte_pruefer_slots(state, pruef_report):
            # SYS-GRAPH-PFLEGE-02 E1: eine unlesbare Pruefer-Ausgabe (Exit 2
            # mit parse_fehler bzw. ohne Funde) belegt kein gelaufenes Paar.
            # Eine Denkstufe liesse sich keinem Modell zuordnen; ein geratenes
            # Paar waere schlimmer. Darum laut: die Pruefung laeuft unveraendert
            # erneut, der gleiche Fingerabdruck hebt danach auf den Wechsel.
            return _ent(
                ziel=reaktion.ziel, achse="keine", slot="pruefer",
                neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
                zaehler=zaehler,
                grund=(basis_grund + " Denkstufe nicht anwendbar: die "
                       "unlesbare Pruefer-Ausgabe belegt %d statt 1 oder 2 Pruefer-"
                       "Slots — Pruefung laeuft unveraendert erneut, kein "
                       "Neubau." % len(slots)),
            )
        eff = _effort_fuer_alle_slots(
            state, neue_stufe, reaktion.richtung, policy, pruef_report)
        # Der naechste Gegencheck muss exakt das Paar bekommen, auf das die
        # slot-spezifischen Effort-Werte berechnet wurden. Beide Slots werden
        # deshalb aus dem Vorlauf-Report festgeschrieben; `_fuelle_paar` fuellt
        # bei einem Voll-Override nichts aus einer neuen Registry-Ziehung nach.
        pins = [(i, cli, model) for i, (cli, model) in enumerate(slots)]
        return _ent(
            ziel=reaktion.ziel, achse="effort", slot="pruefer",
            neue_stufe=neue_stufe, pruefer_override=pins,
            effort_override=eff, fingerprint=fp,
            situation=sit, zaehler=zaehler,
            grund=(basis_grund + " Denkstufe %s je Pruefer-Slot (CLI-eigene "
                   "Leiter): %s."
                   % (reaktion.richtung or "unveraendert",
                      ", ".join("Slot %d=%s" % (i, w) for i, w in eff) or "keine")),
        )

    # --- Achse "modell" ------------------------------------------------------
    wechsel = int(state.get("modell_wechsel") or 0)
    if zaehler != "kontingent" and wechsel >= policy["max_modell_wechsel"]:
        return _ent(
            ziel="ende", achse="keine", neue_stufe=neue_stufe, fingerprint=fp,
            situation=sit, zaehler=zaehler, abbruch=True,
            grund=("Grenze max_modell_wechsel=%d gerissen (%d Wechsel) bei "
                   "Situation %s — Abbruch-Weg."
                   % (policy["max_modell_wechsel"], wechsel, sit.value)),
        )

    if reaktion.slot == "pruefer":
        slots = _pairing_slots(state, pruef_report=pruef_report)
        ziel_slot = _schuld_slot(pruef_report)
        if ziel_slot >= len(slots):
            ziel_slot = 0
        aus = set()
        for i, (_cli, model) in enumerate(slots):
            if i != ziel_slot:
                f = gegencheck.familie(model)
                if f:
                    aus.add(f)
        native_roh = state.get("native")
        if not isinstance(native_roh, str) or not native_roh.strip():
            return _ent(
                ziel="ende", achse="keine", slot="pruefer",
                neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
                zaehler=zaehler, abbruch=True,
                grund=basis_grund + " Pruefer-Wahl abgebrochen: state['native'] fehlt oder ist kein nichtleerer Text (%r) — keine Pruef-Freigabe belegbar." % native_roh,
            )
        native_key = gegencheck._normalize_native(native_roh)
        if native_key is None:
            return _ent(
                ziel="ende", achse="keine", slot="pruefer",
                neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
                zaehler=zaehler, abbruch=True,
                grund=basis_grund + " Pruefer-Wahl abgebrochen: Native-Schluessel fuer Rohwert %r unbekannt — keine Pruef-Freigabe belegbar." % native_roh,
            )

        # SYS-FREMD-REPARATUR-01 W1 E5 (Plan D): der Pruefer-Wechsel kennt
        # jetzt den Bauer — sonst liefe ein Wechsel in die Paar-Sperre, weil
        # die Wahl das Bau-Modell wieder ins Paar ziehen koennte. Fuer den
        # Graphen: `bau_modell_override` gewinnt vor `build_model` (dieselbe
        # Verschmelzung wie pruefen_node, graph_prototype:1910).
        bau_roh = state.get("bau_modell_override") or state.get("build_model")
        bau_modell = (str(bau_roh).strip()
                      if isinstance(bau_roh, str) and str(bau_roh).strip()
                      else None)

        import kontingent_stand                           # noqa: PLC0415
        # E3: EIN Leser-Aufruf fuer BEIDE Stufen (Normal-Topf und Reserve),
        # Abbruch-Text nennt Grund und frueheste Rueckkehr.
        stand = kontingent_stand.lies()
        kontingent_gemeldet = set()

        def _melder(text):
            if text.startswith("[kontingent] HINWEIS:"):
                if text in kontingent_gemeldet:
                    return
                kontingent_gemeldet.add(text)
            sys.stderr.write(text + "\n")

        # Bekannte Art durchreichen; sonst Audit (Router-Entscheid #3299 R3).
        art = state.get("pruef_art") or "audit"
        # Altstaende ohne Pruef-Stufe belegen die Slotzahl nur im Vorlauf.
        # Eine ausdrueckliche Stufe gewinnt immer; smoke bleibt zweistellig.
        pruef_stufe = state.get("pruef_stufe") or (
            "leicht" if len(slots) == 1 and art in ("plan", "audit") else None)

        def _erlaubter_ersatz(k):
            if k.get("familie") in gegencheck._einzelpruefer_familiensperren(
                    native_key, art, pruef_stufe, bau_modell):
                return False
            if gegencheck.pruefer_zahl(art, pruef_stufe) == 1:
                # Die aktuelle Stufe zaehlt, nicht die Slotzahl des Vorlaufs.
                paar = [(k["cli"], k["model"])]
            elif len(slots) != 2:
                # Ohne vollstaendiges Vorpaar ist nur die bisherige
                # Gegenslot-Familie belegt; keinen Vorgaenger erfinden.
                return k.get("familie") not in aus
            else:
                paar = list(slots)
                paar[ziel_slot] = (k["cli"], k["model"])
            return gegencheck.assert_pairing_fremd(
                native_key, paar, bau_modell=bau_modell,
                pruef_art=art, pruef_stufe=pruef_stufe)[0]

        geholt = []  # #6085: Listen VOR dem Familien-Filter, fuer die Auffuellung
        reserve_pool = None  # nur dieser Wahlzug; kein erneuter Reserve-/Leser-Abruf

        def _pruef_kandidaten(zen_reserve=False, kontingent_wert=stand, stat=None,
                              melder_wert=None, gegenrechnung=False, frei=False):
            # `frei` (#6085): ohne Familien- und Bau-Filter, gleiche Reihenfolge.
            bau = None if frei else bau_modell
            melder_nutzen = melder_wert or _melder
            if zen_reserve:
                def _reserve_kandidaten():
                    nonlocal reserve_pool
                    if reserve_pool is None:
                        # Erst bei Bedarf holen; Normalwahl und Gegenrechnung
                        # verwenden denselben Topf vor dem Leer-Filter.
                        reserve_pool = kandidaten(
                            "pruefer", (), zen_reserve=True, pruef_art=art,
                            melder=melder_nutzen, kontingent=False)
                    return reserve_pool

                pool = gegencheck.kandidaten_pruefer(
                    native_key, kandidaten_fn=_reserve_kandidaten,
                    bau_modell=bau, pruef_art=art,
                    kontingent=kontingent_wert, statistik=stat,
                    kontingent_gegenrechnung=gegenrechnung,
                    melder=melder_nutzen)
            else:
                pool = gegencheck.kandidaten_pruefer(native_key,
                                                     bau_modell=bau,
                                                     pruef_art=art,
                                                     kontingent=kontingent_wert,
                                                     statistik=stat,
                                                     kontingent_gegenrechnung=gegenrechnung,
                                                     melder=melder_nutzen)
            if not gegenrechnung:  # die Gegenrechnung traegt leere Konten
                geholt.extend(k for k in pool if k not in geholt)
            if frei:
                return pool
            # Die normale Ein-Pruefer-Wahl braucht bei ausdruecklich leichter
            # Stufe dieselbe Plan-/Audit-Sperre wie die Paar-Wahl. Altstaende
            # ohne Stufe behalten ihren Wahlweg; bei zweien sperrt `aus`
            # die Gegenslot-Familie.
            return [k for k in pool if k["familie"] not in aus
                    and (gegenrechnung or not state.get("pruef_stufe")
                         or gegencheck.pruefer_zahl(art, pruef_stufe) != 1
                         or _erlaubter_ersatz(k))]

        try:
            stat_norm = {}
            kand = _pruef_kandidaten(stat=stat_norm)
        except ValueError as exc:
            return _ent(
                ziel="ende", achse="keine", slot="pruefer",
                neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
                zaehler=zaehler, abbruch=True,
                grund=basis_grund + " Pruefer-Wahl abgebrochen: %s" % exc,
            )

        def _brauchbar(kand_liste):
            """Kandidaten minus das gerade ausgefallene Modell am Ziel-Slot — die
            Teilmenge, die einen ECHTEN Wechsel tragen kann (kein Selbst-Wechsel)."""
            if ziel_slot < len(slots) and kand_liste:
                alt_c, alt_m = slots[ziel_slot]
                return [k for k in kand_liste if not _ist_ausgefallen(k, alt_c, alt_m)]
            return list(kand_liste)

        def _ist_ausgefallen(k, alt_c, alt_m):
            # #5420: verglichen wird der gestartete Name — ein alter Stand mit
            # anderem Platz-Namen desselben Modells ist kein Wechsel.
            import model_registry                             # noqa: PLC0415
            return (k["cli"] == alt_c and model_registry.startname(k["model"])
                    == model_registry.startname(alt_m))

        def _fruehste_kontingent_rueckkehr(stat, erlaubt):
            # Nur Kandidaten, die am Ziel-Platz wirklich laufen duerften.
            import model_registry                             # noqa: PLC0415
            paare = {(k["cli"], model_registry.startname(k["model"])) for k in erlaubt}
            eintraege = (list(stat.get("kontingent_leer") or [])
                         + list(stat.get("kontingent_ausgeschlossen") or []))
            bis = kontingent_stand.frueheste_rueckkehr(
                eintraege, lambda e: (e[0], model_registry.startname(e[1])) in paare)
            return kontingent_stand.bis_kurz(bis)

        def _kontingent_ende(bis, hinweis):
            return _ent(
                ziel="ende", achse="keine", slot="pruefer",
                neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
                zaehler=zaehler, abbruch=True,
                nicht_pruefbar="kontingent", kontingent_bis=bis,
                grund=(basis_grund + " Pruefer-Ersatz: alle passenden Konten "
                       "leer (Kontingent), frei ab %s; %s, Abbruch-Weg." % (bis, hinweis)),
            )

        familien_zusatz = ""

        def _familien_ersatz(mit_zen):
            """#6085: (abbruch, ersatz, hinweis). Mit Halte-Tafel `familien=aus`
            darf dieselbe Familie einspringen, sonst Hinweis. Ohne `mit_zen` wird
            die Reserve nicht geholt (leere Konten sind der Grund)."""
            nonlocal familien_zusatz
            if len(slots) not in (1, 2):
                return None, None, ""
            alt = slots[ziel_slot]
            report = (pruef_report if pruef_report is not None
                      else state.get("pruefen_report"))
            # Auch die im Lauf schon ersetzten Pruefer (`verworfene_befunde`).
            befunde_alle = [f for feld in ("findings", "verworfene_befunde")
                            for f in (report or {}).get(feld) or []
                            if isinstance(f, dict) and f.get("cli") and f.get("model")]

            def _auffuellen():
                leer = {gegencheck.konto(f["model"], cli=f["cli"]) for f in befunde_alle
                        if gegencheck._ist_ersetzbar(f)[:2] == (True, "konto")} - {""}
                pool = [k for k in geholt if not _ist_ausgefallen(k, *alt)
                        and gegencheck.konto(k["model"], cli=k["cli"]) not in leer]
                return pool, gegencheck.fuelle_familien(
                    native_key, {i: s for i, s in enumerate(slots) if i != ziel_slot},
                    len(slots), pool, karte, bau_modell=bau_modell,
                    pruef_art=art,
                    gesperrt={gegencheck._basis(karte, *alt)} | {
                        gegencheck._basis(karte, f["cli"], f["model"])
                        for f in befunde_alle if gegencheck._ausgefallen(f)})[ziel_slot]

            try:
                karte = gegencheck._pruefkarte()
                pool, neu = _auffuellen()
                if neu is None and bau_modell:
                    # Letzte Stufe: auch das Bau-Modell darf einspringen.
                    _pruef_kandidaten(frei=True)
                    if mit_zen:
                        _pruef_kandidaten(zen_reserve=True, frei=True)
                    pool, neu = _auffuellen()
            except ValueError as exc:
                return _ent(
                    ziel="ende", achse="keine", slot="pruefer",
                    neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
                    zaehler=zaehler, abbruch=True,
                    grund=basis_grund + " Pruefer-Wahl (Familien) abgebrochen: %s" % exc,
                ), None, ""
            if not neu:
                return None, None, ""
            lauf = argparse.Namespace(welle_id=state.get("welle_id"),
                                      set_id=state.get("set_id"))
            if not gegencheck.familien_frei(lauf):
                return None, None, " " + lauf._familien_hinweis
            familien_zusatz = " (familien=aus: Familien-Filter aufgehoben)"
            return None, next((k for k in pool if (k["cli"], k["model"]) == neu),
                              {"cli": neu[0], "model": neu[1],
                               "familie": gegencheck.familie(neu[1])}), ""

        if not _brauchbar(kand):
            # E3: Reicht die Wahl nicht, mit denselben Regeln ohne Leer-Filter
            # gegengerechnet (kein neuer Abruf, keine Reservierung). Ergaebe sie
            # dann einen brauchbaren Ersatz, ist Kontingent der Grund: kein Zen-Griff.
            gegen = []
            if ((stand["lesbar"] or stat_norm.get("kontingent_leer"))
                    and (stat_norm.get("kontingent_leer")
                         or stat_norm.get("kontingent_ausgeschlossen"))):
                stat_gegen = {}
                gegen = [k for k in _brauchbar(_pruef_kandidaten(
                    kontingent_wert=False, stat=stat_gegen,
                    melder_wert=lambda text: None, gegenrechnung=True))
                    if _erlaubter_ersatz(k)]
            if gegen:
                bis = _fruehste_kontingent_rueckkehr(stat_norm, gegen)
                # Ein Smoke-Merker allein darf die bisherige Reserve nicht
                # umgehen (auch nicht bei abgeschaltetem Stand-Leser).
                import model_registry                         # noqa: PLC0415
                erlaubte_paare = {
                    (k["cli"], model_registry.startname(k["model"])) for k in gegen}
                passend_leer = any(
                    (cli, model_registry.startname(model)) in erlaubte_paare
                    for cli, model, _fam, _bis in stat_norm.get("kontingent_leer") or []
                    if (cli, model, _fam, _bis) not in (stat_norm.get("guthaben_leer") or []))
                if passend_leer and bis is not None:
                    # #6085: erst auffuellen (ohne Zen), dann erst das Ende.
                    abbruch, ersatz, hinweis = _familien_ersatz(mit_zen=False)
                    if abbruch:
                        return abbruch
                    basis_grund += hinweis
                    if not ersatz:
                        return _kontingent_ende(bis, "kein Zen-Griff")
                    kand = [ersatz]
            if not _brauchbar(kand):
                # E3 (SYS-MODELLWAHL-01): der Normal-Topf lieferte nach Familien-
                # Ausschluss keinen brauchbaren Pruefer-Ersatz. Zen-Notfall-Reserve
                # zuziehen und erneut waehlen — nur bei antwortender Registry (bei totem
                # Read bleibt `kandidaten` auch mit Reserve leer -> fail-closed wie
                # bisher). Die Fremdheits-Sperre bleibt scharf (die Reserve steckt in
                # derselben Auswahl).
                try:
                    stat_reserve = {}
                    kand_r = _pruef_kandidaten(zen_reserve=True, stat=stat_reserve)
                except ValueError as exc:
                    return _ent(
                        ziel="ende", achse="keine", slot="pruefer",
                        neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
                        zaehler=zaehler, abbruch=True,
                        grund=basis_grund + " Pruefer-Reserve abgebrochen: %s" % exc,
                    )
                if _brauchbar(kand_r):
                    sys.stderr.write(
                        "[eskalation] HINWEIS: Auswahl NUR durch Zen-Notfall-Reserve "
                        "erreicht — der Normal-Topf lieferte nach Familien-Ausschluss "
                        "(%s) keinen brauchbaren Pruefer-Ersatz; die Reserve (opencode/ "
                        "Zen, live) wurde zugezogen. (SYS-MODELLWAHL-01 E3)\n"
                        % (", ".join(sorted(aus)) or "keine"))
                    kand = kand_r
                else:
                    abbruch, ersatz, hinweis = _familien_ersatz(mit_zen=True)
                    if abbruch:
                        return abbruch
                    basis_grund += hinweis
                    if ersatz:
                        kand = [ersatz]
                    elif stand["lesbar"] or stat_reserve.get("kontingent_leer"):
                        # #6084: belegtes Guthaben erklaert die Rueckkehr auch ohne
                        # lesbaren Stand. Andere Merker behalten den bisherigen Weg.
                        gegen_r = []
                        if (stat_reserve.get("kontingent_leer")
                                or stat_reserve.get("kontingent_ausgeschlossen")):
                            gegen_r = [k for k in _brauchbar(_pruef_kandidaten(
                                zen_reserve=True, kontingent_wert=False, stat={},
                                melder_wert=lambda text: None, gegenrechnung=True))
                                if _erlaubter_ersatz(k)]
                        # Erst nach erfolgloser Reserve zaehlen beide Toepfe fuer
                        # Grund und frueheste Rueckkehr, einschliesslich Smoke-Merker.
                        stat_gesamt = {
                            feld: list(stat_norm.get(feld) or [])
                            + list(stat_reserve.get(feld) or [])
                            for feld in ("kontingent_leer", "kontingent_ausgeschlossen")}
                        bis = _fruehste_kontingent_rueckkehr(stat_gesamt, gegen + gegen_r)
                        if bis is not None:
                            return _kontingent_ende(bis, "auch nach Zen-Reserve")
        # W5/S5.6b — AUDIT-BLOCKER 2 (gpt-5.6-terra, 2026-08-09, angenommen):
        # Ausgeschlossen werden nur FAMILIEN (Gegenslot), nicht
        # das konkrete Modell, das gerade ausgefallen ist. Steht es in seiner
        # Familie vorn, waehlte der "Modellwechsel" genau dieses Modell erneut —
        # ein Wiederholen im Gewand eines Wechsels. Solange `PRUEF_INFRA_LIMIT`
        # noch einen identischen Wiederholungs-Schritt davor hatte, fiel das
        # nicht auf; seit S5.6b tauscht die Lage SOFORT, und damit waere die
        # Zusage "das tote Modell wird nicht wiederholt" gebrochen.
        if ziel_slot < len(slots) and kand:
            alt_cli, alt_model = slots[ziel_slot]
            uebrig = [k for k in kand
                      if not _ist_ausgefallen(k, alt_cli, alt_model)]
            if not uebrig:
                # HONEST STATT SCHEIN-WECHSEL: hier wird NICHT in den
                # Leere-Liste-Zweig gefallen, weil dessen Begruendung
                # ("Datenlage traegt keine Modellwahl") die Ursache falsch
                # benennen wuerde. Die Datenlage ist in Ordnung — es gibt
                # schlicht kein ZWEITES Modell, das nach dem Familien-Ausschluss
                # uebrig bleibt. Ein Wechsel auf sich selbst waere die
                # Wiederholung, die S5.6b gerade abgeschafft hat.
                #
                # BIS W6 war das der Regelfall: die Adressen kamen aus einer
                # Handliste mit drei Eintraegen, also gab es je
                # Familie genau eines. Seit W6 kommen sie aus der Zugangsliste —
                # tritt dieser Zweig jetzt noch ein, ist die Menge wirklich
                # erschoepft und nicht bloss zu klein gepflegt.
                return _ent(
                    ziel="ende", achse="keine", slot="pruefer",
                    neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
                    zaehler=zaehler, abbruch=True,
                    grund=(basis_grund + " Der einzige verbliebene Kandidat WAR "
                           "das gerade ausgefallene Modell (%s/%s) — ein "
                           "'Wechsel' darauf waere eine Wiederholung. Kein "
                           "Ersatz vorhanden (%d Kandidat(en) nach dem "
                           "Familien-Ausschluss %s). Abbruch-Weg statt "
                           "Schein-Wechsel."
                           % (alt_cli, alt_model, len(kand),
                              ", ".join(sorted(aus)) or "keine")),
                )
            kand = uebrig
        if not kand:
            return _leere_kandidaten(
                sit, fp, neue_stufe, zaehler, aus, "pruefer",
                basis_grund=basis_grund,
            )
        wahl = kand[0]
        # W7/S7.1 — der Vermerk entsteht GENAU HIER, weil nur hier beides
        # zugleich bekannt ist: das ausgefallene Modell und der Ersatz. Weiter
        # unten im Graph waere das ersetzte Modell schon ueberschrieben.
        #
        # W7-R9 (Hans-Entscheid 2026-08-10): der Vermerk entsteht IMMER, wenn
        # ein Pruefer getauscht wird. Ist der Vorgaenger nicht belegbar, steht
        # dort `UNBEKANNT` — nie Schweigen (unsichtbarer Wechsel) und nie ein
        # geratener Name.
        v_cli, v_model = _wer_lief(pruef_report, ziel_slot)
        vermerk = {
            "slot": ziel_slot,
            "ersetzt": {"cli": v_cli, "model": v_model},
            "ersatz": {"cli": wahl["cli"], "model": wahl["model"]},
            # Kurzform in der Sprache der Spec ("GPT am Limit -> GLM
            # genutzt"): die SITUATION, nicht der volle Entscheid-Text. Der
            # lange `grund` steht unveraendert im Eskalations-Protokoll —
            # hier waere er im Befundpaket nur Rauschen.
            "grund": "%s (%s)" % (sit.value, zaehler or "ohne Zaehler"),
        }
        if v_cli == UNBEKANNT:
            # LAUT, nicht still: der Leser soll nicht raten muessen, ob hier
            # ein Modell "unbekannt" heisst oder die Angabe fehlt.
            vermerk["grund"] += " — Vorgaenger aus dem Befund nicht belegbar"
        return _ent(
            ziel=reaktion.ziel, achse="modell", slot="pruefer",
            neue_stufe=neue_stufe, fingerprint=fp, situation=sit,
            zaehler=zaehler,
            # #5420: der Pin traegt den Platz-Namen (nur bei umbenannten
            # Eintraegen vorhanden); gegencheck startet ihn unter dem
            # Startnamen und vermerkt am Laufende den gezogenen Platz.
            pruefer_override=[(ziel_slot, wahl["cli"],
                               wahl.get("platz", wahl["model"]))],
            wechsel_vermerk=vermerk,
            grund=(basis_grund + " Pruefer-Slot %d -> %s/%s (Familie %s, %s; "
                   "ausgeschlossene Familien: %s)%s."
                   % (ziel_slot, wahl["cli"], wahl["model"], wahl["familie"],
                      _kategorie_text(wahl["cli"], wahl["model"]),
                      ", ".join(sorted(aus)) or "keine", familien_zusatz)),
        )

    # slot == "bauer"
    # Die Wahl selbst liegt ausschliesslich im Normalbetrieb, ohne Bau-Reserve.
    if sit is Situation.BAU_KONTINGENT:
        ausschluss_art = BAU_AUSSCHLUSS_ART_KONTO
    else:
        ausschluss_art = BAU_AUSSCHLUSS_ART_MODELL
    return _ent(
        ziel=reaktion.ziel, achse="modell", slot="bauer",
        neue_stufe=neue_stufe, fingerprint=fp, situation=sit, zaehler=zaehler,
        bau_ausschluss_art=ausschluss_art,
        grund=(basis_grund + " build.py --modellwahl bauer zieht das Ersatz-Modell; "
               "Ausschluss-Art '%s' fuer das gerade Ausgefallene." % ausschluss_art),
    )


_TERMINAL_GRUND = {
    Situation.PRUEF_INFRA_ROT_TOR: (
        "Rot-Tor nicht pruefbar (Exit 3) — Infrastruktur-Ausfall, Verteiler-Stoerung oder übersprungene Tests "
        "(mögliche Ursache: Umgebungs-Variable fehlt); Verteiler-Grund im Log sowie Git/Node/Pruefer-Bericht pruefen "
        "oder Variablen setzen, graph_starter.py --von test neu oder ticket_sitzung.py landen; "
        "kein roter Test und kein Neubau; ein Mensch entscheidet"),
    Situation.BAU_KEIN_MODELL: (
        "der Normalbetrieb (build.py --modellwahl bauer) fand kein freies, fuer "
        "den Bau freigegebenes Modell und hat bewusst kein Modell gestartet — "
        "kein Kontingent, kein inhaltlicher Baufehler; ein Mensch entscheidet"),
    Situation.PRUEF_INFRA_LIMIT: (
        "das Pruef-Konto ist leer und das Pruef-Werkzeug des Normalbetriebs "
        "(gegencheck.py, innere Ersatz-Kette) hat keinen Ersatz mehr gestellt — "
        "kein NO-GO, kein Inhalts-Fehler; ein Mensch entscheidet"),
    Situation.PRUEF_INFRA_FEHLT: ("ein fehlendes Binary (adapter_exit 5) heilt "
                                  "nicht durch Wiederholen"),
    Situation.PRUEF_SECRET: ("der Geheimnis-Riegel (gegencheck.py:312) ist ein "
                             "P0-Ereignis; ein Wiederholen waere ein zweiter "
                             "Versuch, an Geheimnisse zu kommen"),
    Situation.BAU_SECRET: ("der Geheimnis-Riegel beim Bau (build.py Exit 4) ist "
                           "ein P0-Ereignis — kein weiterer Bau-Lauf; ein "
                           "Wiederholen waere ein zweiter Versuch, an Geheimnisse "
                           "zu kommen"),
    Situation.BAU_MELDUNG: ("der Bauer hat regelgerecht ohne Dateien gemeldet "
                            "(nichts zu ändern oder nicht erfüllbar) — kein "
                            "Werkzeug-Fehler, kein Modell-Wechsel; Router/Hans "
                            "entscheidet"),
    Situation.UNBEKANNT: ("fail-closed: was nicht klassifiziert ist, wird nicht "
                          "behandelt"),
}


def _leere_kandidaten(sit, fp, neue_stufe, zaehler, aus, rolle, *, basis_grund):
    """Leere Kandidatenliste -> Abbruch-Weg mit proposals-Eintrag.

    Leer wird die Liste nur, wenn nach dem FAMILIEN-Ausschluss nichts uebrig ist
    oder kein Modell einen belegten Hersteller hat. Es gibt keinen Ersatz-Griff
    ("Bewusst anders" #7) und keinen Rueckfall auf die Denkstufen-Achse: die
    Modellwahl liest keine Wertung mehr, also gibt es keine "vergiftete
    Datenlage", die die leere Liste zu einem "ich weiss es nicht" machte.

    Nur pruefer-seitig erreichbar: die Bau-Wahl liegt jetzt in build.py.
    """
    return _ent(
        ziel="ende", achse="keine", slot=rolle, neue_stufe=neue_stufe,
        fingerprint=fp, situation=sit, zaehler=zaehler, abbruch=True,
        grund=(basis_grund + " Keine Modellwahl moeglich (0 Kandidaten "
               "nach Filter, Rolle %s, ausgeschlossene Familien: %s). Es gibt "
               "KEINEN Ersatz-Griff ('Bewusst anders' #7), sondern den "
               "Abbruch-Weg mit proposals-Eintrag."
               % (rolle, ", ".join(sorted(aus)) or "keine")),
    )


def entscheide(state, pruef_report=None, quelle="pruefung", policy=None,
               *, jetzt=None):
    """Oeffentliche Fassung — Kern plus E3-Melde-Weg.

    SYS-GRAPH-STUFE2 E3: Warum ein duenner Mantel statt einer Aenderung an den
    neunzehn Rueckgabe-Stellen im Kern? Der gerissene Zeitwert soll an den Grund
    der TATSAECHLICHEN Entscheidung — und welche das ist, steht erst am Ende
    fest. Jede Rueckgabestelle einzeln anzufassen waere neunzehn Gelegenheiten,
    eine zu vergessen; hier ist es EINE Stelle.

    Der Kern bleibt unveraendert erreichbar (`_entscheide_kern`) und die
    Signatur dieser Funktion ist dieselbe wie vor E3 — Alt-Aufrufer merken
    nichts. `jetzt` wird EINMAL aufgeloest und in beide Richtungen gereicht,
    damit Kern und Hinweis nicht zwei verschiedene Uhren lesen.

    Schalter aus / Feld fehlt: `e3_laufzeit_hinweis` liefert "", die
    Entscheidung geht unveraendert durch — byte-gleich zum Stand vor E3.
    """
    policy = policy or DEFAULT_POLICY
    jetzt = time.time() if jetzt is None else float(jetzt)
    ent = _entscheide_kern(state, pruef_report, quelle, policy,
                           jetzt=jetzt)
    hinweis = e3_laufzeit_hinweis(state, policy, jetzt)
    if not hinweis:
        return ent
    return ent._replace(grund=ent.grund + hinweis)
