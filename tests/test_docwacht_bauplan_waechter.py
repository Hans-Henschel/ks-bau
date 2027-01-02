"""Tests des Pruef-Kerns scripts/docwacht_bauplan_waechter.py (SYS-DOCWACHT-01, BW-2 + BW-3).

Eigene, kleine Fixtures unter tmp_path (keine Original-Datei wird angefasst). Die abgenommenen
Beispiel-Texte stehen in tests/test_docwacht_bauplan_waechter_beispiele.py und werden hier nicht
kopiert; dieser Test deckt Kern-Verhalten, die Regeln R1-R13 (R14 verworfen) und den Messlauf.
"""

# Ticket #3187: Test-entfernt-Trailer im selben Commit melden die W5-R7-Umstellung ab.
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "scripts"))
sys.path.insert(0, str(_ROOT))

import docwacht_bauplan_waechter as w  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Messlauf ruft den Waechter als echten Kindprozess auf, weil der Exit-Code der Kommandozeile der Vertrag ist; ein In-Prozess-Aufruf prueft ihn nicht",
    zustaendig="SYS-DOCWACHT-01",
)

VORHABEN = _REL_VORHABEN + "/bau-system/1500-t"
BAU = _REL_VORHABEN  # flach (Namensform BAUPLAN_*): zweiter Ort neben dem Ticket-Ordner; Ordner-Marke "bau"
ORDNER = (VORHABEN, BAU)
HAUPT = "BAUPLAN_Probe.md"
WELLE = "BAUPLAN_Probe_W1.md"

LEGENDE = ("**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · "
           "🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht")
KOPF_HAUPT = "**Stand:** 2026-10-13 · **Bearbeiter:** ticket-9001 · **Konzept:** [K](../konzepte/KONZEPT_Probe.md)"
KOPF_WELLE = "**Stand:** 2026-10-13 · **Bearbeiter:** ticket-9001 · **Hauptplan:** [P](%s)" % HAUPT
KURZ = ("**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
        "**Zuletzt geändert:** 2026-10-13: Probe.\n\n"
        "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n")
TABELLE_KOPF = "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n|---|---|---|---|\n"
ZIEL_KARTE = (
    "## Ziel-Karte\n\n| Feld | Inhalt |\n|---|---|\n"
    "| **Wer tut danach was anders** | Hans liest eine Zahl ab |\n"
    "| **Woran gemessen (eine Messgröße)** | Probezahl |\n"
    "| **Ausgangswert** | 0 |\n| **Prüftermin** | 2026-12-15 |\n"
    "| **Versuchsobjekt** | keins |\n| **Kernziele** | Z1 unten |\n\n"
    "- **Z1 — Probe:** „Die Probe trägt.“\n\n")
ZUORDNUNG = ("## Zuordnung Kernziel → Welle\n\n| Kernziel | Welle(n) | Wie |\n|---|---|---|\n"
             "| **Z1** Probe | W1 | trägt |\n\n**Lücken:** keine\n\n")
VISION = ("## Vision-Anker\n\nIn einem Satz: Die Probe trägt.\n\n1. Schritt eins\n2. Schritt zwei\n\n"
          "**Visuelle Karte:**\n```\nA → B\n```\n")


def haupt_text(status="📋"):
    return ("# BAUPLAN — Probe\n\n" + KOPF_HAUPT + "\n\n## Hans-Übersicht\n\n"
            "**Was die Initiative tut:** Probe.\n\n" + TABELLE_KOPF
            + "| Probe (W1, [Wellen-Bauplan](%s)) | tut etwas | muss | %s |\n\n" % (WELLE, status)
            + LEGENDE + "\n\n" + KURZ + ZIEL_KARTE + ZUORDNUNG + VISION)


def welle_text(status="✅"):
    return ("# BAUPLAN — Probe · Welle\n\n" + KOPF_WELLE + "\n\n## Hans-Übersicht\n\n"
            "**Was die Welle tut:** Probe.\n\n" + TABELLE_KOPF
            + "| Aufsetzen (W1-1) | Gerüst steht | muss | %s |\n" % status
            + "| Nachweisen (W1-2) | Zahl wird abgelesen | muss | %s |\n\n" % status
            + LEGENDE + "\n\n" + KURZ
            + "## Ziel-Karte\n\n**Verweis:** [Ziel-Karte im Hauptplan](%s#ziel-karte) · "
              "**Kernziele:** Z1 · **Versuchsobjekt:** keins\n\n" % HAUPT
            + "## Vision-Anker\n\n**Verweis:** [Vision-Anker im Hauptplan](%s#vision-anker) · "
              "Die Welle trägt den Zahlableselauftrag.\n" % HAUPT)


def schreibe(tmp_path, ordner, name, text):
    ziel = tmp_path / ordner
    ziel.mkdir(parents=True, exist_ok=True)
    datei = ziel / name
    datei.write_text(text, encoding="utf-8")
    return datei


def paar(tmp_path, ordner, haupt_status="📋", welle_status="✅"):
    h = schreibe(tmp_path, ordner, HAUPT, haupt_text(haupt_status))
    wl = schreibe(tmp_path, ordner, WELLE, welle_text(welle_status))
    return h, wl


def befunde(datei):
    return w.pruefe_plan(datei.read_text(encoding="utf-8"), str(datei))


def regeln(liste):
    return {b["regel"] for b in liste}


def formbefunde(liste):
    return [b for b in liste if b["art"] == "form"]


@pytest.mark.parametrize("ordner", ORDNER)
def test_saubere_plaene_haben_keinen_formbefund_und_gueltigen_shape(tmp_path, ordner):
    h, wl = paar(tmp_path, ordner, haupt_status="✅")
    for datei in (h, wl):
        liste = befunde(datei)
        assert formbefunde(liste) == [], liste
        for b in liste:
            assert set(("regel", "datei", "zeile", "detail", "art")) <= set(b)
            assert isinstance(b["zeile"], int) and b["zeile"] >= 1
            assert b["art"] in w.ARTEN and b["regel"] != "R15"
    assert w.pruefe_paar(h.read_text(encoding="utf-8"), str(h),
                         wl.read_text(encoding="utf-8"), str(wl)) == []


def test_bw2a_gleicher_mangel_gleicher_befund_in_beiden_ordnern(tmp_path):
    ergebnisse = []
    for ordner in ORDNER:
        paar(tmp_path, ordner)
        datei = schreibe(tmp_path, ordner, "BAUPLAN_Probe_X.md",
                         welle_text().replace(LEGENDE, "**Legende:** ✅ 📋"))
        liste = befunde(datei)
        ergebnisse.append([(b["regel"], b["art"], b["zeile"], b["detail"]) for b in liste
                           if b["regel"] == "R3"])
    assert ergebnisse[0] and ergebnisse[0] == ergebnisse[1]


def test_r2_kopf_zweizeilig(tmp_path):
    paar(tmp_path, VORHABEN)
    text = welle_text().replace(" · **Hauptplan:**", "\n**Hauptplan:**", 1)
    text = text.replace("**Hauptplan:** [P](%s)" % HAUPT, "**Hauptplan:** [P](%s) · **Konzept:** x" % HAUPT)
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_R2.md", text)
    assert any(b["regel"] == "R2" and b["art"] == "form" for b in befunde(datei))


def _r1(liste):
    return [b for b in liste if b["regel"] == "R1"]


def test_r1_schritte_inline_in_einer_zeile_kein_befund(tmp_path):
    inline = VISION.replace("1. Schritt eins\n2. Schritt zwei\n",
                            "**In Schritten:** 1. Schritt eins. 2. Schritt zwei.\n")
    datei = schreibe(tmp_path, VORHABEN, HAUPT, haupt_text().replace(VISION, inline))
    assert _r1(befunde(datei)) == []


def test_r1_verweis_auf_hauptplan_ohne_z_praefix_kein_befund(tmp_path):
    k = haupt_text().replace("**Z1", "**K1").replace("Z1 unten", "K1 unten").replace("**Z1**", "**K1**")
    schreibe(tmp_path, VORHABEN, HAUPT, k)
    welle = schreibe(tmp_path, VORHABEN, WELLE, welle_text())
    assert _r1(befunde(welle)) == []


def test_r1_html_kommentar_blockiert_verweisform_nicht(tmp_path):
    """A1 (BW5b-12): ein `Visuelle Karte`-Hinweis nur im HTML-Kommentar darf die
    Verweisform nicht blockieren (Belege: ZIELFADEN W3-H-FEST/LEBENSZEICHEN)."""
    schreibe(tmp_path, VORHABEN, HAUPT, haupt_text())
    text = welle_text().replace("## Vision-Anker",
                                "## Vision-Anker\n\n<!-- Visuelle Karte: SVG folgt -->")
    datei = schreibe(tmp_path, VORHABEN, WELLE, text)
    assert _r1(befunde(datei)) == []


def test_r1_nur_kartenmangel_heilt_kommentar_nicht(tmp_path):
    """A1: wo nur der Karten-Grund fehlt, ändert der Kommentar nichts (S41)."""
    text = haupt_text().replace("**Visuelle Karte:**\n```\nA → B\n```\n",
                                "<!-- Visuelle Karte: SVG fehlt -->\n")
    datei = schreibe(tmp_path, VORHABEN, HAUPT, text)
    gruende = {b["detail"] for b in _r1(befunde(datei))}
    assert gruende == {"Vision-Anker ohne visuelle Karte"}, gruende


@pytest.mark.parametrize("karte", [
    "```\n+---+\n| A |\n+---+\n```\n",
    "```\nA --> B\n```\n",
    "```\nA | B\n  |\n  v\n```\n",
])
def test_r1_gezeichnete_karte_gilt_als_karte(tmp_path, karte):
    """A2 (Hans 2026-10-26): eine gezeichnete Karte im Code-Zaun ist eine Karte."""
    text = haupt_text().replace("**Visuelle Karte:**\n```\nA → B\n```\n", karte)
    datei = schreibe(tmp_path, VORHABEN, HAUPT, text)
    assert _r1(befunde(datei)) == []


