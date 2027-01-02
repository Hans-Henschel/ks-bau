"""Beispiel-Tests zu BW-5b (SYS-DOCWACHT-01, W-DOCWACHT-BW5B-BAU-1).

Quelle: <Vorhaben>/bau-system/498-sys-docwacht-01/BAUPLAN_SYS-DOCWACHT-01_BW5b.md §11
"Beispiele zur Abnahme" (Text von Hans abgenommen 2026-10-24 „A"). Die
Beispiel-Texte stehen in den Docstrings wortgleich; sie werden hier nur in
Tests uebersetzt (Regel regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md-:126 —
eigene Test-Datei je Welle, Test-Schreiber ist nicht der Bauer, nach der
Abnahme keine Aenderung ohne Hans).

Freigabe: Die Bau-Welle W-DOCWACHT-BW5B-BAU-1 schaltete nichts frei; seit
BW5b-10 (Hans-Freigabe 2026-10-24/26) und BW5b-12 (Hans 2026-10-26,
einheitliche Form: R5b, R5c, R6, R8 dazu) ist `HALT_FREIGABE` ("R2", "R3",
"R4", "R5a", "R5b", "R5c", "R6", "R7", "R8", "R9"). Die Teile „ohne
Freigabe" und „nach Deiner Freigabe" werden NUR im Test per `monkeypatch`
auf `docwacht_bauplan_waechter.HALT_FREIGABE` belegt — die „ohne"-Faelle von
R2/R3/R6/R5b/R8 nehmen die Regel dafuer gezielt aus der Menge (kein
Code-Eingriff).

Zuordnung Test -> Beispiel:
  Bsp. 1 (R6)  test_beispiel_1_r6_ohne_freigabe_kein_halt
               test_beispiel_1_r6_nach_freigabe_haelt
  Bsp. 2 (R1)  test_beispiel_2_r1_schritte_in_einer_zeile_kein_befund   [ROT bis Bau]
               test_beispiel_2_r1_verweis_auf_hauptplan_kein_befund     [ROT bis Bau]
               test_beispiel_2_r1_gegenprobe_echte_maengel_bleiben
  Bsp. 3-6     entfallen mit W-ABBAU-6 (R2, R5, R3, R8 fallen mit der alten Plan-Form)
  Bsp. 7       test_beispiel_7_hinweis_regeln_halten_nie
  Bsp. 8       test_beispiel_8_kern_fehler_nicht_geprueft_kein_halt
               test_beispiel_8_kern_nicht_ladbar_lauf_geht_weiter
  Vorbedingung test_fixture_sauberer_hauptplan_ohne_form_befund
               test_freigabe_menge_unveraendert

Bis zum Bau ROT sein muessen genau die zwei Bsp.-2-Tests
(`..._schritte_in_einer_zeile_...`, `..._verweis_auf_hauptplan_...`): sie
verlangen die R1-Verbesserung im Waechter-Kern (BW5b-4, F10/F13). Wird eine
der beiden Korrekturen nach der benannten Grenze in BW5b-4 nicht gebaut,
entfaellt das Beispiel 2 laut Plan mit diesem Grund — dann ist der zugehoerige
Test nicht still zu loeschen, sondern die Entscheidung bei Hans/Router.
Alle anderen Tests sind heute gruen und muessen gruen bleiben.

Hermetisch: alle Plaene unter pytest `tmp_path`, keine echten Plaene;
`monkeypatch` stellt jeden Eingriff (Freigabe-Menge, Kern-Lader,
`sys.modules`) nach dem Test wieder her.
"""

