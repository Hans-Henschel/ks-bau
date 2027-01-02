#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beispiel-Tests SYS-SCHLANK-01 L6: Auftrags-Prüfung (Punkt 19) auf Weg schlank.

Bauplan: <Vorhaben>/bau-system/817-sys-schlank-01/BAUPLAN_SYS-SCHLANK-01_L6.md — Beispiele 1-5
(„Beispiele zur Abnahme“) und Zusatzfälle Z1-Z8; Fixture nach Etappe E4.

Geschrieben VOR dem Bau vom Test-Schreiber (nicht der Bauer). Gegen den Code vor
L6 sind Beispiel 3, Z1, Z5, Z6 und Z7 grün (heutiges Verhalten, das bleiben
muss); die übrigen rot, weil das Verhalten fehlt.

Fixture (E4): echtes Git in tmp_path (Zweig `main` mit Basis-Commit,
`refs/remotes/origin/main` per update-ref, Zweig `ticket/1-x` mit Ticket-Commit);
Tmp-`main_root` mit `selbstlauf.json` (die Sperrtafel-Datei entfiel mit
W-ABBAU-11); der Ticket-Ordner liegt unter einem Tmp-Dach, auf das
`set_schalter.TICKET_DACH` per monkeypatch zeigt. Die Weg-Erkennung liest den
Wert beim Aufruf (`set_schalter._ist_ticket_ordner`).

Beispiel 5 läuft über den Befehl `self-check` (Parser, `cmd_self_check`) im
Prozess: `brief_preflight.main()` mit per monkeypatch gesetztem `sys.argv` (V1;
ein Kindprozess sähe den monkeypatch des Ticket-Dachs nicht).