def test_r1_zeichnung_nur_im_html_kommentar_ist_keine_karte(tmp_path):
    """Audit-Einwand A: eine Zeichnung nur im HTML-Kommentar ist unsichtbar und
    heilt den Karten-Mangel nicht; dieselbe Zeichnung sichtbar heilt ihn."""
    zeichnung = "```\n+---+\n| A |\n+---+\n```\n"
    alt = "**Visuelle Karte:**\n```\nA → B\n```\n"
    versteckt = haupt_text().replace(alt, "<!--\n" + zeichnung + "-->\n")
    datei = schreibe(tmp_path, VORHABEN, HAUPT, versteckt)
    assert {b["detail"] for b in _r1(befunde(datei))} == {
        "Vision-Anker ohne visuelle Karte"}
    sichtbar = haupt_text().replace(alt, zeichnung)
    datei = schreibe(tmp_path, VORHABEN, HAUPT, sichtbar)
    assert _r1(befunde(datei)) == []


def test_r1_ohne_karte_bleibt_mangel(tmp_path):
    """A2: ein Plan ohne jede Karte bleibt ein R1-Mangel."""
    text = haupt_text().replace("**Visuelle Karte:**\n```\nA → B\n```\n", "")
    datei = schreibe(tmp_path, VORHABEN, HAUPT, text)
    assert {b["detail"] for b in _r1(befunde(datei))} == {
        "Vision-Anker ohne visuelle Karte"}


def test_r1_zaun_ohne_zeichnung_ist_keine_karte(tmp_path):
    """A2: ein Code-Zaun ohne Zeichnung (`print`) zählt nicht als Karte."""
    text = haupt_text().replace("```\nA → B\n```", "```\nprint(\"x\")\n```")
    datei = schreibe(tmp_path, VORHABEN, HAUPT, text)
    assert {b["detail"] for b in _r1(befunde(datei))} == {
        "Vision-Anker ohne visuelle Karte"}


def test_r1_verweis_ziel_ohne_hauptplan_form_erleichtert_nichts(tmp_path):
    """Gegenprobe des Pruefers (Audit R1, GPT-6.1-sol): Ziel besitzt nur
    Vision-Anker mit Schritten und Karte, aber keine Hans-Übersicht —
    `doc_form_pflicht_defekte` nennt den Mangel, das Ziel ist nach der
    bestehenden Hauptplan-Pruefung kein Hauptplan. Die Verweis-Erleichterung
    tritt dann nicht; die zwei Vision-Maengel des Wellen-Bauplans bleiben."""
    ohne = haupt_text().replace(
        "## Hans-Übersicht\n\n**Was die Initiative tut:** Probe.\n\n", "")
    schreibe(tmp_path, VORHABEN, HAUPT, ohne)
    welle = schreibe(tmp_path, VORHABEN, WELLE, welle_text())
    gruende = {b["detail"] for b in _r1(befunde(welle))}
    assert {"Vision-Anker ohne nummerierte Schritte",
            "Vision-Anker ohne visuelle Karte"} <= gruende, gruende


def _wegweiser_welle():
    return ("> 🧭 **Hauptplan:** [P](%s) · **Konzept:** [K](anders.md)\n\n" % HAUPT
            + welle_text().replace(KOPF_WELLE, "**Stand:** 2026-10-13"))


def test_r1_wegweiser_verweis_gruen(tmp_path):
    schreibe(tmp_path, VORHABEN, HAUPT, haupt_text())
    datei = schreibe(tmp_path, VORHABEN, WELLE, _wegweiser_welle())
    assert _r1(befunde(datei)) == []


def test_r1_wegweiser_ziel_ohne_hauptplan_form_rot(tmp_path):
    schreibe(tmp_path, VORHABEN, HAUPT, VISION)
    datei = schreibe(tmp_path, VORHABEN, WELLE, _wegweiser_welle())
    assert _r1(befunde(datei))


def test_r1_anderer_link_im_wegweiser_zaehlt_nicht(tmp_path):
    schreibe(tmp_path, VORHABEN, HAUPT, haupt_text())
    text = _wegweiser_welle().replace("**Hauptplan:** [P]", "**Hauptplan:** siehe **Konzept:** [P]")
    datei = schreibe(tmp_path, VORHABEN, WELLE, text)
    assert _r1(befunde(datei))


def test_r1_widerspruch_stand_wegweiser_laut_rot(tmp_path):
    schreibe(tmp_path, VORHABEN, HAUPT, haupt_text())
    schreibe(tmp_path, VORHABEN, "BAUPLAN_Anders.md", haupt_text())
    text = _wegweiser_welle().replace("**Stand:** 2026-10-13", KOPF_WELLE)
    text = text.replace("> 🧭 **Hauptplan:** [P](%s)" % HAUPT,
                        "> 🧭 **Hauptplan:** [P](BAUPLAN_Anders.md)")
    datei = schreibe(tmp_path, VORHABEN, WELLE, text)
    assert any("widerspruechlich" in b["detail"] for b in _r1(befunde(datei)))


@pytest.mark.parametrize("fall", ["nach_ueberschrift", "doppelt"])
def test_r1_wegweiser_nur_einmal_vor_erster_ueberschrift(tmp_path, fall):
    schreibe(tmp_path, VORHABEN, HAUPT, haupt_text())
    text = _wegweiser_welle()
    if fall == "nach_ueberschrift":
        nav, rest = text.split("\n\n", 1)
        text = rest + "\n" + nav
    else:
        text = text.split("\n", 1)[0] + "\n" + text
    datei = schreibe(tmp_path, VORHABEN, WELLE, text)
    assert _r1(befunde(datei))


def test_r1_stand_und_wegweiser_gleiches_ziel_gruen(tmp_path):
    schreibe(tmp_path, VORHABEN, HAUPT, haupt_text())
    text = _wegweiser_welle().replace("**Stand:** 2026-10-13", KOPF_WELLE)
    datei = schreibe(tmp_path, VORHABEN, WELLE, text)
    assert _r1(befunde(datei)) == []


def test_r1_wegweiser_kette_bleibt_rot(tmp_path):
    ziel = "> 🧭 **Hauptplan:** [P](BAUPLAN_Anders.md)\n\n" + haupt_text()
    schreibe(tmp_path, VORHABEN, HAUPT, ziel)
    schreibe(tmp_path, VORHABEN, "BAUPLAN_Anders.md", haupt_text())
    datei = schreibe(tmp_path, VORHABEN, WELLE, _wegweiser_welle())
    assert _r1(befunde(datei))


def test_r1_gegenprobe_echte_maengel_bleiben(tmp_path):
    ohne = VISION.replace("1. Schritt eins\n2. Schritt zwei\n", "")
    datei = schreibe(tmp_path, VORHABEN, HAUPT, haupt_text().replace(VISION, ohne))
    assert any("Schritte" in b["detail"] for b in _r1(befunde(datei)))
    # Inline-Schritte, aber ohne Karte: nur der Karten-Mangel bleibt
    nur_inline = ohne.replace("In einem Satz: Die Probe trägt.\n", "1. a. 2. b.\n")
    nur_inline = nur_inline.split("**Visuelle Karte:**")[0]
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_I.md", haupt_text().replace(VISION, nur_inline))
    assert [b["detail"] for b in _r1(befunde(datei))] == ["Vision-Anker ohne visuelle Karte"]
    # Verweis auf Hauptplan, dessen Vision selbst keine Schritte hat
    schreibe(tmp_path, VORHABEN, HAUPT, haupt_text().replace(VISION, ohne))
    welle = schreibe(tmp_path, VORHABEN, WELLE, welle_text())
    assert _r1(befunde(welle))


def test_handprobe_liste_enthaelt_r1_r2_r3_r6():
    assert {"R1", "R2", "R3", "R6"} <= set(w.HANDPROBE_REGELN)
    assert w._r3_kriterium("keine 6-Marker-Legende") == "legende"
    with pytest.raises(w.KernFehler):
        w._r3_kriterium("anderes")


@pytest.mark.parametrize("station", ["normal", "ausgabe", "sortierung"])
def test_tor_fundzeilen_sortiert_auch_nach_ausfall(tmp_path, monkeypatch, station):
    """#6065 Runde 12 Punkt 3: Anzeige sortiert; bei Sortierausfall kein Verlust.

    Naechster Test: test_bewiesener_fund_gewinnt_immer[docwacht-sortierung];
    dieser prueft Halt/Fund-Erhalt, nicht die Reihenfolge aller Fund-Zeilen.
    Rueckverfolgung: Auftrag Runde 12 Punkt 3 (Sortierung mit Notausgabe).
    V4: Die Ausgabe-/Sortierstation selbst ist Gegenstand der Fehlerinjektion.
    """
    plan = schreibe(tmp_path, VORHABEN, HAUPT, "# BAUPLAN — Probe\n\n## Vision-Anker\n\nText\n\n## Hans-Übersicht\n\nText\n")
    zweiter = schreibe(tmp_path, VORHABEN, "BAUPLAN_Zweite.md", plan.read_text(encoding="utf-8"))
    befunde = [b for p in (plan, zweiter)
               for b in w.pruefe_plan(p.read_text(encoding="utf-8"), p.as_posix())]
    erwartet = w.formatiere_befunde(w._sortiert(befunde))[:-1]
    assert len(erwartet) > 1
    def kaputt(*a, **k):
        raise LookupError("Probe " + station)
    if station != "normal":
        monkeypatch.setattr(w, "formatiere_befunde" if station == "ausgabe" else "_sortiert", kaputt)
    ergebnis, zeilen = w.docwacht_tor([str(plan), str(zweiter)], "bau_auftrag", root=str(tmp_path))
    assert ergebnis == "halt"
    sichtbar = [z for z in zeilen if z in erwartet]
    if station == "sortierung":
        assert sorted(sichtbar) == sorted(erwartet)
    else:
        assert sichtbar == erwartet


