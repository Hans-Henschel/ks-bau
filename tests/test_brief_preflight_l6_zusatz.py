#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zusatz-Tests SYS-SCHLANK-01 L6 nach dem Audit (Z9, Z10) — Punkt 19 auf Weg schlank.

Eigene Datei, weil `tests/test_brief_preflight_l6.py` die abgenommenen Beispiele
trägt und nicht geändert wird. Fixture und Helfer kommen von dort (Import).

Z9  (Audit-Befund 1): ein Weg-Schalter „schlank“ aus `weg.standard` oder
    `weg.sets.<set>` außerhalb eines Ticket-Ordners macht keinen Ticket-Weg —
    nur die Quelle „Ticket-Ordner“ zählt (`brief_preflight._p19_weg_schlank`).
Z10 Ein Plan, den ein Commit des Tickets berührte und den es danach nicht mehr
    gibt (gelöscht oder verschoben), wird namentlich übergangen, nie als IO
    gelesen; bei einer Verschiebung zählt der neue Pfad
    (`brief_preflight._p19_plan_papiere_ticket`).
"""
import json
import os
import re

import pytest

import test_brief_preflight_l6 as l6  # Fixture welt, Git-/Plan-Helfer; setzt scripts/ in sys.path
import wurzeln  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

bp = l6.bp  # dasselbe Modul brief_preflight wie in den abgenommenen Beispielen

welt = l6.welt  # dieselbe Fixture (Tmp-Ticket-Dach, Tmp-main_root, leere Sperrtafel)

PLAN_NEU = wurzeln.REL_VORHABEN + "/bauplaene/erledigt/BAUPLAN_L6PROBE.md"
_UEBERGANGEN_RE = re.compile(r"nicht mehr vorhanden, übergangen: ([^)]*)\)")


def _weg_schreiben(main_root, weg):
    with open(os.path.join(main_root, "selbstlauf.json"), "w", encoding="utf-8") as fh:
        json.dump({"standard": "aus", "sets": {}, "weg": weg}, fh)


# --- Z9 -----------------------------------------------------------------------

def _repo(ordner, *, ticket_zweig=True, **kwargs):
    """Lokale Erweiterung: geschuetzte L6-Fixture bleibt bytegleich, Git bleibt echt."""
    repo = l6._repo(ordner, **kwargs)
    if not ticket_zweig:
        l6._git(repo, "checkout", "-q", "main")
    return repo


@pytest.mark.parametrize("quelle", ["standard", "set"])
def test_z9_weg_standard_schlank_ausserhalb_ticket_ordner_bleibt_alt(welt, monkeypatch, quelle):
    if quelle == "standard":
        _weg_schreiben(welt["main"], {"standard": "schlank"})
    else:
        _weg_schreiben(welt["main"], {"sets": {l6.SET: {"stellung": "schlank"}}})
    text, _z = l6._plan("BAUPLAN_L6PROBE", l6.B_A)
    repo = _repo(welt["alt"], ticket_plaene=[(l6.PLAN_A, text)], ticket_zweig=False)

    # Vorbedingung (seit L7): ein Altlast-Block `weg` (Standard oder Set) hat keine Wirkung;
    # ohne Ticket-Ordner und ohne Ticket-Zweig scheitert die echte Weglesung.
    assert l6.set_schalter.ticket_kennung_aus_cwd(repo) is None
    fehler = "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(repo)
    with pytest.raises(ValueError) as exc:
        bp._lies_weg_sicher(None, welt["main"], cwd=repo)
    assert str(exc.value) == fehler

    for brief in (l6._brief(block=l6.B_A), l6._brief(entfaellt=l6.ENTFAELLT)):
        rc, rows = l6._sc(repo, welt["main"], brief)
        r = l6._r19(rows)
        assert r[1] == bp._SC_BLOCK, r
        assert r[3] == fehler, r[3]
        assert "kein Lock-Entry" not in r[3] and "gilt 'alt'" not in r[3], r[3]
        assert "Weg schlank" not in r[3], r[3]
        assert rc == 2, rc


# --- Z10 ----------------------------------------------------------------------

def _ticket_mit_spaeterem_plan_zug(ordner, zug):
    """Ticket-Commit legt PLAN_A an; ein zweiter Ticket-Commit löscht oder verschiebt ihn."""
    text, ziffer = l6._plan("BAUPLAN_L6PROBE", l6.B_A)
    repo = l6._repo(ordner, ticket_plaene=[(l6.PLAN_A, text)])
    if zug == "geloescht":
        l6._git(repo, "rm", "-q", l6.PLAN_A)
    else:
        os.makedirs(os.path.join(repo, os.path.dirname(PLAN_NEU)), exist_ok=True)
        l6._git(repo, "mv", l6.PLAN_A, PLAN_NEU)
    l6._git(repo, "commit", "-q", "-m", "plan " + zug)
    return repo, ziffer


def _uebergangen(text):
    m = _UEBERGANGEN_RE.search(text)
    assert m is not None, text
    return [p.strip() for p in m.group(1).split(",")]


@pytest.mark.parametrize("zug", ["geloescht", "verschoben"])
def test_z10_manifest_plan_nicht_mehr_vorhanden_wird_uebergangen(welt, zug):
    repo, ziffer = _ticket_mit_spaeterem_plan_zug(welt["ticket"], zug)
    for brief in (l6._brief(block=l6.B_A), l6._brief(entfaellt=l6.ENTFAELLT)):
        rc, rows = l6._sc(repo, welt["main"], brief)
        r = l6._r19(rows)
        assert r[1] != bp._SC_IO, r
        assert rc != 3, rc
        assert "Weg schlank" in r[3], r[3]
        assert _uebergangen(r[3]) == [l6.PLAN_A], r[3]
    if zug == "geloescht":
        # Beispiel-Block im Auftrag, aber kein Plan trägt ihn mehr: BLOCK
        rc, rows = l6._sc(repo, welt["main"], l6._brief(block=l6.B_A))
        assert l6._r19(rows)[1] == bp._SC_BLOCK, l6._r19(rows)
    # mit „entfällt“: bedingt, Exit 0
    rc, rows = l6._sc(repo, welt["main"], l6._brief(entfaellt=l6.ENTFAELLT))
    assert l6._r19(rows)[1] == bp._SC_BEDINGT, l6._r19(rows)
    assert rc == 0, [x for x in rows if x[1].startswith("🔴")]
    if zug == "verschoben":
        # der neue Pfad trägt den abgenommenen Block
        rc, rows = l6._sc(repo, welt["main"], l6._brief(block=l6.B_A))
        r = l6._r19(rows)
        assert r[1] == bp._SC_GREEN, r
        assert PLAN_NEU in r[3] and ziffer in r[3], r[3]
        assert rc == 0, [x for x in rows if x[1].startswith("🔴")]
