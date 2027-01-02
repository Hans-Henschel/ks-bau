#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests für W-PE6-PREFIX-1 (Initiative SYS-BAUSYSTEM-01, PE6, Umbiege-Welle 1).

Die drei lokal duplizierten Worktree-Prefix-Regexen wurden durch EINEN
zentralen Helfer `wurzeln.worktree_prefix_re()` ersetzt, der den gefundenen
Bau-System-Ort erkennt. Der App-Ort ist mit W-ABBAU-8 entfallen, die
Set-Worktree-Suffixe mit W-ABBAU-11; der Helfer kennt nur den Hauptordner.
Streng: der Bau-System-Ort muss byte-gleich weiter erkannt werden.

Getestet wird durch den ECHTEN Aufrufpfad je Stelle:
  #2  scripts/gate_vorflug._map_into_repo           (an repo_root)

Deckung (Test-Plan SPEC §5, Rest nach W-ABBAU-11):
  1. Naht je Stelle: Bau-System-Pfad → auf `foo.py` reduziert.
  2. Regression je Stelle: absoluter Pfad → weiter `foo.py`.
  3. Negativ Fremdlaufwerk (Fund R1): `<fremdes Laufwerk>:/…/…` NICHT gestrippt;
     Gegenprobe eigenes Laufwerk → gestrippt.
  4. Helfer direkt: worktree_prefix_re() gegen eigen + fremd + Nicht-Hauptordner.

Lauffähig ohne pytest:  python3 tests/test_pe6_prefix_worktree.py
"""

import os
import sys

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "scripts"))

import wurzeln                     # noqa: E402
# W-BAUSYS-UMZUG-A (A6): der Bau-System-Ort aus der EINEN Quelle (Register-Zeile
# rolle=bau_system) statt Literal BAU + "" — gueltig vor UND nach dem Umzug.
BAU = wurzeln.DEFAULT_MAIN_ROOT.lower()
BAU_NAME = BAU.rsplit("/", 1)[-1]
# Fremdlaufwerk = ein Laufwerk, das NICHT das des gefundenen Orts ist. Der Ort wird
# ueber Git gefunden (G: lokal, C: auf dem Laeufer); ein festes "c:" waere dort
# kein fremdes Laufwerk mehr und der Negativ-Test wuerde den Ort selbst treffen.
# POSIX kennt keine Laufwerke; der fremde Ort bekommt dort einen anderen Wurzel-Prefix.
if os.name == "nt":
    _FREMD_LW = "d" if BAU[0] == "c" else "c"
    BAU_FREMD = _FREMD_LW + ":" + BAU[2:]   # Nachbau auf einem Fremdlaufwerk
else:
    BAU_FREMD = "/fremd" + BAU
import gate_vorflug as gv          # noqa: E402


# --- Stelle #2: gate_vorflug._map_into_repo (af, an repo_root) --------------

# Bewusst NICHT der echte Worktree: sonst würde ein ungestrippter Pfad, der
# zufällig IM Worktree liegt, per relpath doch auf 'foo.py' fallen (Fixture-
# Artefakt). Ein unabhängiger repo_root trennt Strip-Wirkung von relpath sauber.
_RR = "g:/pe6_test_repo_root" if os.name == "nt" else "/pe6_test_repo_root"


def test_2_regression_alter_ort():
    assert gv._map_into_repo(BAU + "/foo.py", _RR) == "foo.py"


def test_2_negativ_fremdlaufwerk():
    got = gv._map_into_repo(BAU_FREMD + "/foo.py", _RR)
    assert got != "foo.py", got
    assert gv._map_into_repo(BAU + "/foo.py", _RR) == "foo.py"


# Stellen #1 (welle_claim_preflight) und #3 (frueheres Anmelde-Skript) entfielen
# mit W-ABBAU-4D (#1004); die Set-Worktree-Faelle fielen mit W-ABBAU-11 — der
# Prefix-Helfer kennt nur den Hauptordner mehr.


# --- Stelle 5: Helfer direkt ------------------------------------------------

def test_5_helfer():
    r = wurzeln.worktree_prefix_re()
    # Bau-System-Ort (Laufwerk + Case-Insensitiv), Hauptstand:
    assert r.match(BAU.upper() + "/x")
    assert r.match(BAU + "/x")
    # Ein Ordner neben dem Hauptordner (Suffix-Kopie) ist KEIN Hauptordner:
    assert not r.match(BAU + "_andere/x")
    # Fremdlaufwerk (Fund R1): NICHT:
    assert not r.match(BAU_FREMD + "/x")


# --- Ohne pytest lauffähig --------------------------------------------------

if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    fehler = 0
    for fn in fns:
        try:
            fn()
            print("ok   %s" % fn.__name__)
        except AssertionError as e:
            fehler += 1
            print("FAIL %s: %s" % (fn.__name__, e))
    print("--- %d/%d ok" % (len(fns) - fehler, len(fns)))
    sys.exit(1 if fehler else 0)

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