def test_r4_reihenfolge_vision_vor_hans_uebersicht(tmp_path):
    paar(tmp_path, BAU)
    text = welle_text()
    idx = text.index("## Vision-Anker")
    text = text[idx:] + "\n" + text[:idx]
    liste = befunde(schreibe(tmp_path, BAU, "BAUPLAN_Probe_R4.md", text))
    assert any(b["regel"] == "R4" and b["art"] == "form" for b in liste)


def test_r5_kurzfeld_und_ziel_abnahme_praesenz(tmp_path):
    paar(tmp_path, VORHABEN)
    text = welle_text().replace("**Bei Dir:** nichts offen.\n\n", "")
    text = text.replace("**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n", "")
    liste = befunde(schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_R5.md", text))
    teile = {b["teil"] for b in liste if b["regel"] == "R5"}
    assert teile == {"kurzfeld", "ziel-abnahme-praesenz"}


def test_r6_marker_ohne_vorhandenen_hauptplan(tmp_path):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_R6.md", welle_text())  # Hauptplan-Datei fehlt
    assert any(b["regel"] == "R6" and b["art"] == "form" for b in befunde(datei))


def test_hauptplanname_mit_unterstrich_ist_kein_typ_unklar(tmp_path):
    # Regression R14 verworfen: Hauptplan-Name mit Unterstrich ohne Kopf-Feld `Hauptplan:`
    liste = befunde(schreibe(tmp_path, VORHABEN, "BAUPLAN_SYS-PROBE-01_Zusatz.md", haupt_text()))
    assert "R14" not in regeln(liste) and "R6" not in regeln(liste)
    assert not any("Typ unklar" in b["detail"] for b in liste)


def test_r9_zweite_wellen_tabelle_und_spalten(tmp_path):
    text = haupt_text().replace("\n" + LEGENDE, "\n| Welle | Was | notwendigkeit | Status |\n|---|---|---|---|\n"
                                "| x | y | muss | 📋 |\n\n" + LEGENDE, 1)
    liste = befunde(schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_R9.md", text))
    texte = [b["detail"] for b in liste if b["regel"] == "R9"]
    assert any("weitere Wellen-Tabelle" in t for t in texte), texte
    assert any("Spalten nicht kanonisch" in t for t in texte), texte


def test_r10_misst_groesse_ohne_schwelle(tmp_path):
    datei = schreibe(tmp_path, BAU, WELLE, welle_text())
    r10 = [b for b in befunde(datei) if b["regel"] == "R10"]
    assert len(r10) == 1 and r10[0]["art"] == "hinweis"
    assert r10[0]["zeichen"] == len(welle_text())


def test_hinweisregeln_r11_r12_r13_halten_nie_form(tmp_path):
    text = welle_text() + "\n## Frühere Fassungen\n\nalt\n"
    text = text.replace("## Hans-Übersicht\n\n", "## Hans-Übersicht\n\nSiehe scripts/probe.py.\n\n", 1)
    text = text.replace("**Als Nächstes:** Sauber halten.", "**Als Nächstes:** a\nb\nc\nd")
    paar(tmp_path, VORHABEN)
    liste = befunde(schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_H.md", text))
    assert {"R11", "R12", "R13"} <= regeln(liste)
    assert all(b["art"] == "hinweis" for b in liste if b["regel"] in ("R11", "R12", "R13"))
    assert formbefunde(liste) == []


def test_konzept_liefert_nur_r12_hinweis(tmp_path):
    h, _ = paar(tmp_path, VORHABEN)
    konzept = schreibe(tmp_path, VORHABEN, "KONZEPT_Probe.md",
                       "# KONZEPT\n\n" + ZIEL_KARTE + VISION + "\nDer Lauf steht in scripts/probe.py.\n")
    liste = befunde(konzept)
    assert liste and regeln(liste) == {"R12"} and all(b["art"] == "hinweis" for b in liste)


def test_kein_plan_ist_ein_lauter_fehler(tmp_path):
    memo = schreibe(tmp_path, VORHABEN, "MEMO_X.md", "# x\n")
    with pytest.raises(w.KernFehler):
        befunde(memo)


@pytest.mark.parametrize("ordner", ORDNER)
def test_paar_r8_widerspruch_beide_fundstellen(tmp_path, ordner):
    h, wl = paar(tmp_path, ordner, haupt_status="📋", welle_status="✅")
    liste = w.pruefe_paar(h.read_text(encoding="utf-8"), str(h), wl.read_text(encoding="utf-8"), str(wl))
    assert [b["regel"] for b in liste] == ["R8", "R8"]
    assert {os.path.realpath(b["datei"]) for b in liste} == {os.path.realpath(str(h)), os.path.realpath(str(wl))}
    assert all(b["art"] == "hinweis" and b["zeile"] >= 1 for b in liste)


def test_paar_r8_umgekehrt_haupt_fertig_welle_offen(tmp_path):
    h, wl = paar(tmp_path, VORHABEN, haupt_status="✅", welle_status="📋")
    liste = w.pruefe_paar(h.read_text(encoding="utf-8"), str(h), wl.read_text(encoding="utf-8"), str(wl))
    assert [b["regel"] for b in liste] == ["R8", "R8"]
    assert all(b["art"] == "hinweis" for b in liste)


def test_paar_r8_unterpunkt_ist_keine_etappe(tmp_path):
    """A3 (Hans 2026-10-26): ein `↳`-Unterpunkt zählt weder als erledigt noch als
    offen — ein geparkter Unterpunkt macht aus einer fertigen Welle keinen
    Widerspruch (Belege: PILOTREIHE :16/:20, Produktions_Ordnung :61/:69)."""
    h, wl = paar(tmp_path, VORHABEN, haupt_status="✅", welle_status="✅")
    text = wl.read_text(encoding="utf-8").replace(
        "| Aufsetzen (W1-1) | Gerüst steht | muss | ✅ |\n",
        "| Aufsetzen (W1-1) | Gerüst steht | muss | ✅ |\n"
        "| ↳ Geparkter Unterpunkt | später | kann | ⏸ Park · Auslöser: X · Review 2026-12-01 |\n")
    wl.write_text(text, encoding="utf-8")
    liste = w.pruefe_paar(h.read_text(encoding="utf-8"), str(h), text, str(wl))
    assert [b for b in liste if b["regel"] == "R8"] == []


def test_paar_r8_echter_widerspruch_bleibt(tmp_path):
    """A3-Gegenprobe: eine echte offene Etappe (kein `↳`) gegen ✅ bleibt R8."""
    h, wl = paar(tmp_path, VORHABEN, haupt_status="✅", welle_status="✅")
    text = wl.read_text(encoding="utf-8").replace(
        "| Nachweisen (W1-2) | Zahl wird abgelesen | muss | ✅ |",
        "| Nachweisen (W1-2) | Zahl wird abgelesen | muss | 📋 |")
    wl.write_text(text, encoding="utf-8")
    liste = w.pruefe_paar(h.read_text(encoding="utf-8"), str(h), text, str(wl))
    assert [b["regel"] for b in liste] == ["R8", "R8"]
    assert all(b["art"] == "hinweis" for b in liste)


def doppelte_zeile(text):
    """Hauptplan-Text (Status ✅) mit zwei Zeilen auf denselben Wellen-Plan (R7)."""
    zeile = "| Probe (W1, [Wellen-Bauplan](%s)) | tut etwas | muss | ✅ |\n" % WELLE
    assert zeile in text
    return text.replace(zeile, zeile + zeile.replace("Probe (W1", "Probe2 (W1"))


def ohne_zeilen_link(text):
    return text.replace("[Wellen-Bauplan](%s)" % WELLE, "Wellen-Bauplan")


def test_paar_r7_doppelte_zeile(tmp_path):
    h, wl = paar(tmp_path, VORHABEN, haupt_status="✅")
    r7 = w.pruefe_paar(doppelte_zeile(haupt_text("✅")), str(h),
                       wl.read_text(encoding="utf-8"), str(wl))
    assert [b["regel"] for b in r7] == ["R7", "R7"] and r7[0]["zeile"] != r7[1]["zeile"]
    assert all(b["datei"] == str(h) for b in r7)


@pytest.mark.parametrize("ordner", ORDNER)
def test_paar_ohne_hauptplan_zeile_mit_rueck_link_besteht(tmp_path, ordner):
    """Hans 2026-11-30: gueltiger Rueck-Link ohne Wellen-Zeile ist kein Befund
    (auch kein R8), auch wenn der Hauptplan mit uebergeben ist."""
    h, wl = paar(tmp_path, ordner, haupt_status="📋", welle_status="✅")
    h.write_text(ohne_zeilen_link(haupt_text("📋")), encoding="utf-8")
    assert w.pruefe_paar(h.read_text(encoding="utf-8"), str(h),
                         wl.read_text(encoding="utf-8"), str(wl)) == []
    ergebnis, zeilen = w.docwacht_tor([str(h), str(wl)], "plan_pruefung", root=str(tmp_path))
    assert ergebnis != "halt", zeilen
    assert not any(" R7 " in z or " R8 " in z for z in zeilen), zeilen


def test_paar_ohne_hauptplan_zeile_und_ohne_rueck_link_haelt_r6(tmp_path):
    h, wl = paar(tmp_path, VORHABEN)
    h.write_text(ohne_zeilen_link(haupt_text()), encoding="utf-8")
    wl.write_text(wl.read_text(encoding="utf-8").replace("(%s)" % HAUPT, "(BAUPLAN_Fehlt.md)"),
                  encoding="utf-8")
    liste = w.pruefe_paar(h.read_text(encoding="utf-8"), str(h),
                          wl.read_text(encoding="utf-8"), str(wl))
    assert [b["regel"] for b in liste] == ["R6"]
    ergebnis, zeilen = w.docwacht_tor([str(h), str(wl)], "plan_pruefung", root=str(tmp_path))
    # #6065 Hans 2027-01-01: R6 meldet nur, bleibt voll sichtbar.
    assert ergebnis == "weiter", zeilen
    assert zeilen[-1].startswith(w.MELDE_PRAEFIX) and "R6" in zeilen[-1]


def test_paar_r6_wellenplan_zeigt_auf_anderen_hauptplan(tmp_path):
    h, wl = paar(tmp_path, VORHABEN)
    anderer = schreibe(tmp_path, VORHABEN, "BAUPLAN_Anders.md", haupt_text())
    liste = w.pruefe_paar(anderer.read_text(encoding="utf-8"), str(anderer),
                          wl.read_text(encoding="utf-8"), str(wl))
    assert [b["regel"] for b in liste] == ["R6"] and liste[0]["art"] == "form"


def test_paar_text_weicht_von_datei_ab_ist_laut(tmp_path):
    h, wl = paar(tmp_path, VORHABEN)
    with pytest.raises(w.KernFehler):
        w.pruefe_paar(h.read_text(encoding="utf-8"), str(h), welle_text("📋"), str(wl))


def test_cli_pruefen_exit_null_trotz_befund(tmp_path, capsys):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_C.md", welle_text().replace(LEGENDE, "**Legende:** ✅"))
    assert w.main(["pruefen", str(datei)]) == 0
    ausgabe = json.loads(capsys.readouterr().out)
    assert any(b["regel"] == "R3" for b in ausgabe)


def _git(root, *a):
    subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, text=True)


def test_messlauf_zaehlt_beide_ordner_und_zieht_handprobe_deterministisch(tmp_path):
    # echte Glob-Menge: <Vorhaben>/<bereich>/<nr>-<name>/*.md und flach <Vorhaben>/BAUPLAN_*.md unter --root
    paar(tmp_path, VORHABEN, haupt_status="📋", welle_status="✅")
    schreibe(tmp_path, BAU, "BAUPLAN_Bau.md", haupt_text().replace(WELLE, "BAUPLAN_Bau_W.md"))
    (tmp_path / _ort_wurzeln.REL_BEFUNDE).mkdir(parents=True)
    (tmp_path / _ort_wurzeln.REL_BEFUNDE / "MEMO_Pruefer-Ausfaelle.md").write_text(
        "Prompt is too long bei Auftrag 779.586 Bytes\n", encoding="utf-8")
    (tmp_path / "_archive" / "plan" / "protokolle").mkdir(parents=True)
    (tmp_path / "_archive" / "plan" / "protokolle" / "PROT_2026-10-06_set-r-2.md").write_text(
        "Prompt is too long, Auftrag 887.114 Bytes\n", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
    e1, h1, b1 = w.messung(str(tmp_path), "2000-01-01", 7)
    e2, h2, _b2 = w.messung(str(tmp_path), "2000-01-01", 7)
    assert e1["plaene"]["gesamt"] == 3 and e1["plaene"]["reno"] == 2 and e1["plaene"]["bau"] == 1
    assert e1["plaene"]["seit"] == 3 and e1["plaene"]["wellen_paare"] == 1
    assert any(z["regel"] == "R8" and z["ordner"] == "reno" and z["treffer"] == 2 for z in e1["je_regel_und_ordner"])
    assert {z["ordner"] for z in e1["je_regel_und_ordner"] if z["regel"] == "R10"} == {"reno", "bau"}
    assert h1["regeln"]["R8"]["gezogen"] == 2 and h1["regeln"]["R8"]["eintraege"][0]["gegenstelle"]
    assert all(e["urteil"] is None for r in h1["regeln"].values() for e in r["eintraege"])
    assert h1 == h2
    assert [g["groessen"] for g in e1["r10_ausfall_groessen_roh"]] == [["779.586 Bytes"], ["887.114 Bytes"]]
    assert all("seit" in b for b in b1)


# --- BW-4: Anzeige-Format ----------------------------------------------------------------------

def test_formatiere_befunde_vollstaendig(tmp_path):
    paar(tmp_path, BAU)
    text = welle_text()
    idx = text.index("## Vision-Anker")
    liste = befunde(schreibe(tmp_path, BAU, "BAUPLAN_Probe_F.md", text[idx:] + "\n" + text[:idx]))
    # Kuenstlich viele Befunde: keine Kuerzung, kein Deckel.
    viele = liste + [w._befund("R11", "x.md", n, "Detail %d" % n, "hinweis") for n in range(1, 61)]
    zeilen = w.formatiere_befunde(viele)
    assert len(zeilen) == len(viele) + 1
    for b, zeile in zip(viele, zeilen):
        assert zeile == "[DOCWACHT] %s %s %s:%d — %s" % (b["art"], b["regel"], b["datei"],
                                                         b["zeile"], b["detail"])
    assert zeilen[-1] == "[DOCWACHT] %d Befund(e) — nur Anzeige, kein Halt (B4 = B)" % len(viele)
    assert w.formatiere_befunde([]) == ["[DOCWACHT] 0 Befund(e) — nur Anzeige, kein Halt (B4 = B)"]


# --- BW5-1: Entscheid, Freigabe-Quelle, Tor-Hilfe und Notausgang -------------

def test_halt_freigabe_ist_reha_e2b_menge():
    """E5: EINE Quelle, genau die Reha-E1/E2-Freigabe (BW5b-10/-12 Hans
    2026-10-24/26; Wiederfreigabe Reha E1 Hans 2026-11-07): R5a entfällt (D3),
    TEIL_KENNUNG ohne ziel-abnahme-zustand; flach, R5 nie drin."""
    # #6065 Hans 2027-01-01: R6/R7/R8 sind die getrennte Melde-Menge.
    assert w.HALT_FREIGABE == ("R2", "R3", "R4", "R5b", "R5c", "R9")
    assert w.MELDE_FREIGABE == ("R6", "R7", "R8")
    assert isinstance(w.HALT_FREIGABE, tuple)
    assert "R5" not in w.HALT_FREIGABE
    assert w.TEIL_KENNUNG == {("R5", "kurzfeld"): "R5b",
                              ("R5", "ziel-abnahme-praesenz"): "R5c"}


# --- BW5b-10: je freigegebener Regel ein Halt (mit und ohne Notausgang) ----------

def _r2_text():
    return haupt_text().replace(KOPF_HAUPT, KOPF_HAUPT.replace(" · **Konzept:**", "\n**Konzept:**")
                                + " · **Klasse:** 2", 1)


def _r3_text(status_zelle="📋", legende=LEGENDE):
    return haupt_text().replace("| muss | 📋 |", "| muss | %s |" % status_zelle, 1).replace(
        LEGENDE, legende, 1)


def _r5b_text():
    return haupt_text().replace("**Bei Dir:** nichts offen.\n\n", "")


def _r5c_text():
    return haupt_text().replace("**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n", "")


def _r6_text():
    # Wellenplan mit Kopf-Feld `Hauptplan:`, dessen Hauptplan-Datei fehlt.
    return welle_text().replace("[P](%s)" % HAUPT, "[P](BAUPLAN_Fehlt.md)")


# Hans 2026-10-26: erklärendes Wort und Datum in der Status-Zelle sind Fehler;
# die Park-Form braucht Auslöser UND Review (dokument_architektur.md:63).
R3_FAELLE = {
    "wort-erledigt": _r3_text("✅ erledigt"),
    "wort-offen": _r3_text("📋 offen"),
    "datum": _r3_text("✅ 2026-10-20"),
    "park-ohne-ausloeser": _r3_text("⏸ Park · Review 2026-12-01"),
    "park-ohne-review": _r3_text("⏸ Park · Auslöser: Hans-Wort"),
    "ohne-legende": _r3_text(legende="**Legende:** ✅ 📋"),
}
HALT_FAELLE = [("R2", _r2_text()), ("R5b", _r5b_text()),
               ("R5c", _r5c_text()), ("R6", _r6_text())] + [
    ("R3", t) for t in R3_FAELLE.values()]
HALT_IDS = ["R2", "R5b", "R5c", "R6"] + ["R3-" + k for k in R3_FAELLE]


@pytest.mark.parametrize("kennung,text", HALT_FAELLE, ids=HALT_IDS)
def test_freigegebene_regel_haelt_ohne_notausgang(tmp_path, kennung, text):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_Frei.md", text)
    for moment in w.HALT_MOMENTE:
        ergebnis, zeilen = w.docwacht_tor([str(datei)], moment, root=str(tmp_path))
        # #6065: R6 meldet nur; die anderen bisherigen Halt-Faelle bleiben hart.
        assert ergebnis == ("weiter" if kennung == "R6" else "halt"), (moment, zeilen)
        praefix = w.MELDE_PRAEFIX if kennung == "R6" else w.HALT_PRAEFIX
        assert zeilen[-1].startswith(praefix) and kennung + " (form)" in zeilen[-1], zeilen[-1]
    for moment in ("anlegen", "anmelden"):
        assert w.docwacht_tor([str(datei)], moment, root=str(tmp_path))[0] == "weiter"


@pytest.mark.parametrize("kennung,text", HALT_FAELLE, ids=HALT_IDS)
def test_freigegebene_regel_notausgang_uebergeht_halt(tmp_path, monkeypatch, kennung, text):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_Frei.md", text)
    aufzeichnung = _fake_notiz(monkeypatch)
    ergebnis, zeilen = w.docwacht_tor(
        [str(datei)], "bau_auftrag", notausgang="bewusst: Probe %s" % kennung,
        set_id="ticket-42", welle_id="W-BW5B-10", main_root=str(tmp_path), root=str(tmp_path))
    # #6065: R6 braucht keinen Notausgang und darf keine Notiz schreiben.
    if kennung == "R6":
        assert ergebnis == "weiter" and zeilen[-1].startswith(w.MELDE_PRAEFIX)
        assert kennung + " (form)" in zeilen[-1] and aufzeichnung == []
        return
    assert ergebnis == "notausgang", zeilen
    assert any(z.startswith(w.HALT_PRAEFIX) and kennung + " (form)" in z for z in zeilen), zeilen
    assert len(aufzeichnung) == 1
    assert aufzeichnung[0]["args"][:3] == ("issue", "comment", "42")
    assert "%s/BAUPLAN_Probe_Frei.md" % VORHABEN in aufzeichnung[0]["text"]


def test_r3_park_vollform_haelt_nicht(tmp_path):
    """Gegenprobe: `⏸ Park · Auslöser: <Wort> · Review JJJJ-MM-TT` ist sauber."""
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_Park.md",
                     _r3_text("⏸ Park · Auslöser: Hans-Wort · Review 2026-12-01"))
    assert [b for b in befunde(datei) if b["regel"] == "R3"] == []
    assert w.docwacht_tor([str(datei)], "plan_pruefung", root=str(tmp_path))[0] == "weiter"


def test_r5_teile_halten_je_eigener_kennung(tmp_path):
    """F12: R5a/R5b/R5c sind getrennt freigegeben (BW5b-12, Hans 2026-10-26) —
    jede Kennung hält nur ihren Teil, die ganze Regel R5 hält alle drei."""
    text = haupt_text().replace("**Bei Dir:** nichts offen.\n\n", "")
    text = text.replace("**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n", "")
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_R5Teil.md", text)
    liste = [b for b in befunde(datei) if b["regel"] == "R5"]
    teile = {b["teil"] for b in liste}
    assert teile == {"kurzfeld", "ziel-abnahme-praesenz"}
    for kennung, teil in (("R5b", "kurzfeld"), ("R5c", "ziel-abnahme-praesenz")):
        for b in liste:
            r = w.entscheide_weitergabe([b], "angefasst", "abschluss", (kennung,))
            assert r["haelt_an"] is (b["teil"] == teil), (kennung, b)
    # Ganze Regel R5 frei -> alle Teile halten (Teil-Kennung schränkt nur ein).
    r = w.entscheide_weitergabe(liste, "angefasst", "abschluss", ("R5",))
    assert r["haelt_an"] is True
    # Beide Teile sind in der heutigen Freigabe -> das Tor hält an.
    ergebnis, zeilen = w.docwacht_tor([str(datei)], "abschluss", root=str(tmp_path))
    assert ergebnis == "halt", zeilen


def test_uebersicht_rechnet_freigabe_ohne_volllauf(tmp_path):
    """Übersicht: alle freigegebenen Kennungen haben eine Schnell-Prüfung (kein
    `pruefe_plan`-Volllauf); je Kennung zählt der haltende Plan. Reha E2b (D3):
    R5 trägt nur noch Kurzfelder und Ziel-Abnahme-Präsenz."""
    for name, text in (("BAUPLAN_A.md", _r2_text()), ("BAUPLAN_B.md", _r5c_text()),
                       ("BAUPLAN_C.md", R3_FAELLE["wort-erledigt"]),
                       ("BAUPLAN_D.md", haupt_text())):
        schreibe(tmp_path, VORHABEN, name, text)
    ue = w.uebersicht_halt_regeln(str(tmp_path))
    assert ue["voll_geprueft"] == [] and ue["fehler"] == []
    assert ue["je_regel"]["R2"] == 1 and ue["je_regel"]["R5c"] == 1 and ue["je_regel"]["R3"] == 1


@pytest.mark.parametrize("ordner", ORDNER)
@pytest.mark.parametrize("kopf_marker", ("**Hauptplan:**", "**Haupt<!-- Probe -->plan:**"))
def test_uebersicht_hauptplan_mit_html_kommentar_wie_weitergabe_kern(tmp_path, ordner, kopf_marker):
    """Auch ein durch HTML-Kommentar geteilter Kopf-Link darf R7 nicht verdecken."""
    h, wl = paar(tmp_path, ordner, haupt_status="✅", welle_status="✅")
    h.write_text(doppelte_zeile(haupt_text("✅")), encoding="utf-8")
    wl.write_text(welle_text("✅").replace("**Hauptplan:**", kopf_marker), encoding="utf-8")
    pfade = [str(h), str(wl)]
    ue = w.uebersicht_halt_regeln(str(tmp_path), plaene=pfade, freigabe=("R7",))
    kern = w._weitergabe_kern(pfade, "abschluss", ("R7",), root=str(tmp_path))
    assert ue["fehler"] == []
    assert kern["haelt_an"] is True
    assert ue["je_regel"]["R7"] == 1
    assert set(ue["haltende_plaene"]) == set(kern["haltende_papiere"])
    schnell_r7 = [b for bs in ue["haltende_plaene"].values() for b in bs if b["regel"] == "R7"]
    voll_r7 = [b for b in kern["befunde"] if b["regel"] == "R7"]
    def normiert(befund):
        return {**befund, "datei": os.path.realpath(befund["datei"])}

    assert list(map(normiert, schnell_r7)) == list(map(normiert, voll_r7))
    assert len(voll_r7) == 2


def _r7_befunde(tmp_path, ordner=VORHABEN):
    h, wl = paar(tmp_path, ordner, haupt_status="✅", welle_status="✅")
    doppelt = doppelte_zeile(haupt_text("✅"))
    # pruefe_paar liest den Wellenplan über seinen Pfad (Text-Datei-Gleichheit):
    return w.pruefe_paar(doppelt, str(h), wl.read_text(encoding="utf-8"), str(wl)), h, wl, doppelt


def test_entscheid_r7_haelt_bei_angefasstem_hauptplan(tmp_path):
    liste, h, _wl, _ohne = _r7_befunde(tmp_path)
    assert [b["regel"] for b in liste] == ["R7", "R7"] and liste[0]["art"] == "paar"
    for status in ("neu", "angefasst"):
        r = w.entscheide_weitergabe(liste, status, "abschluss", w.HALT_FREIGABE)
        # #6065 Hans 2027-01-01: R7 nicht mehr in der Halt-Freigabe.
        assert r["haelt_an"] is False and r["weiter"] is True
        assert r["gruende"] == []


def test_entscheid_r7_meldet_bei_ruhendem_hauptplan(tmp_path):
    liste, h, _wl, _ohne = _r7_befunde(tmp_path)
    r = w.entscheide_weitergabe(liste, "ruhend", "abschluss", w.HALT_FREIGABE)
    assert r["haelt_an"] is False and r["weiter"] is True, r
    for moment in w.HALT_MOMENTE:
        assert w.entscheide_weitergabe(liste, "ruhend", moment, w.HALT_FREIGABE)["haelt_an"] is False


@pytest.mark.parametrize("haupt,welle", [("📋", "✅"), ("✅", "📋")])
def test_entscheid_r8_meldet_nach_freigabe(tmp_path, haupt, welle):
    """W3: R8 meldet in beiden Richtungen, auch bei Freigabe kein Halt."""
    h, wl = paar(tmp_path, VORHABEN, haupt_status=haupt, welle_status=welle)
    liste = w.pruefe_paar(h.read_text(encoding="utf-8"), str(h),
                          wl.read_text(encoding="utf-8"), str(wl))
    assert any(b["regel"] == "R8" for b in liste)
    r = w.entscheide_weitergabe(liste, "angefasst", "plan_pruefung", w.HALT_FREIGABE)
    assert r["haelt_an"] is False and r["weiter"] is True, r
    ohne = tuple(k for k in w.HALT_FREIGABE if k != "R8")
    r2 = w.entscheide_weitergabe(liste, "angefasst", "plan_pruefung", ohne)
    assert r2["haelt_an"] is False and r2["weiter"] is True, r2


def test_r8_braucht_keinen_notausgang(tmp_path, monkeypatch):
    """W3: R8 bleibt sichtbar, schreibt aber nie eine Notausgang-Notiz."""
    h, wl = paar(tmp_path, VORHABEN, haupt_status="📋", welle_status="✅")
    pfade = [str(h), str(wl)]
    ergebnis, zeilen = w.docwacht_tor(pfade, "plan_pruefung", root=str(tmp_path))
    assert ergebnis == "weiter", zeilen
    assert any("R8" in z for z in zeilen)
    aufzeichnung = _fake_notiz(monkeypatch)
    ergebnis, zeilen = w.docwacht_tor(
        pfade, "plan_pruefung", notausgang="bewusst: Probe R8", set_id="ticket-42",
        welle_id="W-BW5B-12", main_root=str(tmp_path), root=str(tmp_path))
    assert ergebnis == "weiter", zeilen
    assert not any(z.startswith(w.HALT_PRAEFIX) for z in zeilen), zeilen
    assert aufzeichnung == []


def test_uebersicht_neue_kennungen_haben_schnellpfad(tmp_path):
    """BW5b-12: R5b, R5c und R6 haben einen schnellen Einzel-Prüfer; R8 läuft
    als Paar-Regel — kein voller `pruefe_plan`-Lauf, Laufzeit bleibt klein."""
    assert {"R5b", "R5c", "R6"} <= set(w._UEBERSICHT_EIGEN)
    schreibe(tmp_path, VORHABEN, "BAUPLAN_R5b.md", _r5b_text())
    schreibe(tmp_path, VORHABEN, "BAUPLAN_R5c.md", _r5c_text())
    schreibe(tmp_path, VORHABEN, "BAUPLAN_R6.md", _r6_text())
    paar(tmp_path, VORHABEN, haupt_status="📋", welle_status="✅")
    ue = w.uebersicht_halt_regeln(str(tmp_path))
    assert ue["fehler"] == [] and ue["voll_geprueft"] == []
    assert ue["je_regel"]["R5b"] == 1
    assert ue["je_regel"]["R5c"] == 1
    # #6065: die Uebersicht zeigt nur harte Regeln, keine Melde-Regeln.
    assert not {"R6", "R7", "R8"}.intersection(ue["je_regel"])
    assert ue["laufzeit_s"] < 5.0


def test_entscheid_unbekannter_moment(tmp_path):
    liste = [w._befund("R4", "x.md", 1, "Reihenfolge", "form")]
    with pytest.raises(ValueError):
        w.entscheide_weitergabe(liste, "angefasst", "irgendwann", w.HALT_FREIGABE)
    with pytest.raises(ValueError):
        w.entscheide_weitergabe(liste, "halbfertig", "abschluss", w.HALT_FREIGABE)


def test_weitergabe_pruefen_paar_beide_richtungen(tmp_path):
    # VORHABEN-Ordner-Fixture; beide Papiere angelegt, Hauptplan mit DOPPELTER Link-Zeile.
    _h, _wl = paar(tmp_path, VORHABEN, haupt_status="✅", welle_status="✅")
    h_path = tmp_path / VORHABEN / HAUPT
    h_path.write_text(doppelte_zeile(haupt_text("✅")), encoding="utf-8")
    wl_path = tmp_path / VORHABEN / WELLE
    root = str(tmp_path)
    # #6065: Angefasster Hauptplan mit R7 meldet nur, Zeilen bleiben sichtbar.
    haelt, zeilen = w.weitergabe_pruefen([str(h_path), str(wl_path)], "plan_pruefung", root=root)
    assert haelt is False
    assert w.MELDE_PRAEFIX in zeilen[-1] and "R7" in zeilen[-1]
    assert any(" R7 " in z for z in zeilen)
    # Angefasster Wellenplan allein → R7 am nicht übergebenen Hauptplan meldet nur:
    haelt2, zeilen2 = w.weitergabe_pruefen([str(wl_path)], "plan_pruefung", root=root)
    assert haelt2 is False
    assert any(" R7 " in z for z in zeilen2), zeilen2
    assert zeilen2[-1].startswith("[DOCWACHT]") and w.HALT_PRAEFIX not in zeilen2[-1]


# BSP-5-1-Halt-Fixture (wie tests/test_docwacht_bw4_verdrahtung.py): falsche
# Abschnitts-Reihenfolge (Vision vor Hans) → form-Befund R4, freigeschaltet.
ZF = ("\n## Ziel-Karte\n| **Versuchsobjekt** | keins |\n"
      "\n## Zuordnung Kernziel → Welle\n")
HALT_TEXT = ("# BAUPLAN — Probe\n\n## Vision-Anker\n\nText\n\n"
             "## Hans-Übersicht\n\nText\n" + ZF)


def test_docwacht_tor_halt_ohne_notausgang(tmp_path):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_Tor.md", HALT_TEXT)
    ergebnis, zeilen = w.docwacht_tor([str(datei)], "plan_pruefung")
    assert ergebnis == "halt"
    assert zeilen[-1].startswith(w.HALT_PRAEFIX) and "--docwacht-notausgang" in zeilen[-1]
    assert any(" R4 " in z for z in zeilen)
    ergebnis_anzeige, _z = w.docwacht_tor([str(datei)], "anlegen")
    assert ergebnis_anzeige == "weiter", "Anlege-Moment hält nie"


def test_docwacht_tor_weiter_bei_sauberem_plan(tmp_path):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_Q.md", haupt_text("✅"))
    # Sauberer Hauptplan ohne Kopf-Feld `Hauptplan:` -> kein R6, keine Form-Regel.
    ergebnis, zeilen = w.docwacht_tor([str(datei)], "bau_auftrag", root=str(tmp_path))
    assert ergebnis == "weiter", zeilen
    assert zeilen[-1].startswith("[DOCWACHT]") and w.HALT_PRAEFIX not in zeilen[-1]


def _fake_notiz(monkeypatch, ok=True):
    """W-ABBAU-3 E7: Notausgang-Notiz = Kommentar am Ticket über
    `ticket_sitzung._gh`; der Fake schreibt nichts nach außen."""
    import ticket_sitzung as _ts
    aufzeichnung = []

    def fake(*args):
        aufzeichnung.append({"args": args, "text": args[-1]})
        if not ok:
            sys.exit("ABBRUCH: `gh issue comment` fehlgeschlagen: Probe")
        return ""
    monkeypatch.setattr(_ts, "_gh", fake)
    return aufzeichnung


def test_docwacht_tor_notausgang_schreibt_notiz(tmp_path, monkeypatch):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_NA.md", HALT_TEXT)
    aufzeichnung = _fake_notiz(monkeypatch)
    ergebnis, zeilen = w.docwacht_tor(
        [str(datei)], "abschluss", notausgang="bewusst: Notausgang-Probe",
        set_id="ticket-42", welle_id="W-BW5", main_root=str(tmp_path))
    assert ergebnis == "notausgang", zeilen
    assert any("NOTAUSGANG (abschluss)" in z for z in zeilen)
    assert any("am Ticket" in z for z in zeilen)
    assert len(aufzeichnung) == 1
    assert aufzeichnung[0]["args"][:3] == ("issue", "comment", "42")
    text = aufzeichnung[0]["text"]
    assert "DOCWACHT-NOTAUSGANG" in text
    assert str(datei) in text, text


def test_docwacht_tor_notausgang_ohne_ticket_kennung_haelt(tmp_path, monkeypatch):
    """W-ABBAU-3 E7: ohne `ticket-<nr>` keine Notiz, der Halt bleibt."""
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_NA5.md", HALT_TEXT)
    aufzeichnung = _fake_notiz(monkeypatch)
    ergebnis, zeilen = w.docwacht_tor(
        [str(datei)], "abschluss", notausgang="Grund", set_id="kein-ticket",
        main_root=str(tmp_path))
    assert ergebnis == "notiz_fehlt", zeilen
    assert aufzeichnung == []


def test_docwacht_tor_notausgang_leerer_grund(tmp_path):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_NA2.md", haupt_text())
    with pytest.raises(ValueError):
        w.docwacht_tor([str(datei)], "abschluss", notausgang="   ", set_id="ticket-9001")


def test_docwacht_tor_notausgang_ohne_set_id(tmp_path):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_NA3.md", haupt_text())
    with pytest.raises(ValueError):
        w.docwacht_tor([str(datei)], "abschluss", notausgang="Grund", set_id=None)


def test_docwacht_tor_notausgang_notiz_fehlt_haelt(tmp_path, monkeypatch):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_NA4.md", HALT_TEXT)
    _fake_notiz(monkeypatch, ok=False)
    ergebnis, zeilen = w.docwacht_tor(
        [str(datei)], "abschluss", notausgang="Grund", set_id="ticket-42",
        main_root=str(tmp_path))
    assert ergebnis == "notiz_fehlt"
    assert zeilen[-1].startswith(w.HALT_PRAEFIX) or any(
        x.startswith(w.HALT_PRAEFIX) for x in zeilen)
    assert any("Notausgang-Notiz nicht geschrieben" in z for z in zeilen)


def test_docwacht_tor_kernfehler_nicht_geprueft(tmp_path, monkeypatch):
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_KE.md", haupt_text())
    def kaputt(text, pfad, **kwargs):
        raise w.KernFehler("leser weg")
    monkeypatch.setattr(w, "pruefe_plan", kaputt)
    ergebnis, zeilen = w.docwacht_tor([str(datei)], "plan_pruefung")
    assert ergebnis == "nicht_geprueft"
    assert zeilen == ["[DOCWACHT] ⚠ Wächter nicht geprüft (KernFehler: leser weg) — kein Halt"]



# --- Reha Welle 1397 E2b: neue Tests (D1/D2/D3/D5/D6) ----------------------------

PARK_ZELLE = "⏸ Park · Auslöser: Probe · Review 2026-12-01"


def _welle_mit_tabellenkern(tabellenkern):
    text = welle_text("✅")
    anfang = text.index(TABELLE_KOPF) + len(TABELLE_KOPF)
    ende = text.index(LEGENDE, anfang)
    return text[:anfang] + tabellenkern + text[ende:]


def _r8_befunde(tmp_path, tabellenkern=None, haupt_status="✅"):
    """Reha-Test-Hilfe: schreibt Haupt- und Wellen-Plan, prüft das PAAR (R8)."""
    haupt_txt = haupt_text(haupt_status)
    h_path = schreibe(tmp_path, VORHABEN, HAUPT, haupt_txt)
    welle_txt = _welle_mit_tabellenkern(tabellenkern) if tabellenkern is not None else welle_text("✅")
    w_path = schreibe(tmp_path, VORHABEN, WELLE, welle_txt)
    return w.pruefe_paar(haupt_txt, str(h_path), welle_txt, str(w_path))


def test_r8_hauptplan_fertig_welle_ganz_geparkt_haelt(tmp_path):
    """Reha 2.3 Kontra-Korrektur (D2-A-Faelle): x=0 und y=p (ganz geparkt) mit
    ✅ im Hauptplan ist ein Widerspruch (R8)."""
    tabellenkern = (
        "| Probe (E1) | 1 | muss | " + PARK_ZELLE + " |" + "\n"
        "| Probe (E2) | 1 | muss | " + PARK_ZELLE + " |" + "\n")
    liste = _r8_befunde(tmp_path, tabellenkern)
    assert any(b["regel"] == "R8" for b in liste), liste


def test_r8_hauptplan_fertig_welle_eine_erledigt_kein_alarm(tmp_path):
    """Reha 2.3 (a): mit mindestens einer erledigten Etappe zählt Park —
    x=1, y=3, p=2: kein R8 für ✅ im Hauptplan."""
    tabellenkern = (
        "| Probe (E1) | 1 | muss | ✅ |" + "\n"
        "| Probe (E2) | 1 | muss | " + PARK_ZELLE + " |" + "\n"
        "| Probe (E3) | 1 | muss | " + PARK_ZELLE + " |" + "\n")
    liste = _r8_befunde(tmp_path, tabellenkern)
    assert not any(b["regel"] == "R8" for b in liste), [b["detail"] for b in liste if b["regel"] == "R8"]


def test_r8_hauptplan_offen_welle_park_rest_kein_alarm(tmp_path):
    """Reha 2.3 (b, Pin gegen die 6 neuen Alarme): Hauptplan 📋 gegen Wellen-Bauplan
    mit Park-Resten (4 ✅ + 6 ⏸) ist kein Widerspruch."""
    tabellenkern = (
        "".join("| Probe (E%d) | 1 | muss | ✅ |\n" % i for i in range(1, 5))
        + "".join("| Probe (E%d) | 1 | muss | %s |\n" % (i, PARK_ZELLE) for i in range(5, 11)))
    liste = _r8_befunde(tmp_path, tabellenkern, haupt_status="📋")
    assert not any(b["regel"] == "R8" for b in liste), [b["detail"] for b in liste if b["regel"] == "R8"]


def test_r8_sammelzeile_skip(tmp_path):
    """Reha 2.3 (d, D1): eine Hauptplan-Zeile, die zwei Wellen-Bauplan-Links
    trägt, bekommt keinen R8-Befund (der Wellen-Bauplan selbst ist fertig ✅)."""
    welle_txt = welle_text("✅")
    haupt = haupt_text("✅")
    zweite_datei = "BAUPLAN_Probe_W2.md"
    schreibe(tmp_path, VORHABEN, zweite_datei, welle_txt)
    anfang = haupt.index(TABELLE_KOPF)
    tabellenzeile_alle = ("| Probe (W1, W2) | [{a}](BAUPLAN_Probe_W1.md)"
                          .format(a=WELLE)
                          + " · [{b}](BAUPLAN_Probe_W2.md)".format(b=zweite_datei)
                          + " | muss | ✅ |" + "\n")
    neue_haupt = (haupt[:anfang] + TABELLE_KOPF + tabellenzeile_alle
                  + haupt[(haupt.index(LEGENDE, anfang)):])
    h_path = schreibe(tmp_path, VORHABEN, HAUPT, neue_haupt)
    w_path = schreibe(tmp_path, VORHABEN, WELLE, welle_txt)
    liste = w.pruefe_paar(neue_haupt, str(h_path), welle_txt, str(w_path))
    assert not any(b["regel"] == "R8" for b in liste), [b["detail"] for b in liste if b["regel"] == "R8"]


def test_zaehle_welle_fortschritt_regression_pin(tmp_path):
    """Reha 2.3 (e): `zaehle_welle_fortschritt` ohne neuen Parameter liefert
    unverändert `(x, y, laufend)` (Regressions-Pin für D2)."""
    import bauplan_lookup as bl
    d = tmp_path / VORHABEN
    d.mkdir(parents=True, exist_ok=True)
    datei = d / "BAUPLAN_Probe_ZAEHL.md"
    zeilen = ["# BAUPLAN", "", "**Stand:** 2026-11-10", "", "## Hans-Übersicht", "",
              TABELLE_KOPF.rstrip("\n"),
              "| Probe (E1) | 1 | muss | ✅ |", "| Probe (E2) | 1 | muss | 📋 |",
              LEGENDE, ""]
    datei.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    assert bl.zaehle_welle_fortschritt(str(datei)) == (1, 2, None)
    assert bl.zaehle_welle_fortschritt(str(datei), mit_park=True) == (1, 2, None, 0)


def test_r5_c_haelt_ohne_ziel_abnahme_zeile(tmp_path):
    """Reha 2.2 (D3): ohne Zeile `**Ziel-Abnahme:**` bleibt R5c; der Zustand
    einer offenen Ziel-Abnahme (Kern steht) ist KEIN Docwacht-Befund mehr —
    R5a-Verbot (Zustand meldet allein Check 24)."""
    text = welle_text("✅").replace("**Ziel-Abnahme:** nicht erhoben · Grund: Probe" + "\n\n", "")
    schreibe(tmp_path, VORHABEN, HAUPT, haupt_text())
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_R5C.md", text)
    liste = befunde(datei)
    teile = {b.get("teil") for b in liste if b["regel"] == "R5"}
    assert "ziel-abnahme-praesenz" in teile and "ziel-abnahme-zustand" not in teile, liste
    text2 = welle_text("✅").replace("nicht erhoben · Grund: Probe", "offen")
    datei2 = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_R5D.md", text2)
    liste2 = befunde(datei2)
    assert not [b for b in liste2 if b["regel"] == "R5" and b.get("teil") == "ziel-abnahme-zustand"]


def test_r9_fehlende_hans_uebersicht_meldet_r1_nicht_r9(tmp_path):
    """Reha 2.4 (neu nötig): ohne Hans-Übersicht meldet R1 (Pflicht-Marker), nicht R9."""
    text = welle_text("✅").replace("## Hans-Übersicht" + "\n", "")
    datei = schreibe(tmp_path, VORHABEN, WELLE, text)
    liste = befunde(datei)
    assert any(b["regel"] == "R1" for b in liste)
    assert not any(b["regel"] == "R9" for b in liste)


def test_r9_optionale_spalte_haengt_ab_von_kein_r9(tmp_path):
    """Reha 2.4 (neu nötig): optionale Spalte `Hängt ab von` rechts nach `Status`
    → kein R9 (Altbestand-Regel dokument_architektur.md)."""
    text = welle_text("✅").replace(
        TABELLE_KOPF,
        "| Welle | Was sie tut (in einfach) | notwendigkeit | Status | Hängt ab von |" + "\n"
        "|---|---|---|---|---|" + "\n")
    datei = schreibe(tmp_path, VORHABEN, "BAUPLAN_Probe_R9B.md", text)
    liste = befunde(datei)
    assert not any(b["regel"] == "R9" for b in liste)


# --- Korrektur-Runde 4 (Audit 5): D1 nur mit vorhandener Schwester-Welle desselben Hauptplans ---

def _r8_sammelzeile(tmp_path, zweiter_link, zweite_datei=None, zweiter_text=None):
    """Hauptplan ✅ gegen Wellen-Bauplan mit 0 von 2 Etappen ✅ (echter Widerspruch);
    die Hauptplan-Zeile traegt zusaetzlich `zweiter_link`."""
    welle_txt = welle_text("📋")
    haupt = haupt_text("✅")
    if zweite_datei is not None:
        schreibe(tmp_path, VORHABEN, zweite_datei, zweiter_text)
    anfang = haupt.index(TABELLE_KOPF)
    zeile = ("| Probe (W1, W2) | [{a}]({a}) · [zweite]({b}) | muss | ✅ |\n"
             .format(a=WELLE, b=zweiter_link))
    neue_haupt = (haupt[:anfang] + TABELLE_KOPF + zeile + haupt[haupt.index(LEGENDE, anfang):])
    h_path = schreibe(tmp_path, VORHABEN, HAUPT, neue_haupt)
    w_path = schreibe(tmp_path, VORHABEN, WELLE, welle_txt)
    return w.pruefe_paar(neue_haupt, str(h_path), welle_txt, str(w_path))


def test_r8_sammelzeile_nicht_vorhandener_zusatzlink_haelt(tmp_path):
    """Probe des Pruefers: Zusatz-Link auf einen nicht vorhandenen Plan darf R8 nicht abschalten."""
    liste = _r8_sammelzeile(tmp_path, "BAUPLAN_ExistiertNicht.md")
    assert [b["regel"] for b in liste] == ["R8", "R8"], liste


def test_r8_sammelzeile_zusatzlink_fremder_hauptplan_haelt(tmp_path):
    """Zusatz-Link auf vorhandene Welle eines ANDEREN Hauptplans zaehlt nicht."""
    schreibe(tmp_path, VORHABEN, "BAUPLAN_Andere.md", haupt_text("📋"))
    fremd = welle_text("📋").replace(HAUPT, "BAUPLAN_Andere.md")
    liste = _r8_sammelzeile(tmp_path, "BAUPLAN_Fremd_W1.md", "BAUPLAN_Fremd_W1.md", fremd)
    assert [b["regel"] for b in liste] == ["R8", "R8"], liste


@pytest.mark.parametrize("regel", ["R6", "R7", "R8"])
def test_melde_regeln_halten_nicht(tmp_path, monkeypatch, regel):
    """#6065 Hans 2027-01-01: nur Paar-Erkennung meldet, R4 bleibt hart."""
    h, wl = paar(tmp_path, VORHABEN, haupt_status="✅", welle_status="✅")
    if regel == "R6":
        wl.write_text(welle_text().replace("(%s)" % HAUPT, "(BAUPLAN_Fehlt.md)"), encoding="utf-8")
    elif regel == "R7":
        h.write_text(doppelte_zeile(haupt_text("✅")), encoding="utf-8")
    else:
        wl.write_text(welle_text("📋"), encoding="utf-8")
    monkeypatch.setattr(w, "_plan_menge", lambda root: [str(h), str(wl)])
    pfade = [str(h), str(wl)]
    ergebnis, zeilen = w.docwacht_tor(pfade, "plan_pruefung", root=str(tmp_path))
    assert ergebnis == "weiter", zeilen
    assert any(" " + regel + " " in z for z in zeilen[:-1])
    assert zeilen[-1].startswith(w.MELDE_PRAEFIX)
    assert "plan_pruefung" in zeilen[-1] and regel in zeilen[-1] and "hält nicht an" in zeilen[-1]
    text = h.read_text(encoding="utf-8").replace(VISION, "")
    h.write_text(text.replace("## Hans-Übersicht", VISION + "\n## Hans-Übersicht"), encoding="utf-8")
    ergebnis, zeilen = w.docwacht_tor(pfade, "plan_pruefung", root=str(tmp_path))
    assert ergebnis == "halt", zeilen
    assert any(" " + regel + " " in z for z in zeilen[:-1])
    assert zeilen[-1].startswith(w.HALT_PRAEFIX) and "R4" in zeilen[-1]
    assert regel not in zeilen[-1]


@pytest.mark.parametrize("fall", ["lesen", "kern"])
@pytest.mark.parametrize("umgekehrt", [False, True])
@pytest.mark.parametrize("mit_fund", [False, True])
def test_formfund_neben_unlesbarem_plan(tmp_path, monkeypatch, fall, umgekehrt, mit_fund):
    """#6065: Fund gewinnt, alle Ausfaelle bleiben sichtbar (Saat Sicherungszweig)."""
    gut = schreibe(tmp_path, VORHABEN, "BAUPLAN_Gut.md", HALT_TEXT if mit_fund else haupt_text("✅"))
    kaputt = schreibe(tmp_path, VORHABEN, "BAUPLAN_Kaputt.md", haupt_text("✅"))
    fehlt = kaputt.parent / "BAUPLAN_Fehlt.md"
    if fall == "lesen":
        kaputt.write_bytes(b"\xff")
    else:
        echt = w.pruefe_plan
        def pruefen(text, pfad, **kwargs):
            if os.path.realpath(pfad) == os.path.realpath(kaputt):
                raise w.KernFehler("Probe Kernfehler")
            return echt(text, pfad, **kwargs)
        monkeypatch.setattr(w, "pruefe_plan", pruefen)
    pfade = [str(gut), str(kaputt), str(fehlt)]
    if umgekehrt:
        pfade.reverse()
    ergebnis, zeilen = w.docwacht_tor(pfade, "plan_pruefung", root=str(tmp_path))
    assert ergebnis == ("halt" if mit_fund else "nicht_geprueft"), zeilen
    assert sum("⚠ Wächter nicht geprüft (" in z for z in zeilen) == 2
    assert any("BAUPLAN_Kaputt.md" in z or "Probe Kernfehler" in z for z in zeilen)
    assert any("BAUPLAN_Fehlt.md" in z for z in zeilen)
    if mit_fund:
        assert any(" R4 " in z for z in zeilen)
        assert zeilen[-1].startswith(w.HALT_PRAEFIX)
        haelt, weitergabe = w.weitergabe_pruefen(pfade, "plan_pruefung", root=str(tmp_path))
        assert haelt and weitergabe == zeilen
    else:
        with pytest.raises(w.KernFehler, match="Wächter nicht geprüft"):
            w.weitergabe_pruefen(pfade, "plan_pruefung", root=str(tmp_path))


def test_einzelpapier_paar_ausfall_nennt_kandidatenpfad(tmp_path, monkeypatch):
    """#6065: Paar-Ausfall nennt den Kandidaten (Saat Sicherungszweig)."""
    haupt = schreibe(tmp_path, VORHABEN, HAUPT, haupt_text("✅"))
    kandidat = schreibe(tmp_path, VORHABEN, WELLE, welle_text("✅"))
    kandidat.write_bytes(b"\xff")
    monkeypatch.setattr(w, "_plan_menge", lambda root: [str(haupt), str(kandidat)])
    ergebnis, zeilen = w.docwacht_tor([str(haupt)], "plan_pruefung", root=str(tmp_path))
    assert ergebnis == "nicht_geprueft"
    ausfaelle = [z for z in zeilen if "Wächter nicht geprüft" in z]
    assert len(ausfaelle) == 1
    assert os.path.realpath(kandidat) in ausfaelle[0]
    assert "UnicodeDecodeError" in ausfaelle[0]


@pytest.mark.parametrize("station", ["papier", "paar", "kandidat", "regel"])
@pytest.mark.parametrize("umgekehrt", [False, True])
@pytest.mark.parametrize("fund_regel", ["R4", "R9"])
def test_absturz_verliert_keinen_harten_fund(tmp_path, monkeypatch, capsys,
                                           station, umgekehrt, fund_regel):
    """#6065 Runde 9: Regeln/Papiere/Paare unabhaengig; Fund gewinnt vor Absturz."""
    import vortest_hook
    text = haupt_text()
    if fund_regel == "R4":
        text = text.replace("## Hans-Übersicht", "## Vision-Anker", 1)
    else:
        text = text.replace("| notwendigkeit |", "| unbekannt |")
    a = schreibe(tmp_path, VORHABEN, "BAUPLAN_A.md", text)
    b, wl = paar(tmp_path, VORHABEN)
    def kaputt(*args, **kwargs):
        raise IndexError("Probe Absturz " + station)
    if station == "regel":
        monkeypatch.setattr(w, "_r6", kaputt)
    elif station == "paar":
        monkeypatch.setattr(w, "pruefe_paar", kaputt)
    else:
        echt = w._lies
        def lesen(p):
            if os.path.realpath(p) == os.path.realpath(b if station == "papier" else wl):
                return kaputt()
            return echt(p)
        monkeypatch.setattr(w, "_lies", lesen)
    monkeypatch.setattr(w, "_plan_menge", lambda root: [str(wl)])
    pfade = [str(a), str(b)]
    if umgekehrt:
        pfade.reverse()
    ergebnis, zeilen = w.docwacht_tor(pfade, "abschluss", root=str(tmp_path))
    assert ergebnis == "halt"
    assert any(" " + fund_regel + " " in z for z in zeilen)
    assert any("Probe Absturz " + station in z for z in zeilen)
    assert "Traceback" in capsys.readouterr().err
    for baum in (None, tmp_path):
        with monkeypatch.context() as m:
            m.setattr(sys, "path", list(sys.path))  # Kind-Code fuegt seinen Import-Pfad ein (H4).
            m.setattr(sys, "argv", ["docwacht", *pfade])
            with pytest.raises(SystemExit) as ende:
                exec(compile(vortest_hook._docwacht_abschnitt(baum), "<docwacht-kind>", "exec"), {})
        assert ende.value.code == 2
    # Ohne Sammelauftrag bleibt pruefe_plan fuer andere Aufrufer unveraendert.
    if station == "regel":
        with pytest.raises(IndexError, match="Probe Absturz"):
            w.pruefe_plan(text, str(a))


@pytest.mark.parametrize("pruefer", ["docwacht", "papier", "akten", "schutz", "sammlung",
                                     "papier-aussen", "kernanker-aussen", "gate-main-aussen",
                                     "akten-aussen", "schutz-aussen"])
@pytest.mark.parametrize("fehlerart", ["KernFehler", "AktenFehler", "OSError", "UnicodeError",
                                       "ImportError", "WurzelFehler", "FileNotFoundError", "IndexError"])
def test_benannter_ausfall_ohne_traceback(tmp_path, monkeypatch, capsys, pruefer, fehlerart):
    """#6065 Runde 14: benannte Ausfaelle leise diagnostizieren, unerwartete mit Stack.

    Naechster Test: test_formfund_neben_unlesbarem_plan prueft Urteil/Zeilen,
    aber nicht die Unterscheidung des stderr-Vertrags an allen Pruefergrenzen.
    """
    import argparse
    import befunde
    import befunde_schutz
    import papier_check
    from pruef_sammlung import PruefSammlung

    klasse = {"KernFehler": w.KernFehler, "AktenFehler": befunde.AktenFehler,
              "OSError": OSError, "FileNotFoundError": FileNotFoundError,
              "UnicodeError": UnicodeError,
              "ImportError": ImportError, "WurzelFehler": _ort_wurzeln.WurzelFehler,
              "IndexError": IndexError}[fehlerart]

    def kaputt(*args, **kwargs):
        raise klasse("Probe benannter Ausfall")

    if pruefer in ("papier-aussen", "kernanker-aussen", "gate-main-aussen"):
        monkeypatch.setattr(papier_check, "_main", kaputt)
        modus = {"papier-aussen": "--gate", "kernanker-aussen": "--kernanker",
                 "gate-main-aussen": "--gate-main"}[pruefer]
        assert papier_check.main([modus]) == (1 if modus == "--gate-main" else 3)
    elif pruefer == "akten-aussen":
        monkeypatch.setattr(befunde, "_cmd_check", kaputt)
        assert befunde.cmd_check(argparse.Namespace(max_hinweise=10)) == 3
    elif pruefer == "schutz-aussen":
        monkeypatch.setattr(befunde_schutz, "_lauf", kaputt)
        assert befunde_schutz.lauf([], ohne_tests=True) == 3
    elif pruefer == "docwacht":
        plan = schreibe(tmp_path, VORHABEN, HAUPT, haupt_text("✅"))
        monkeypatch.setattr(w, "_lies", kaputt)
        urteil, zeilen = w.docwacht_tor([str(plan)], "plan_pruefung", root=str(tmp_path))
        assert urteil == "nicht_geprueft"
        assert any("Probe benannter Ausfall" in z for z in zeilen)
    elif pruefer == "papier":
        (tmp_path / "AGENTS.md").write_text("## Probe\n", encoding="utf-8")
        papier = tmp_path / "Probe.md"
        papier.write_text("Probe\n", encoding="utf-8")
        monkeypatch.setattr(papier_check, "WORKSPACE_ROOT", str(tmp_path))
        monkeypatch.setattr(papier_check, "kernanker_dateien", lambda root: [str(papier)])
        monkeypatch.setattr(papier_check, "check_kernanker", kaputt)
        assert papier_check.main(["--kernanker"]) == 3
    elif pruefer == "akten":
        monkeypatch.setattr(befunde, "pruefe_ausfaelle", kaputt)
        monkeypatch.setattr(befunde, "pruefe_fehlerbilder", lambda *a, **k: None)
        monkeypatch.setattr(befunde, "pruefe_graph", lambda *a, **k: None)
        monkeypatch.setattr(befunde, "marker_fehler", lambda *a, **k: [])
        assert befunde.cmd_check(argparse.Namespace(max_hinweise=10)) == 3
    elif pruefer == "schutz":
        monkeypatch.setattr(befunde_schutz, "_ausgabe", kaputt)
        assert befunde_schutz.lauf([befunde_schutz.BEFUND_PRAEFIX + "Probe.md"],
                                  check_fn=lambda: 0, ohne_tests=True) == 3
    else:
        sammlung = PruefSammlung()
        try:
            kaputt()
        except Exception as exc:
            zeile = sammlung.ausfall("Probe-Ort", exc)
        assert sammlung.code() == 3
        assert zeile in sammlung.ausfaelle and "Probe benannter Ausfall" in zeile
    aus = capsys.readouterr()
    if pruefer == "papier":
        assert "Probe benannter Ausfall" in aus.out
    if pruefer in ("akten", "schutz") or pruefer.endswith("-aussen"):
        assert "Probe benannter Ausfall" in aus.err
        assert fehlerart + ": Probe benannter Ausfall" in aus.err
        if pruefer.endswith("-aussen") and fehlerart != "IndexError":
            assert aus.err.count(fehlerart + ": Probe benannter Ausfall") == 1
    assert ("Traceback" in aus.err) is (fehlerart == "IndexError")


def test_r8_sammelzeile_echte_schwester_welle_kein_alarm(tmp_path):
    """Zusatz-Link auf vorhandene Welle desselben Hauptplans: Sammelzeile, kein R8 (D1)."""
    liste = _r8_sammelzeile(tmp_path, "BAUPLAN_Probe_W2.md", "BAUPLAN_Probe_W2.md", welle_text("📋"))
    assert not any(b["regel"] == "R8" for b in liste), liste
