"""Abnahmetests SYS-ZIELFADEN-01 W1 — Ziel-Karte + Zuordnung als Pflicht-Blöcke.

Was geschützt wird (Bauplan BAUPLAN_SYS-ZIELFADEN-01 W1, Beispiele 1-5 + H1/H3/H12):
  * Skelett (`gate_vorflug skelett`) liefert die Ziel-Karte (Konzept + Bauplan) und
    die Zuordnung Kernziel → Welle (nur Bauplan), in der Reihenfolge
    Hans-Übersicht → Ziel-Karte → Zuordnung → Vision-Anker.
  * Pfad des frueheren Anmelde-Skripts (`_doc_form_tor`) und Bau-Pfad
    (`welle_claim_preflight.check_bauplan` 5d / `check_vision_anker` 5g) blocken
    ein NEUES Plan-Doc ohne Ziel-Karte und lassen es mit Ziel-Karte durch.
  * Altbestand (H1): ein Doc, das auf `main` schon liegt, läuft ohne Ziel-Karte
    durch wie heute.
  * Bauplan ohne Zuordnung blockt, Konzept nicht; Stufe-klein-Zeile reicht (H3);
    fehlende Versuchsobjekt-Zeile blockt (H12).
  * Fail-closed: ist main nicht befragbar, gilt das Doc als neu — mit lauter Warnung.

Die Fixture-Docs liegen in einem echten Wegwerf-Git-Repo mit Zweig `main`.
"""
import importlib
import io
import os
import subprocess
import sys