W-ABBAU-12-Entwurf: Unbekannt-Faelle bleiben auf main statt ticket/1-x,
damit POSIX dort keine Ticket-Kennung erkennt. Kein Erfolgs-Mock.
"""
import json
import os
import subprocess
import sys

import pytest

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO, "scripts"))

import brief_preflight as bp  # noqa: E402
import gate_vorflug as gv  # noqa: E402
import set_schalter  # noqa: E402
import utils as utils_mod  # noqa: E402

import test_brief_preflight as tbp  # noqa: E402  (Auftrags-Text, Lock-Fixture)
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Fixture baut echtes Git in tmp_path (Zweige, origin/main per update-ref, Ticket-Commit), weil die Auftrags-Pruefung den echten Git-Stand des Ticket-Ordners liest; eine Attrappe prueft das nicht",
    zustaendig="SYS-SCHLANK-01",
)

WELLE = "T-9"
SET = "ticket-9001"
PLAN_A = _REL_VORHABEN + "/bauplaene/BAUPLAN_L6PROBE.md"
PLAN_B = _REL_VORHABEN + "/bauplaene/BAUPLAN_L6ANDERS.md"
B_A = ["1. **Gegeben** ein Ticket, **wenn** der Auftrag geprüft wird, **dann** grün.",
       "2. **Gegeben** ein Plan, **wenn** er fehlt, **dann** Stopp."]
B_B = ["1. **Gegeben** ein anderer Plan, **wenn** Birne, **dann** C.",
       "2. **Gegeben** D, **wenn** E, **dann** F."]
ENTFAELLT = "Beispiele: entfällt, weil Selbsttest ohne Plan"

# Kurzfelder + Ziel-Abnahme (Bauplan-Wächter #20 hält sonst bei Claim-Eintrag).
_KURZ = ("**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
         "**Zuletzt geändert:** 2026-10-29: Probe.\n\n"
         "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n")


# --- Fixture-Helfer -----------------------------------------------------------

def _git(cwd, *args):
    """git nie interaktiv (conftest setzt die Umgebung), mit Zeitgrenze (H6)."""
    return subprocess.run(
        ["git", "-c", "user.name=L6 Test", "-c", "user.email=l6@test.invalid",
         "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
        cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
        stdin=subprocess.DEVNULL, timeout=60, check=True)


def _schreibe(ordner, rel, text):
    pfad = os.path.join(str(ordner), rel)
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "wb") as fh:
        fh.write(text.encode("utf-8") if isinstance(text, str) else text)
    return pfad


def _plan(titel, beispiele):
    """Plan-Text mit EINEM gültig abgenommenen Block; Rückgabe (text, ziffer)."""
    kopf = ("# %s\n\n" % titel + _KURZ + "### Beispiele zur Abnahme\n\n"
            + "\n".join(beispiele) + "\n")
    ziffer = gv.beispiel_bloecke(kopf, ".")[0]["abnahme_ziffer"]
    text = (kopf + "**Abnahme:** Hans 2026-10-29 · ja · Prüfziffer %s\n\n"
            "## Naechster Abschnitt\n" % ziffer)
    bloecke = gv.beispiel_bloecke(text, ".")
    assert [gv.beispiel_block_klassifizieren(b) for b in bloecke] == ["gueltig"], bloecke
    return text, ziffer


def _repo(ordner, *, origin=True, main_plaene=(), ticket_plaene=(), ticket_zweig=True):
    """Echtes Git: Basis-Commit auf main (optional mit Plänen), origin/main-Ref,
    optional Zweig ticket/1-x mit einem Ticket-Commit (optional mit Plänen)."""
    os.makedirs(str(ordner))
    _git(ordner, "init", "-q", "-b", "main")
    _schreibe(ordner, "README.md", "basis\n")
    for rel, text in main_plaene:
        _schreibe(ordner, rel, text)
    _git(ordner, "add", "-A")
    _git(ordner, "commit", "-q", "-m", "basis")
    if origin:
        _git(ordner, "update-ref", "refs/remotes/origin/main", "HEAD")
    if ticket_zweig:
        _git(ordner, "checkout", "-q", "-b", "ticket/1-x")
    _schreibe(ordner, "arbeit.txt", "ticket\n")
    for rel, text in ticket_plaene:
        _schreibe(ordner, rel, text)
    _git(ordner, "add", "-A")
    _git(ordner, "commit", "-q", "-m", "ticket")
    return str(ordner).replace("\\", "/")


@pytest.fixture
def welt(tmp_path, monkeypatch):
    """Tmp-Dach für Ticket-Ordner, Tmp-main_root mit
    selbstlauf.json (ohne Block `weg`)."""
    for name in ("KS_TAFEL_ROOT", "KS_MAIN_ROOT", "MAIN_ROOT"):
        monkeypatch.delenv(name, raising=False)
    dach = tmp_path / "dach.worktrees"
    dach.mkdir()
    monkeypatch.setattr(set_schalter, "TICKET_DACH",
                        str(dach).replace("\\", "/").lower().rstrip("/") + "/")
    main_root = tmp_path / "main"
    main_root.mkdir()
    main_root = str(main_root).replace("\\", "/")
    with open(os.path.join(main_root, "selbstlauf.json"), "w", encoding="utf-8") as fh:
        json.dump({"standard": "aus", "sets": {}}, fh)
    return {"tmp": tmp_path, "dach": dach, "main": main_root,
            "ticket": dach / "1", "alt": tmp_path / "Bau_System_set-r-6"}


def _sc(repo, main_root, brief, *, lese_lauf=False, plan_papiere=None):
    """Öffentliche Schnittstelle self_check; plan_papiere nur, wenn genannt."""
    kw = {"lese_lauf": lese_lauf}
    if plan_papiere is not None:
        kw["plan_papiere"] = plan_papiere
    try:
        return bp.self_check(brief, WELLE, SET, repo, main_root, utils_mod, None, "", **kw)
    except TypeError as exc:
        if "plan_papiere" in str(exc):
            pytest.fail("self_check kennt den Parameter plan_papiere nicht "
                        "(Verhalten fehlt, E3): %s" % exc)
        raise


def _r19(rows):
    return next(r for r in rows if r[0] == 19)


def _brief(block=None, entfaellt=None):
    return tbp._p19_brief_text(block_zeilen=block, entfaellt=entfaellt)


# --- Beispiele zur Abnahme (Bauplan L6) ---------------------------------------

def test_beispiel_1_ticket_weg_block_im_commit_gruen(welt):
    text, ziffer = _plan("BAUPLAN_L6PROBE", B_A)
    repo = _repo(welt["ticket"], ticket_plaene=[(PLAN_A, text)])
    rc, rows = _sc(repo, welt["main"], _brief(block=B_A))
    r = _r19(rows)
    assert r[1] == bp._SC_GREEN, r
    assert "schlank" in r[3] and "Ticket-Ordner" in r[3], r[3]
    assert "BAUPLAN_L6PROBE.md" in r[3] and ziffer in r[3], r[3]
    assert rc == 0, [x for x in rows if x[1].startswith("🔴")]


def test_beispiel_2_ticket_weg_entfaellt_bedingt(welt):
    text, _z = _plan("BAUPLAN_L6PROBE", B_A)
    repo = _repo(welt["ticket"], ticket_plaene=[(PLAN_A, text)])
    rc, rows = _sc(repo, welt["main"], _brief(entfaellt=ENTFAELLT))
    r = _r19(rows)
    assert r[1] == bp._SC_BEDINGT, r
    assert "Weg schlank" in r[3] and "Ticket-Ordner" in r[3], r[3]
    assert "Commits des Tickets" in r[3], r[3]
    assert rc == 0, [x for x in rows if x[1].startswith("🔴")]


def test_beispiel_3_alter_weg_ohne_claim_block_wie_bisher(welt):
    text, _z = _plan("BAUPLAN_L6PROBE", B_A)
    repo = _repo(welt["alt"], ticket_plaene=[(PLAN_A, text)], ticket_zweig=False)
    assert set_schalter.ticket_kennung_aus_cwd(repo) is None
    for brief in (_brief(block=B_A), _brief(entfaellt=ENTFAELLT)):
        rc, rows = _sc(repo, welt["main"], brief)
        r = _r19(rows)
        assert r[1] == bp._SC_BLOCK, r
        assert "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(repo) in r[3], r[3]
        assert "kein Lock-Entry" not in r[3] and "gilt 'alt'" not in r[3], r[3]
        assert rc == 2, rc


def test_beispiel_4_ticket_weg_plan_papiere_nicht_bestimmbar_block(welt):
    text, _z = _plan("BAUPLAN_L6PROBE", B_A)
    repo = _repo(welt["ticket"], origin=False, ticket_plaene=[(PLAN_A, text)])
    for brief in (_brief(block=B_A), _brief(entfaellt=ENTFAELLT)):
        rc, rows = _sc(repo, welt["main"], brief)
        r = _r19(rows)
        assert r[1] == bp._SC_BLOCK, r
        assert "kein Lock-Entry" not in r[3], r[3]
        assert "Ticket" in r[3] and "nicht bestimmbar" in r[3], r[3]
        assert "origin/main" in r[3], r[3]
        assert rc == 2, rc


def test_beispiel_5_plan_papier_option_fuer_unberuehrten_plan(welt, monkeypatch, capsys):
    text, ziffer = _plan("BAUPLAN_L6PROBE", B_A)
    repo = _repo(welt["ticket"], main_plaene=[(PLAN_A, text)])
    brief_datei = _schreibe(welt["tmp"], "brief.md", _brief(block=B_A))

    def befehl(*zusatz):
        monkeypatch.setattr(sys, "argv", [
            "brief_preflight.py", "self-check", "--welle-id", WELLE, "--set-id", SET,
            "--brief-file", brief_datei, "--repo-root", repo,
            "--main-root", welt["main"], *zusatz])
        try:
            rc = bp.main()
        except SystemExit as exc:
            pytest.fail("self-check kennt --plan-papier nicht (Verhalten fehlt, E3): "
                        "SystemExit %s · %s" % (exc.code, capsys.readouterr().err))
        return rc, capsys.readouterr().out

    rc, out = befehl("--plan-papier", PLAN_A)
    zeile = next((z for z in out.splitlines() if z.startswith("  #19 ")), out)
    assert "  #19 [🟢]" in out, out
    assert "BAUPLAN_L6PROBE.md" in zeile and ziffer in zeile, zeile
    assert rc == 0, out

    rc, out = befehl()
    zeile = next((z for z in out.splitlines() if z.startswith("  #19 ")), out)
    assert "  #19 [🔴 BLOCK]" in out, out
    assert "kein maßgeblicher Block" in zeile, zeile
    assert "--plan-papier" in zeile, zeile
    assert rc == 2, out


# --- Zusatzfälle Z1-Z8 (Code-Tests, nicht von Hans abzunehmen) ----------------

def test_z2_plan_papier_nur_auf_weg_schlank_ohne_claim(welt):
    text, _z = _plan("BAUPLAN_L6PROBE", B_A)
    # (a) unbekannter Arbeitsort ohne Claim-Eintrag
    repo_alt = _repo(welt["alt"], ticket_plaene=[(PLAN_A, text)], ticket_zweig=False)
    assert set_schalter.ticket_kennung_aus_cwd(repo_alt) is None
    rc, rows = _sc(repo_alt, welt["main"], _brief(block=B_A), plan_papiere=[PLAN_A])
    r = _r19(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(repo_alt) in r[3], r
    assert "kein Lock-Entry" not in r[3], r
    assert rc == 2, rc
    # (b) Ticket-Weg MIT Claim-Eintrag entfaellt: W-ABBAU-3 (E6) liest keine
    # Sperrtafel mehr, ein Claim-Eintrag kommt nicht an.


@pytest.mark.parametrize("fall", ["kein_bauplan", "ausserhalb", "fehlt", "nicht_lesbar"])
def test_z3_plan_papier_pfad_falsch_laut(welt, fall):
    text, _z = _plan("BAUPLAN_L6PROBE", B_A)
    repo = _repo(welt["ticket"], ticket_plaene=[(PLAN_A, text)])  # ohne Option grün
    if fall == "kein_bauplan":
        _schreibe(repo, "docs/notiz.md", "# Notiz\n")
        pfad, name, marker, exit_soll = "docs/notiz.md", "notiz.md", bp._SC_BLOCK, 2
    elif fall == "ausserhalb":
        pfad = _schreibe(welt["tmp"], "fremd/BAUPLAN_FREMD.md", text).replace("\\", "/")
        name, marker, exit_soll = "BAUPLAN_FREMD.md", bp._SC_BLOCK, 2
    elif fall == "fehlt":
        pfad, name, marker, exit_soll = ("docs/BAUPLAN_FEHLT.md", "BAUPLAN_FEHLT.md",
                                         bp._SC_BLOCK, 2)
    else:
        _schreibe(repo, "docs/BAUPLAN_KAPUTT.md", b"# Plan\n\xff\xfe kein utf-8\n")
        pfad, name, marker, exit_soll = ("docs/BAUPLAN_KAPUTT.md", "BAUPLAN_KAPUTT.md",
                                         bp._SC_IO, 3)
    rc, rows = _sc(repo, welt["main"], _brief(block=B_A), plan_papiere=[pfad])
    r = _r19(rows)
    assert r[1] == marker, r
    assert name in r[3], r[3]
    assert rc == exit_soll, rc


def test_z4_ticket_weg_geaenderte_beispiel_zeile_block(welt):
    text, _z = _plan("BAUPLAN_L6PROBE", B_A)
    repo = _repo(welt["ticket"], ticket_plaene=[(PLAN_A, text)])
    geaendert = [B_A[0].replace("grün", "gelb"), B_A[1]]
    rc, rows = _sc(repo, welt["main"], _brief(block=geaendert))
    r = _r19(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert "kein Lock-Entry" not in r[3], r[3]
    assert "kein maßgeblicher Block" in r[3], r[3]
    assert rc == 2, rc


def test_z5_lese_lauf_ticket_weg_bedingt_unveraendert(welt):
    repo = _repo(welt["ticket"])
    rc, rows = _sc(repo, welt["main"], _brief(), lese_lauf=True)
    r = _r19(rows)
    assert r[1] == bp._SC_BEDINGT, r
    assert "Lese-Lauf ohne Anmeldung" in r[3], r[3]
    assert rc == 0, [x for x in rows if x[1].startswith("🔴")]


def test_z6_set_kennung_allein_macht_keinen_ticket_weg(welt):
    with open(os.path.join(welt["main"], "selbstlauf.json"), "w", encoding="utf-8") as fh:
        json.dump({"standard": "aus", "sets": {},
                   "weg": {"sets": {SET: {"stellung": "schlank"}}}}, fh)
    text, _z = _plan("BAUPLAN_L6PROBE", B_A)
    repo = _repo(welt["alt"], ticket_plaene=[(PLAN_A, text)], ticket_zweig=False)
    assert set_schalter.ticket_kennung_aus_cwd(repo) is None
    for brief in (_brief(block=B_A), _brief(entfaellt=ENTFAELLT)):
        rc, rows = _sc(repo, welt["main"], brief)
        r = _r19(rows)
        assert r[1] == bp._SC_BLOCK, r
        assert "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(repo) in r[3], r
        assert "kein Lock-Entry" not in r[3], r
        assert rc == 2, rc


def test_z8_ticket_ohne_bauplan_im_verlauf(welt):
    repo = _repo(welt["ticket"])
    # (a) mit „entfällt“ → bedingt mit Hinweis
    rc, rows = _sc(repo, welt["main"], _brief(entfaellt=ENTFAELLT))
    r = _r19(rows)
    assert r[1] == bp._SC_BEDINGT, r
    assert "kein Bauplan in den Commits des Tickets" in r[3], r[3]
    assert rc == 0, [x for x in rows if x[1].startswith("🔴")]
    # (b) ohne „entfällt“ und ohne Block → Beispiel-Block fehlt
    rc, rows = _sc(repo, welt["main"], _brief())
    r = _r19(rows)
    assert r[1] == bp._SC_BLOCK, r
    assert "Beispiel-Block fehlt" in r[3], r[3]
    assert rc == 2, rc