import importlib
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = str(_ROOT / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

w = importlib.import_module("docwacht_bauplan_waechter")

VORHABEN_ORDNER = _REL_VORHABEN + "/bauplaene"
BAU = "plan/bauplaene"
# Reha SYS-SCHLANK-01 E1/E2 (Hans 2026-11-07 „1 A“): R2, R3, R5b, R5c, R8,
# R9 kehren zurück; R5a entfällt (D3), R1n mit der Plan-Form-Weiche (D4).
# #6065 Hans 2027-01-01: nur R6/R7/R8 melden statt zu halten.
HEUTE_FREIGABE = ("R2", "R3", "R4", "R5b", "R5c", "R9")
# BW5b-10 (Hans 2026-10-24/26) + BW5b-12 (Hans 2026-10-26: R5b, R5c, R6, R8)

HAUPT = "BAUPLAN_Bw5bProbe.md"
WELLE = "BAUPLAN_Bw5bProbe_W1.md"


# --------------------------------------------------------------------------
# Fixtures — saubere Plaene nach aktueller Form (pure Funktionen)
# --------------------------------------------------------------------------

_LEGENDE = ("**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · "
            "🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht")


def _ziel_karte(kz="Z"):
    return (
        "## Ziel-Karte\n\n| Feld | Inhalt |\n|---|---|\n"
        "| **Wer tut danach was anders** | Hans liest eine Zahl ab |\n"
        "| **Woran gemessen (eine Messgröße)** | Probezahl |\n"
        "| **Ausgangswert** | 0 |\n| **Prüftermin** | 2026-12-15 |\n"
        "| **Versuchsobjekt** | keins |\n| **Kernziele** | %s1 unten |\n\n"
        "- **%s1 — Probe:** „Die Probe trägt.“\n\n" % (kz, kz)
    )


def _zuordnung(kz="Z"):
    return (
        "## Zuordnung Kernziel → Welle\n\n| Kernziel | Welle(n) | Wie |\n"
        "|---|---|---|\n| **%s1** Probe | W1 | trägt |\n\n**Lücken:** keine\n\n"
        % kz
    )


VISION_SAUBER = (
    "## Vision-Anker\n\nIn einem Satz: Die Probe trägt.\n\n"
    "1. Schritt eins\n2. Schritt zwei\n\n**Visuelle Karte:**\n"
    "```\nA → B\n```\n"
)
# Bsp. 2: Schritte nummeriert, aber in EINER Zeile (Beleg BW5b §2.4,
# `BAUPLAN_W-SKILLS-KERN-1.md:36`); die Karte ist vorhanden, damit nur der
# Inline-Fall geprueft wird.
VISION_INLINE = (
    "## Vision-Anker\n\nIn einem Satz: Die Probe trägt.\n\n"
    "**In Schritten:** 1. Die Probe wird aufgesetzt. 2. Die Zahl wird "
    "abgelesen. 3. Hans entscheidet.\n\n**Visuelle Karte:**\n"
    "```\nA → B\n```\n"
)
# Gegenprobe: gar keine Schritte (weder Zeilen-Anfang noch inline).
VISION_OHNE_SCHRITTE = (
    "## Vision-Anker\n\nIn einem Satz: Die Probe trägt.\n\n"
    "**Visuelle Karte:**\n```\nA → B\n```\n"
)


def _kurzfelder(bei_dir=True, als_naechstes="Sauber halten."):
    return (
        "**Als Nächstes:** %s\n\n" % als_naechstes
        + ("**Bei Dir:** nichts offen.\n\n" if bei_dir else "")
        + "**Zuletzt geändert:** 2026-10-24: Probe-Stand.\n\n"
        "**Ziel-Abnahme:** nicht erhoben · Grund: Probe-Papier\n\n"
    )


def _uebersicht(ordner):
    return ("> ⬆ **Übersicht:** [Fahrplan](../fahrplan/Probe_Fahrplan.md)\n\n"
            if ordner == BAU else
            "> ⬆ **Übersicht:** [RENOVATION_PLAN](../RENOVATION_PLAN.md)\n\n")


def hauptplan_text(ordner=VORHABEN_ORDNER, wellen_status="📋", kz="Z",
                   vision=VISION_SAUBER, kurzfelder=None, legende=_LEGENDE,
                   kopf=None, hans_extra=""):
    kopf = kopf or ("**Stand:** 2026-10-24 · **Bearbeiter:** ticket-9001 · "
                    "**Konzept:** [KONZEPT_Bw5bProbe](../konzepte/KONZEPT_Bw5bProbe.md)")
    return (
        _uebersicht(ordner)
        + "# BAUPLAN — SYS-BW5B-PROBE\n\n" + kopf + "\n\n"
        + "## Hans-Übersicht\n\n" + hans_extra
        + "**Was die Initiative tut:** Die Probe hält Plan-Dokumente in Form.\n\n"
        "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
        "|---|---|---|---|\n"
        "| Probe (W1, [Wellen-Bauplan](%s)) | tut etwas | muss | %s |\n\n"
        % (WELLE, wellen_status)
        + (legende + "\n\n" if legende else "")
        + (kurzfelder if kurzfelder is not None else _kurzfelder())
        + _ziel_karte(kz) + _zuordnung(kz) + vision
    )


def wellenplan_text(ordner=VORHABEN_ORDNER, status="✅"):
    """Wellen-Bauplan in Verweisform (Ziel-Karte und Vision nur als Verweis)."""
    return (
        _uebersicht(ordner).rstrip("\n") + "\n"
        + "> 🧭 **Hauptplan:** [Probe](%s)\n\n" % HAUPT
        + "# BAUPLAN — SYS-BW5B-PROBE · Welle W1\n\n"
        + "**Stand:** 2026-10-24 · **Bearbeiter:** ticket-9001 · "
          "**Hauptplan:** [Probe](%s)\n\n" % HAUPT
        + "## Hans-Übersicht\n\n"
        "**Was die Welle tut:** Die Probe-Welle setzt ein Probe-Papier in Form.\n\n"
        "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
        "|---|---|---|---|\n"
        "| Aufsetzen (W1-1) | Gerüst steht | muss | %s |\n"
        "| Nachweisen (W1-2) | Zahl wird abgelesen | muss | %s |\n\n"
        % (status, status)
        + _LEGENDE + "\n\n" + _kurzfelder()
        + "## Ziel-Karte\n\n"
        + "**Verweis:** [Ziel-Karte im Hauptplan](%s#ziel-karte) · "
          "**Kernziele:** Z1 — aus der Ziel-Karte des Hauptplans · "
          "**Versuchsobjekt:** keins\n\n" % HAUPT
        + "## Vision-Anker\n\n"
        + "**Verweis:** [Vision-Anker im Hauptplan](%s#vision-anker) · "
          "Die Probe-Welle trägt den Zahlableselauftrag.\n" % HAUPT
    )


def schreibe(tmp_path, ordner, name, text):
    pfad = tmp_path / ordner
    pfad.mkdir(parents=True, exist_ok=True)
    datei = pfad / name
    datei.write_text(text, encoding="utf-8")
    return datei


def _regeln(befunde, regel):
    return [b for b in befunde if b["regel"] == regel]


def _tor(tmp_path, pfade, moment):
    return w.docwacht_tor([str(p) for p in pfade], moment, root=str(tmp_path))


def _freigabe_plus(monkeypatch, *regeln):
    """Nur im Test: die Freigabe-Menge so, als haette Hans `regeln` frei-
    gegeben. `monkeypatch` stellt den Original-Wert nach dem Test her."""
    monkeypatch.setattr(w, "HALT_FREIGABE", HEUTE_FREIGABE + tuple(regeln))


def _freigabe_ohne(monkeypatch, *regeln):
    """Nur im Test: die Freigabe-Menge so, als waeren `regeln` (noch) nicht
    freigegeben — belegt den Stand „ohne Freigabe" unabhaengig vom Code-Stand."""
    monkeypatch.setattr(w, "HALT_FREIGABE",
                        tuple(r for r in HEUTE_FREIGABE if r not in regeln))


def _kein_halt(ergebnis, zeilen):
    assert ergebnis == "weiter", zeilen
    assert w.HALT_PRAEFIX not in zeilen[-1], zeilen[-1]
    if zeilen[-1].startswith(w.MELDE_PRAEFIX):
        # #6065: explizite Schlusszeile fuer Beispiel 1/6 statt generischem 'kein Halt'.
        assert "hält nicht an" in zeilen[-1]
        assert "R6" in zeilen[-1] or "R8" in zeilen[-1]
    else:
        assert "kein Halt" in zeilen[-1], zeilen[-1]


def _halt_mit(ergebnis, zeilen, regel):
    assert ergebnis == "halt", zeilen
    assert zeilen[-1].startswith(w.HALT_PRAEFIX), zeilen[-1]
    assert regel in zeilen[-1], zeilen[-1]


def _gemeldet(zeilen, regel):
    return any(" %s " % regel in z for z in zeilen[:-1])


# --------------------------------------------------------------------------
# Vorbedingungen (gruen)
# --------------------------------------------------------------------------

@pytest.mark.parametrize("ordner", [VORHABEN_ORDNER, BAU])
def test_fixture_sauberer_hauptplan_ohne_form_befund(tmp_path, ordner):
    """Der saubere Hauptplan traegt keinen form-/paar-Befund — jeder Befund
    der Beispiele unten kommt aus dem eingebauten Defekt."""
    datei = schreibe(tmp_path, ordner, HAUPT, hauptplan_text(ordner))
    befunde = w.pruefe_plan(datei.read_text(encoding="utf-8"), str(datei))
    assert [b for b in befunde if b["art"] != "hinweis"] == [], befunde


def test_freigabe_menge_unveraendert():
    """Genau die Freigabe der Reha E1/E2 (Hans 2026-11-07)."""
    assert w.HALT_FREIGABE == HEUTE_FREIGABE


# --------------------------------------------------------------------------
# Beispiel 1 — R6
# --------------------------------------------------------------------------

def _bsp1_paar(tmp_path):
    # Hauptplan OHNE volle Pflichtform (Vision-Anker fehlt; die Zuordnung ist seit
    # W-ABBAU-6 keine Pflicht mehr) -> Kopf-Link des Wellen-Bauplans fuehrt nicht
    # auf einen Hauptplan in voller Form.
    haupt = hauptplan_text(vision="")
    schreibe(tmp_path, VORHABEN_ORDNER, HAUPT, haupt)
    return schreibe(tmp_path, VORHABEN_ORDNER, WELLE, wellenplan_text())


def test_beispiel_1_r6_ohne_freigabe_kein_halt(tmp_path, monkeypatch):
    """Beispiel 1: „Gegeben ein angefasster Wellen-Bauplan, dessen Kopf-Link
    auf einen Hauptplan ohne volle Pflichtform zeigt (R6), wenn das Set ihn
    an die Prüfer schickt, dann hält der Wächter an — nur wenn Du R6
    freigegeben hast; ohne Freigabe steht der Befund in der Liste und der
    Lauf geht weiter.“ — Teil „ohne Freigabe“."""
    welle = _bsp1_paar(tmp_path)
    _freigabe_ohne(monkeypatch, "R6")
    ergebnis, zeilen = _tor(tmp_path, [welle], "plan_pruefung")
    _kein_halt(ergebnis, zeilen)
    assert _gemeldet(zeilen, "R6"), zeilen


def test_beispiel_1_r6_nach_freigabe_haelt(tmp_path, monkeypatch):
    """#6065 Hans 2027-01-01 ersetzt Beispiel 1: R6 meldet nur."""
    welle = _bsp1_paar(tmp_path)
    assert "R6" not in w.HALT_FREIGABE
    ergebnis, zeilen = _tor(tmp_path, [welle], "plan_pruefung")
    _kein_halt(ergebnis, zeilen)
    assert _gemeldet(zeilen, "R6") and zeilen[-1].startswith(w.MELDE_PRAEFIX)


# --------------------------------------------------------------------------
# Beispiel 2 — R1 (Verbesserung im Waechter-Kern, BW5b-4)
# --------------------------------------------------------------------------

def test_beispiel_2_r1_schritte_in_einer_zeile_kein_befund(tmp_path):
    """Beispiel 2: „Gegeben ein angefasster Plan, dessen Vision-Anker
    nummerierte Schritte nur in einer Zeile trägt (R1), wenn der Plan
    geprüft wird, dann meldet der Wächter nach der Verbesserung nichts mehr
    — und wenn doch, gilt R1 als nicht freigabereif. Wird die Verbesserung
    nach der benannten Grenze in BW5b-4 nicht gebaut (kein Eingriff in die
    gemeinsame Funktion `vision_anker_status` erlaubt, F10), entfällt dieses
    Beispiel mit diesem Grund, und R1 bleibt ohne Freigabe-Vorlage.“
    — Inline-Fall (BW5b-4 a). ROT bis zum Bau."""
    datei = schreibe(tmp_path, VORHABEN_ORDNER, HAUPT, hauptplan_text(vision=VISION_INLINE))
    befunde = w.pruefe_plan(datei.read_text(encoding="utf-8"), str(datei))
    assert _regeln(befunde, "R1") == [], _regeln(befunde, "R1")


def test_beispiel_2_r1_verweis_auf_hauptplan_kein_befund(tmp_path):
    """Beispiel 2 — Verweis-Fall (BW5b-4 b, F13): der Wellen-Bauplan
    verweist fuer den Vision-Anker auf einen Hauptplan mit Schritten und
    Karte, dessen Kernziele das K-Praefix tragen (Beleg §2.4,
    R1-H13/H18/H20). ROT bis zum Bau. Ueber R6 (K-Praefix-Frage, F5) sagt
    dieser Test nichts."""
    schreibe(tmp_path, VORHABEN_ORDNER, HAUPT, hauptplan_text(kz="K"))
    welle = schreibe(tmp_path, VORHABEN_ORDNER, WELLE, wellenplan_text())
    befunde = w.pruefe_plan(welle.read_text(encoding="utf-8"), str(welle))
    assert _regeln(befunde, "R1") == [], _regeln(befunde, "R1")


def test_beispiel_2_r1_gegenprobe_echte_maengel_bleiben(tmp_path):
    """Beispiel 2 — „und wenn doch, gilt R1 als nicht freigabereif“: die
    Verbesserung macht nur die belegten Fehlalarme gruen und keinen echten
    Mangel (BW5b-4 Abhaengigkeit: kein heute gruener Plan wird rot, kein
    heute roter echter Mangel wird gruen). Heute gruen, bleibt gruen."""
    ohne = schreibe(tmp_path, VORHABEN_ORDNER, "BAUPLAN_Bw5bProbe_ohne.md",
                    hauptplan_text(vision=VISION_OHNE_SCHRITTE))
    befunde = w.pruefe_plan(ohne.read_text(encoding="utf-8"), str(ohne))
    assert any("Schritte" in b["detail"] for b in _regeln(befunde, "R1")), befunde
    # Verweis auf einen Hauptplan, dessen Vision selbst KEINE Schritte hat:
    schreibe(tmp_path, VORHABEN_ORDNER, HAUPT,
             hauptplan_text(kz="K", vision=VISION_OHNE_SCHRITTE))
    welle = schreibe(tmp_path, VORHABEN_ORDNER, WELLE, wellenplan_text())
    befunde = w.pruefe_plan(welle.read_text(encoding="utf-8"), str(welle))
    assert _regeln(befunde, "R1"), befunde


# Beispiele 3 (R2), 4 (R5), 5 (R3) und 6 (R8) entfielen mit W-ABBAU-6: die Regeln fallen
# mit der alten Plan-Form (Schnitt-Liste, Hans 2026-11-04).


# --------------------------------------------------------------------------
# Beispiel 3 — R2
# --------------------------------------------------------------------------

_KOPF_ZWEIZEILIG = (
    "**Stand:** 2026-10-24 · **Bearbeiter:** ticket-9001\n"
    "**Konzept:** [KONZEPT_Bw5bProbe](../konzepte/KONZEPT_Bw5bProbe.md) · "
    "**Klasse:** 2")


def _bsp3_plan(tmp_path):
    return schreibe(tmp_path, VORHABEN_ORDNER, HAUPT, hauptplan_text(kopf=_KOPF_ZWEIZEILIG))


def test_beispiel_3_r2_ohne_freigabe_kein_halt(tmp_path, monkeypatch):
    """Beispiel 3: „Gegeben ein angefasster Plan mit zweizeiligem Kopf (R2),
    wenn er in den Bau-Auftrag geht, dann hält der Wächter an, sobald Du R2
    freigegeben hast.“ — ohne Freigabe von R2 nur gemeldet."""
    datei = _bsp3_plan(tmp_path)
    _freigabe_ohne(monkeypatch, "R2")
    ergebnis, zeilen = _tor(tmp_path, [datei], "bau_auftrag")
    _kein_halt(ergebnis, zeilen)
    assert _gemeldet(zeilen, "R2"), zeilen


def test_beispiel_3_r2_nach_freigabe_haelt(tmp_path, monkeypatch):
    """Beispiel 3 — Teil „hält an, sobald Du R2 freigegeben hast“."""
    datei = _bsp3_plan(tmp_path)
    _freigabe_plus(monkeypatch, "R2")
    ergebnis, zeilen = _tor(tmp_path, [datei], "bau_auftrag")
    _halt_mit(ergebnis, zeilen, "R2")


# --------------------------------------------------------------------------
# Beispiel 4 — R5 (Teil Kurzfelder)
# --------------------------------------------------------------------------

def _bsp4_plan(tmp_path):
    return schreibe(tmp_path, VORHABEN_ORDNER, HAUPT,
                    hauptplan_text(kurzfelder=_kurzfelder(bei_dir=False)))


def test_beispiel_4_r5_kurzfeld_ohne_freigabe_kein_halt(tmp_path, monkeypatch):
    """Beispiel 4: „Gegeben ein angefasster Plan ohne Kurzfeld „Bei Dir"
    (R5, Teil Kurzfelder), wenn er veröffentlicht werden soll, dann hält der
    Wächter an, wenn Du diesen Teil freigegeben hast — bei Freigabe nur des
    Teils „Ziel-Abnahme" hält er dafür nicht an.“ — ohne Freigabe von R5b
    (Teil Kurzfelder) nur gemeldet."""
    datei = _bsp4_plan(tmp_path)
    _freigabe_ohne(monkeypatch, "R5b")
    befunde = w.pruefe_plan(datei.read_text(encoding="utf-8"), str(datei))
    r5 = _regeln(befunde, "R5")
    assert r5 and all(b.get("teil") == "kurzfeld" for b in r5), r5
    assert any("Bei Dir" in b["detail"] for b in r5), r5
    ergebnis, zeilen = _tor(tmp_path, [datei], "abschluss")
    _kein_halt(ergebnis, zeilen)
    assert _gemeldet(zeilen, "R5"), zeilen


def test_beispiel_4_r5_kurzfeld_nach_freigabe_haelt(tmp_path, monkeypatch):
    """Beispiel 4 — Teil „hält an, wenn Du diesen Teil freigegeben hast“
    (seit BW5b-12 ist der Teil Kurzfelder als `R5b` freigegeben -> Halt bei
    der heutigen Menge; die Halt-Zeile nennt die Regel R5)."""
    datei = _bsp4_plan(tmp_path)
    assert "R5b" in w.HALT_FREIGABE
    ergebnis, zeilen = _tor(tmp_path, [datei], "abschluss")
    _halt_mit(ergebnis, zeilen, "R5")


def test_beispiel_4_r5_teilfreigabe_ziel_abnahme(tmp_path, monkeypatch):
    """Beispiel 4 — Teil „bei Freigabe nur des Teils „Ziel-Abnahme" hält er
    dafür nicht an“ — Reha E2b (Entscheid D3, Hans 2026-11-07): der Teil
    Ziel-Abnahme-ZUSTAND ist nicht mehr Wächter-Freigabe (`R5a` steht in
    neither Menge noch als Kennung); nur `R5b`/`R5c` sind freigegeben, das
    fehlende Kurzfeld haelt, und für den Ziel-Abnahme-Zustand meldet allein
    `hygiene_checks` Check 24 — die Docwacht haelt dafür nicht (Gegenprobe
    gegen Wiedereinführung von R5a). Original-Wortlaut des Beispiels bleibt
    im Docstring; die Betriebs-Annahme folgt D3."""
    _freigabe_ohne(monkeypatch, "R5b", "R5c")
    # D3: R5a ist in der Menge und als Kennung drauß (Check 24 trägt den Zustand).
    assert "R5a" not in w.HALT_FREIGABE and "R5" not in w.HALT_FREIGABE
    assert w.TEIL_KENNUNG.get(("R5", "ziel-abnahme-praesenz")) == "R5c"
    datei = _bsp4_plan(tmp_path)
    ergebnis, zeilen = _tor(tmp_path, [datei], "abschluss")
    _kein_halt(ergebnis, zeilen)
    assert _gemeldet(zeilen, "R5"), zeilen
    # Kern steht (alle Wellen ✅), Ziel-Abnahme trotzdem „offen": D3 — kein
    # Docwacht-Befund im Zustand (Check 24 trägt ihn), kein Halt.
    zustand = schreibe(tmp_path, VORHABEN_ORDNER, HAUPT, hauptplan_text(
        wellen_status="✅", kurzfelder=_kurzfelder().replace("nicht erhoben · Grund: Probe-Papier", "offen")))
    befunde = w.pruefe_plan(zustand.read_text(encoding="utf-8"), str(zustand))
    assert [b for b in befunde if b["regel"] == "R5"] == [], befunde
    ergebnis, zeilen = _tor(tmp_path, [zustand], "abschluss")
    _kein_halt(ergebnis, zeilen)


# --------------------------------------------------------------------------
# Beispiel 5 — R3
# --------------------------------------------------------------------------

def _bsp5_plan(tmp_path, legende=None):
    # Bau-Plan (plan/bauplaene) mit alter Tabellenform ohne Legende.
    return schreibe(tmp_path, BAU, HAUPT, hauptplan_text(BAU, legende=legende))


def test_beispiel_5_r3_ohne_freigabe_nur_meldung(tmp_path, monkeypatch):
    """Beispiel 5: „Gegeben ein Bau-Plan mit alter Tabellenform ohne
    Sechs-Zeichen-Legende (R3), wenn das Set ihn anfasst, dann wird er nach
    der Freigabe angehalten und die Tabelle repariert; bis zur Freigabe
    bleibt es bei der Meldung.“ — Teil „bis zur Freigabe“."""
    datei = _bsp5_plan(tmp_path)
    _freigabe_ohne(monkeypatch, "R3")
    for moment in w.HALT_MOMENTE:
        ergebnis, zeilen = _tor(tmp_path, [datei], moment)
        _kein_halt(ergebnis, zeilen)
        assert _gemeldet(zeilen, "R3"), zeilen


def test_beispiel_5_r3_nach_freigabe_haelt_bis_reparatur(tmp_path, monkeypatch):
    """Beispiel 5 — Teil „nach der Freigabe angehalten und die Tabelle
    repariert“: Halt am angefassten Plan; nach der Reparatur geht er weiter."""
    datei = _bsp5_plan(tmp_path)
    _freigabe_plus(monkeypatch, "R3")
    ergebnis, zeilen = _tor(tmp_path, [datei], "plan_pruefung")
    _halt_mit(ergebnis, zeilen, "R3")
    repariert = _bsp5_plan(tmp_path, legende=_LEGENDE)
    ergebnis, zeilen = _tor(tmp_path, [repariert], "plan_pruefung")
    assert ergebnis == "weiter", zeilen


# --------------------------------------------------------------------------
# Beispiel 6 — R8
# --------------------------------------------------------------------------

def _bsp6_paar(tmp_path):
    # Hauptplan-Zeile steht auf 📋, der Wellen-Bauplan zaehlt alle Etappen ✅.
    haupt = schreibe(tmp_path, VORHABEN_ORDNER, HAUPT, hauptplan_text(wellen_status="📋"))
    welle = schreibe(tmp_path, VORHABEN_ORDNER, WELLE, wellenplan_text(status="✅"))
    return haupt, welle


def test_beispiel_6_r8_ohne_freigabe_kein_halt(tmp_path, monkeypatch):
    """Beispiel 6: „Gegeben die DOCWACHT-Zeile im Hauptplan (📋) und die
    fertige BW-4 (R8), wenn der Wächter beide liest, dann meldet er keinen
    Widerspruch mehr, sobald das Kriterium Unterwellen deckt; R8 hält nicht,
    solange Kriterium und Freigabe nicht entschieden sind — nach Deiner
    Freigabe hält es an derselben Stelle wie jede andere freigegebene
    Paar-Regel.“ — Teil „R8 hält nicht“."""
    haupt, welle = _bsp6_paar(tmp_path)
    _freigabe_ohne(monkeypatch, "R8")
    for moment in w.HALT_MOMENTE:
        ergebnis, zeilen = _tor(tmp_path, [haupt, welle], moment)
        _kein_halt(ergebnis, zeilen)
        assert _gemeldet(zeilen, "R8"), zeilen


def test_beispiel_6_r8_nach_freigabe_meldet_ohne_halt(tmp_path, monkeypatch):
    """W3: R8 meldet, hält auch mit der bisherigen Freigabe nie."""
    haupt, welle = _bsp6_paar(tmp_path)
    # #6065: Beispiel 6 folgt der getrennten Melde-Freigabe.
    assert "R8" not in w.HALT_FREIGABE
    ergebnis, zeilen = _tor(tmp_path, [haupt, welle], "plan_pruefung")
    _kein_halt(ergebnis, zeilen)
    assert _gemeldet(zeilen, "R8"), zeilen


@pytest.mark.skip(reason="bewusst: Kriterium bei Hans, BW5b-9 (Alt-Test aus 8e484c424 zurueckgeholt, dort ebenso uebersprungen)")
def test_beispiel_6_r8_kriterium_unterwellen():
    """Beispiel 6 — Teil „meldet keinen Widerspruch mehr, sobald das
    Kriterium Unterwellen deckt“."""



# --------------------------------------------------------------------------
# Beispiel 7 — Hinweis-Regeln R10–R13
# --------------------------------------------------------------------------

def _bsp7_plan(tmp_path):
    text = hauptplan_text(
        hans_extra="Der Lauf steht in scripts/probe.py.\n\n",          # R12
    ) + "\n## Frühere Fassungen\n\nFassung 1 vom 2026-10-01, überholt.\n"  # R11
    return schreibe(tmp_path, VORHABEN_ORDNER, HAUPT, text)


@pytest.mark.parametrize("freigabe_extra", [(), ("R10", "R11", "R12", "R13")])
def test_beispiel_7_hinweis_regeln_halten_nie(tmp_path, monkeypatch, freigabe_extra):
    """Beispiel 7: „Gegeben eine Hinweis-Regel (R10–R13) mit Befund an einem
    angefassten Plan, wenn er geprüft wird, dann steht der Befund in der
    Liste und hält an keiner Stelle an.“ — an allen Halt-Stellen, auch wenn
    eine Hinweis-Regel in der Freigabe-Menge stuende."""
    datei = _bsp7_plan(tmp_path)
    befunde = w.pruefe_plan(datei.read_text(encoding="utf-8"), str(datei))
    # W-ABBAU-6: R13 entfiel; R10–R12 bleiben Hinweise.
    for regel in ("R10", "R11", "R12"):
        treffer = _regeln(befunde, regel)
        assert treffer and all(b["art"] == "hinweis" for b in treffer), (regel, befunde)
    _freigabe_plus(monkeypatch, *freigabe_extra)
    for moment in w.MOMENTE:
        ergebnis, zeilen = _tor(tmp_path, [datei], moment)
        assert ergebnis == "weiter", (moment, zeilen)
        for regel in ("R10", "R11", "R12"):
            assert _gemeldet(zeilen, regel), (moment, regel, zeilen)


# --------------------------------------------------------------------------
# Beispiel 8 — Waechter kann selbst nicht laden
# --------------------------------------------------------------------------

def test_beispiel_8_kern_fehler_nicht_geprueft_kein_halt(tmp_path, monkeypatch):
    """Beispiel 8: „Gegeben ein Wächter, der selbst nicht laden kann, wenn
    ein Plan geprüft wird, dann steht eine laute Zeile „nicht geprüft — kein
    Halt" und der Lauf geht weiter wie heute.“ — Fehler im Kern (auch mit
    einer Freigabe, die sonst halten wuerde)."""
    datei = schreibe(tmp_path, VORHABEN_ORDNER, HAUPT, hauptplan_text())

    def kaputt(*_a, **_k):
        raise w.KernFehler("Probe: Kern kann nicht lesen")

    monkeypatch.setattr(w, "pruefe_plan", kaputt)
    _freigabe_plus(monkeypatch, "R1", "R2", "R3", "R5", "R6", "R8")
    ergebnis, zeilen = _tor(tmp_path, [datei], "plan_pruefung")
    assert ergebnis == "nicht_geprueft", zeilen
    assert len(zeilen) == 1 and zeilen[0].startswith("[DOCWACHT]")
    assert "nicht geprüft" in zeilen[0] and "kein Halt" in zeilen[0], zeilen
    assert w.HALT_PRAEFIX not in zeilen[0]


def test_beispiel_8_kern_nicht_ladbar_lauf_geht_weiter(tmp_path, monkeypatch):
    """Beispiel 8 — an einer Halt-Stelle (Bau-Auftrag, brief_preflight
    Punkt 20): der Kern ist nicht ladbar -> laute Zeile, kein Block, der
    Preflight laeuft weiter."""
    bp = importlib.import_module("brief_preflight")
    monkeypatch.setattr(bp, "_DOCWACHT_KERN_LOKAL", None)
    monkeypatch.setattr(bp, "_DOCWACHT_KERN_DATEI",
                        str(tmp_path / "fehlt" / "docwacht_bauplan_waechter.py"))
    monkeypatch.setattr(sys, "path", list(sys.path))
    datei = schreibe(tmp_path, VORHABEN_ORDNER, HAUPT, hauptplan_text())
    ergebnis, zeilen = bp._docwacht_tor_sicher([str(datei)], "bau_auftrag",
                                               root=str(tmp_path))
    assert ergebnis == "nicht_geprueft", zeilen
    assert "nicht geprüft" in zeilen[0] and "kein Halt" in zeilen[0], zeilen
    entry = {"claimed_files": [str(datei)], "claimed_plan_docs": []}
    marker, text = bp._p20_docwacht(entry, str(tmp_path), str(tmp_path),
                                    "W-PROBE", "ticket-9001", None)
    assert marker == bp._SC_BEDINGT, (marker, text)
    assert marker != bp._SC_BLOCK
    assert "nicht geprüft" in text and "kein Halt" in text, text