import pytest
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Altbestand-Faelle fragen ein echtes Git-Wegwerf-Repo mit `main`, ob ein Plan-Doc dort schon liegt; git ist Pruefgegenstand",
    zustaendig="SYS-ZIELFADEN-01",
)

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
for _p in (_SCRIPTS, _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

gate_vorflug = importlib.import_module("gate_vorflug")
vision_anker_status = importlib.import_module("hygiene_checks").vision_anker_status


# ---------------------------------------------------------------------------
# Fixture-Texte
# ---------------------------------------------------------------------------

_ANKER = ("## Vision-Anker\n\nIn einem Satz: Test.\n\n1. Schritt eins\n"
          "2. Schritt zwei\n\n**Visuelle Karte:**\n```\nA → B → C\n```\n")
_HANS = "## Hans-Übersicht\n\nWas die Initiative tut: Test.\n\n"
_ZIEL_KARTE = ("## Ziel-Karte\n\n| Feld | Inhalt |\n|---|---|\n"
               "| **Wer tut danach was anders** | Hans liest eine Zahl ab |\n"
               "| **Woran gemessen (eine Messgröße)** | stiller Wegfall |\n"
               "| **Ausgangswert** | 4 |\n| **Prüftermin** | 2026-12-15 |\n"
               "| **Versuchsobjekt** | keins |\n"
               "| **Kernziele** | Z1 unten |\n\n- **Z1 — Test:** *„Test.\"*\n\n")
_ZUORDNUNG = ("## Zuordnung Kernziel → Welle\n\n| Kernziel | Welle(n) | Wie |\n"
              "|---|---|---|\n| **Z1** Test | W1 | trägt |\n\n")
_STUFE_KLEIN = "## Ziel-Karte\n\nentfällt, Stufe klein, weil Einzel-Welle.\n\n"

BAUPLAN_OHNE_ZK = "# BAUPLAN — T\n\n" + _HANS + _ANKER
BAUPLAN_MIT_ZK = "# BAUPLAN — T\n\n" + _HANS + _ZIEL_KARTE + _ZUORDNUNG + _ANKER
BAUPLAN_OHNE_ZUORDNUNG = "# BAUPLAN — T\n\n" + _HANS + _ZIEL_KARTE + _ANKER
BAUPLAN_STUFE_KLEIN = "# BAUPLAN — T\n\n" + _HANS + _STUFE_KLEIN + _ANKER
BAUPLAN_OHNE_VERSUCHSOBJEKT = ("# BAUPLAN — T\n\n" + _HANS
                               + _ZIEL_KARTE.replace("| **Versuchsobjekt** | keins |\n", "")
                               + _ZUORDNUNG + _ANKER)
KONZEPT_OHNE_ZK = "# KONZEPT — T\n\n" + _ANKER + "\n## Problem\nx\n"
KONZEPT_MIT_ZK = "# KONZEPT — T\n\n" + _ZIEL_KARTE + _ANKER + "\n## Problem\nx\n"


def _wellenkurzform(haupt="BAUPLAN_Haupt.md"):
    return (f"# BAUPLAN — Welle\n\n**Stand:** 2026-10-05 · **Hauptplan:** [H]({haupt})\n\n"
            + _HANS + "## Ziel-Karte\n\n"
            + f"**Verweis:** [Ziel-Karte]({haupt}#ziel-karte) · **Kernziele:** Z1 · **Versuchsobjekt:** keins\n\n"
            + "## Vision-Anker\n\n"
            + f"**Verweis:** [Vision]({haupt}#vision-anker) · Die Welle stellt den Hinweis bereit.\n")


# W-ABBAU-6: "ohne_zuordnung" entfaellt (die Zuordnung ist keine Pflicht des Hauptplans mehr).
@pytest.mark.parametrize("defekt", ["fehlt", "ohne_vision", "cycle", "self"])
def test_r2_ungueltiger_hauptplan_hat_keine_ausnahme(tmp_path, defekt):
    p = tmp_path / "BAUPLAN_Welle.md"
    h = tmp_path / "BAUPLAN_Haupt.md"
    text = _wellenkurzform()
    haupt = BAUPLAN_MIT_ZK
    if defekt == "ohne_vision":
        haupt = haupt.replace(_ANKER, "")
    if defekt == "cycle":
        haupt = _wellenkurzform("BAUPLAN_Welle.md")
    if defekt == "self":
        text = _wellenkurzform("BAUPLAN_Welle.md")
    if defekt != "fehlt":
        h.write_text(haupt, encoding="utf-8")
    p.write_text(text, encoding="utf-8")
    assert gate_vorflug.wellen_hauptplan(text, str(p)) is None
    assert gate_vorflug.zielfaden_defekte("bauplan", text, pfad=str(p))
    assert vision_anker_status(text, pfad=str(p))


@pytest.mark.parametrize("entfernen", [" · **Versuchsobjekt:** keins", " · **Kernziele:** Z1"])
def test_r2_versuchsobjekt_und_ids_bleiben_pflicht(tmp_path, entfernen):
    p = tmp_path / "BAUPLAN_Welle.md"
    (tmp_path / "BAUPLAN_Haupt.md").write_text(BAUPLAN_MIT_ZK, encoding="utf-8")
    assert gate_vorflug.zielfaden_defekte("bauplan", _wellenkurzform().replace(entfernen, ""), pfad=str(p))


@pytest.mark.parametrize("alt,neu", [("**Kernziele:** Z1", "**Kernziele:** Z99"),
                                    ("**Versuchsobjekt:** keins", "**Versuchsobjekt:** SYS-ANDERS-01")])
def test_bf3_kurzform_fremde_ids_versuchsobjekt_bleiben_rot(tmp_path, alt, neu):
    p = tmp_path / "BAUPLAN_Welle.md"
    (tmp_path / "BAUPLAN_Haupt.md").write_text(BAUPLAN_MIT_ZK, encoding="utf-8")
    assert gate_vorflug.zielfaden_defekte("bauplan", _wellenkurzform().replace(alt, neu), pfad=str(p))


def test_bf3_kurzform_ohne_dokumentort_bleibt_streng():
    assert gate_vorflug.zielfaden_defekte("bauplan", _wellenkurzform())
    assert vision_anker_status(_wellenkurzform())


# ---------------------------------------------------------------------------
# Wegwerf-Repo mit `main`
# ---------------------------------------------------------------------------

def _g(cwd, *args):
    return subprocess.run(["git"] + list(args), cwd=cwd, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def _schreibe(wurzel, rel, text):
    p = os.path.join(str(wurzel), rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


@pytest.fixture
def repo(tmp_path):
    """Git-Repo mit Zweig `main`; ein Bestands-Bauplan + -Konzept OHNE Ziel-Karte
    (Vorhaben- und Bau-Ablage) liegen committet auf main."""
    wurzel = tmp_path / "repo"
    wurzel.mkdir()
    r = _g(str(wurzel), "init", "-q", "-b", "main")
    assert r.returncode == 0, r.stderr
    _g(str(wurzel), "config", "user.email", "t@t")
    _g(str(wurzel), "config", "user.name", "t")
    for rel, text in (
            (f"{_REL_VORHABEN}/bauplaene/BAUPLAN_SYS-BESTAND-01.md", BAUPLAN_OHNE_ZK),
            (f"{_REL_VORHABEN}/konzepte/KONZEPT_SYS-BESTAND-01.md", KONZEPT_OHNE_ZK),
            ("plan/bauplaene/BAUPLAN_Bestand.md", BAUPLAN_OHNE_ZK),
            ("plan/konzepte/KONZEPT_Bestand.md", KONZEPT_OHNE_ZK)):
        _schreibe(wurzel, rel, text)
    _g(str(wurzel), "add", "-A")
    r = _g(str(wurzel), "commit", "-q", "-m", "bestand")
    assert r.returncode == 0, r.stdout + r.stderr
    return wurzel


# ---------------------------------------------------------------------------
# Skelett (Beispiel 1)
# ---------------------------------------------------------------------------

def test_skelett_bauplan_traegt_beide_bloecke_in_reihenfolge(tmp_path):
    ziel = tmp_path / "BAUPLAN_SKEL.md"
    rc, msg = gate_vorflug.write_skelett("bauplan", str(ziel), _ROOT)
    assert rc == 0, msg
    text = ziel.read_text(encoding="utf-8")
    # Rückbau (Reha E2b): Hauptplan in alter Form — Hans-Übersicht vor Ziel-Karte
    # (die Reihenfolge der Blöcke bleibt), keine Zuordnung (D5).
    pos = [text.index(m) for m in ("\n## Hans-Übersicht", "\n## Ziel-Karte",
                                   "\n## Vision-Anker")]
    assert pos == sorted(pos), pos
    assert "\n## Zuordnung Kernziel" not in text
    assert "| **Versuchsobjekt** |" in text
    assert "Die Messgröße folgt dem Ziel, nicht der Messbarkeit" in text
    assert "Messweg fehlt" in text
    for stufe in ("klein", "mittel", "groß"):
        assert stufe in text
    for feld in ("Wer tut danach was anders", "Woran gemessen", "Ausgangswert",
                 "Prüftermin", "Kernziele"):
        assert f"| **{feld}" in text
    # Blöcke sind da; nur der Versuchsobjekt-Platzhalter ist noch auszufüllen.
    assert gate_vorflug.zielfaden_defekte("bauplan", text) == [
        gate_vorflug.ZIELFADEN_VERSUCHSOBJEKT_NAME]


def test_skelett_konzept_wird_abgelehnt(tmp_path):
    # Ersetzt test_skelett_konzept_traegt_ziel_karte_ohne_zuordnung (abgemeldet per Commit-Zeile Test-entfernt).
    # W4 E1: ein neues Konzept entsteht nicht mehr (Exit 2, keine Datei); die Ziel-Karte
    # eines Bestands-Konzepts prueft weiter doc_form_pflicht_defekte/zielfaden_defekte.
    ziel = tmp_path / "KONZEPT_SKEL.md"
    rc, msg = gate_vorflug.write_skelett("konzept", str(ziel), _ROOT)
    assert rc == 2, msg
    assert not ziel.exists()


def test_skelett_hinweis_im_kommentar_ist_keine_stufe_klein_zeile(tmp_path):
    # Der Schreib-Hinweis nennt „entfällt (Stufe klein)" — im HTML-Kommentar darf
    # er das Tor nicht öffnen.
    ziel = tmp_path / "BAUPLAN_SKEL2.md"
    gate_vorflug.write_skelett("bauplan", str(ziel), _ROOT)
    text = ziel.read_text(encoding="utf-8").replace(
        "| **Versuchsobjekt** | <Initiative-ID> \\| keins |\n", "")
    assert gate_vorflug.ZIELFADEN_VERSUCHSOBJEKT_NAME in \
        gate_vorflug.zielfaden_defekte("bauplan", text)


# ---------------------------------------------------------------------------
# Reine Prüf-Funktion
# ---------------------------------------------------------------------------

def test_defekte_bauplan_ohne_zuordnung_konzept_nicht():
    # W-ABBAU-6: die Zuordnung ist keine Pflicht mehr.
    assert gate_vorflug.zielfaden_defekte("bauplan", BAUPLAN_OHNE_ZUORDNUNG) == []
    assert gate_vorflug.zielfaden_defekte("konzept", KONZEPT_MIT_ZK) == []


def test_defekte_stufe_klein_reicht():
    assert gate_vorflug.zielfaden_defekte("bauplan", BAUPLAN_STUFE_KLEIN) == []


def test_defekte_marker_nur_im_codefence_zaehlt_nicht():
    text = "```\n" + _ZIEL_KARTE + _ZUORDNUNG + "```\n"
    assert set(gate_vorflug.zielfaden_defekte("bauplan", text)) == {"Ziel-Karte"}


def test_ist_altbestand(repo):
    alt = os.path.join(str(repo), "plan", "bauplaene", "BAUPLAN_Bestand.md")
    neu = _schreibe(repo, "plan/bauplaene/BAUPLAN_Neu.md", BAUPLAN_OHNE_ZK)
    assert gate_vorflug.ist_altbestand(alt) == (True, None)
    assert gate_vorflug.ist_altbestand(neu) == (False, None)


def test_ist_altbestand_umbenannt(repo):
    # W-ABBAU-10: Ordner-Umzug gegenüber main — umbenannt+geändert und nur umbenannt
    # bleiben Altbestand; ein wirklich neues Papier im neuen Ordner nicht.
    w = str(repo)
    assert _g(w, "checkout", "-q", "-b", "ticket/x").returncode == 0
    os.makedirs(os.path.join(w, "docs", "neu"), exist_ok=True)
    for alt, neu in (("plan/bauplaene/BAUPLAN_Bestand.md", "docs/neu/BAUPLAN_Bestand.md"),
                     ("plan/konzepte/KONZEPT_Bestand.md", "docs/neu/KONZEPT_Bestand.md")):
        r = _g(w, "mv", alt, neu)
        assert r.returncode == 0, r.stderr
    geaendert = _schreibe(repo, "docs/neu/BAUPLAN_Bestand.md",
                          BAUPLAN_OHNE_ZK + "\nAbnahme: Hans, 2026-11-05.\n")
    nur_umbenannt = os.path.join(w, "docs", "neu", "KONZEPT_Bestand.md")
    wirklich_neu = _schreibe(repo, "docs/neu/BAUPLAN_Neu.md", "# Ganz anders\n\nNeu.\n")
    _g(w, "add", "-A")
    r = _g(w, "commit", "-q", "-m", "umzug")
    assert r.returncode == 0, r.stdout + r.stderr
    assert gate_vorflug.ist_altbestand(geaendert) == (True, None)
    assert gate_vorflug.ist_altbestand(nur_umbenannt) == (True, None)
    assert gate_vorflug.ist_altbestand(wirklich_neu) == (False, None)


def test_ohne_git_fail_closed_mit_warnung(tmp_path):
    p = _schreibe(tmp_path / "kein_repo", "BAUPLAN_X.md", BAUPLAN_OHNE_ZK)
    fehlend, warnung = gate_vorflug.zielfaden_tor_defekte("bauplan", BAUPLAN_OHNE_ZK, p)
    assert fehlend == ["Ziel-Karte"]
    assert warnung and "fail-closed" in warnung


# Die Claim-Konsumenten (welle_claim_preflight 5d/5g, _doc_form_tor des frueheren Anmelde-Skripts)
# in den folgenden vier Faellen entfielen mit W-ABBAU-4D (#1004); Weichen und
# Waechter (gate_vorflug, vision_anker_status, check_18) bleiben gemessen.
@pytest.mark.parametrize("ordner", [f"{_REL_VORHABEN}/bau-system/1500-t"])
def test_r2_kurzform_echte_claim_konsumenten(tmp_path, monkeypatch, ordner):
    p = tmp_path / ordner / "BAUPLAN_Welle.md"
    p.parent.mkdir(parents=True)
    haupt = p.parent / "BAUPLAN_Haupt.md"
    haupt.write_text(BAUPLAN_MIT_ZK, encoding="utf-8")
    text = _wellenkurzform()
    p.write_text(text, encoding="utf-8")
    assert gate_vorflug.wellen_hauptplan(text, str(p))[0] == str(haupt.resolve())
    assert gate_vorflug.zielfaden_tor_defekte("bauplan", text, str(p)) == ([], None)
    assert vision_anker_status(text, pfad=str(p)) == []
    _, meldungen = importlib.import_module("hygiene_checks").check_18(
        {"PLAN_ROOT": str(tmp_path / _REL_VORHABEN)}, lambda _p: False)
    assert meldungen == []
    if ordner.startswith("docs"):
        # Der Vorhaben-Doc-Form-Konsument verlangt weiterhin beide Block-Ueberschriften.
        assert gate_vorflug.doc_form_pflicht_defekte("bauplan", text) == []


@pytest.mark.parametrize("ordner", [f"{_REL_VORHABEN}/bau-system/1500-t"])
@pytest.mark.parametrize("aenderung,erlaubt", [
    ("Das betrifft z. B. den Schritt 2. Mehr nicht.", True),
    ("Das betrifft z. B. den Schritt 2. Er bleibt. Mehr nicht.", True),
    ("", False),
    ("Das betrifft z. B. den Schritt 2. Er bleibt. Mehr nicht. Ein vierter Satz.", False),
])
def test_vision_kurzform_abkuerzung_keine_falsche_satzgrenze(tmp_path, ordner, aenderung, erlaubt):
    p = tmp_path / ordner / "BAUPLAN_Welle.md"
    p.parent.mkdir(parents=True)
    (p.parent / "BAUPLAN_Haupt.md").write_text(BAUPLAN_MIT_ZK, encoding="utf-8")
    text = _wellenkurzform().replace("Die Welle stellt den Hinweis bereit.", aenderung)
    p.write_text(text, encoding="utf-8")
    assert (vision_anker_status(text, pfad=str(p)) == []) is erlaubt
    _, befunde = importlib.import_module("hygiene_checks").check_18(
        {"PLAN_ROOT": str(tmp_path / _REL_VORHABEN)}, lambda _p: False)
    assert (befunde == []) is erlaubt


@pytest.mark.parametrize("ordner", [f"{_REL_VORHABEN}/bau-system/1500-t"])
def test_bf3_vollform_mit_gueltigem_hauptplan_beide_claim_pfade(tmp_path, monkeypatch, ordner):
    p = tmp_path / ordner / "BAUPLAN_Welle.md"
    p.parent.mkdir(parents=True)
    haupt = p.parent / "BAUPLAN_Haupt.md"
    haupt.write_text(BAUPLAN_MIT_ZK, encoding="utf-8")
    text = BAUPLAN_MIT_ZK.replace("# BAUPLAN — T\n", "# BAUPLAN — T\n\n"
                                  "**Stand:** 2026-10-05 · **Hauptplan:** [H](BAUPLAN_Haupt.md)\n")
    p.write_text(text, encoding="utf-8")
    assert gate_vorflug.wellen_hauptplan(text, str(p))[0] == str(haupt.resolve())
    # Gleicher Text, mit und ohne Pfad: keine neue Pflicht statt der Erlaubnis.
    for pfad in (None, str(p)):
        assert gate_vorflug.zielfaden_defekte("bauplan", text, pfad=pfad) == []
        assert vision_anker_status(text, pfad=pfad) == []
        assert gate_vorflug.zielfaden_defekte("bauplan", BAUPLAN_MIT_ZK, pfad=pfad) == []
        assert vision_anker_status(BAUPLAN_MIT_ZK, pfad=pfad) == []
    assert gate_vorflug.zielfaden_tor_defekte("bauplan", text, str(p)) == ([], None)


# W-ABBAU-6: "zuordnung" entfaellt (keine Pflicht mehr).
@pytest.mark.parametrize("defekt", ["versuchsobjekt", "karte", "schritte"])
@pytest.mark.parametrize("ordner", [f"{_REL_VORHABEN}/bau-system/1500-t"])
def test_bf3_defekte_vollform_wird_durch_passende_links_nicht_gruen(tmp_path, ordner, defekt):
    p = tmp_path / ordner / "BAUPLAN_Welle.md"
    p.parent.mkdir(parents=True)
    (p.parent / "BAUPLAN_Haupt.md").write_text(BAUPLAN_MIT_ZK, encoding="utf-8")
    text = BAUPLAN_MIT_ZK.replace("# BAUPLAN — T\n", "# BAUPLAN — T\n\n"
                                  "**Stand:** 2026-10-05 · **Hauptplan:** [H](BAUPLAN_Haupt.md)\n")
    # Sogar inhaltlich richtige Kurzform-Angaben duerfen Teil-Vollform nicht retten.
    text = text.replace("## Ziel-Karte\n", "## Ziel-Karte\n\n"
                        "**Verweis:** [Ziel](BAUPLAN_Haupt.md#ziel-karte) · **Kernziele:** Z1 · **Versuchsobjekt:** keins\n")
    text = text.replace("## Vision-Anker\n", "## Vision-Anker\n\n"
                        "**Verweis:** [Vision](BAUPLAN_Haupt.md#vision-anker) · Die Welle verbessert den Hinweis.\n")
    if defekt == "versuchsobjekt":
        text = text.replace("| **Versuchsobjekt** | keins |\n", "")
    elif defekt == "karte":
        text = text.replace("**Visuelle Karte:**\n```\nA → B → C\n```\n", "")
    else:
        text = text.replace("1. Schritt eins\n2. Schritt zwei\n", "")
    p.write_text(text, encoding="utf-8")
    assert gate_vorflug.wellen_hauptplan(text, str(p)) is not None
    if defekt == "versuchsobjekt":
        assert gate_vorflug.zielfaden_defekte("bauplan", text, pfad=str(p))
    else:
        assert vision_anker_status(text, pfad=str(p))


# Pfad des frueheren Anmelde-Skripts (_doc_form_tor) und Bau-Pfad (welle_claim_preflight
# 5d/5g) entfielen mit W-ABBAU-4D (#1004).


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
