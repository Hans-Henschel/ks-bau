"""Tests SYS-DOCWACHT-01 BW-4 „Eingang anschließen" — Verdrahtung BW4-2 bis BW4-4.

Die Befund-Liste des Prüf-Kerns wird an Anlegen (`gate_vorflug.write_skelett`),
dem frueheren Anmelde-Skript (`_doc_form_tor`) und gemeinsamem Anmelde-Kern
(`cmd_claim` der frueheren Sperrtafel, Probelauf + echter Lauf) gezeigt — reine Anzeige
(B4 = B): kein Exit, kein Rückgabewert, keine Gate-Variable ändert sich.
BW4-5 (Graph) steht in tests/test_graph_plandoc_node.py.

Die Anmelde- und Anmelde-Kern-Faelle entfielen mit W-ABBAU-4D (#1004): das fruehere
Anmelde-Skript und die fruehere Sperrtafel sind geloescht. Es bleibt das Anlegen.

Hermetisch: alles unter tmp_path, kein Modell, kein Netz.
"""

import argparse
import io
import json
import os
import sys

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_REPO, "scripts")
for _p in (_REPO, _SCRIPTS):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import docwacht_bauplan_waechter as wd  # noqa: E402
import gate_vorflug  # noqa: E402
from _ort_hilfe import PROBE_LAUFWERK  # noqa: E402

PRAEFIX = "[DOCWACHT]"
ABSCHLUSS = "Befund(e) — nur Anzeige, kein Halt (B4 = B)"
WARNUNG = "[DOCWACHT] ⚠"

# Bauplan mit beiden Pflicht-Markern + Ziel-Faden, aber falscher Reihenfolge
# (Vision-Anker vor Hans-Übersicht → R4) — Präsenz-Tore grün, Kern meldet.
_ZF = ("\n## Ziel-Karte\n| **Versuchsobjekt** | keins |\n\n- **Z1 — Probe:** Test.\n"
       "\n## Zuordnung Kernziel → Welle\n")
BAUPLAN_R4 = ("# BAUPLAN — Probe\n\n## Vision-Anker\n\nText\n\n"
              "## Hans-Übersicht\n\nText\n" + _ZF)
BAUPLAN_OHNE_VISION = "# BAUPLAN — Probe\n\n## Hans-Übersicht\n\nkein Anker\n" + _ZF


def _docwacht(text):
    return [z for z in text.splitlines() if z.startswith(PRAEFIX)]


# ---------------------------------------------------------------------------
# BW4-2 — Anlegen: gate_vorflug.write_skelett
# ---------------------------------------------------------------------------

def _hauptplan(tmp_path, text=BAUPLAN_R4):
    ordner = tmp_path / "docs" / "vorhaben" / "bauplaene"
    ordner.mkdir(parents=True, exist_ok=True)
    h = ordner / "BAUPLAN_PROBE.md"
    h.write_text(text, encoding="utf-8")
    return h


def test_skelett_zeigt_hauptplan_befunde_ohne_exitwechsel(tmp_path, capsys):
    h = _hauptplan(tmp_path)
    ziel = h.parent / "BAUPLAN_PROBE_W1.md"
    rc, msg = gate_vorflug.write_skelett("wellenbauplan", str(ziel), _REPO,
                                         hauptplan=str(h), kernziele="Z1")
    out, err = capsys.readouterr()
    assert rc == 0, msg
    assert ziel.is_file()
    zeilen = _docwacht(err)
    erwartet = wd.formatiere_befunde(wd.pruefe_plan(BAUPLAN_R4, str(h)))
    assert zeilen == erwartet
    assert any(" R4 " in z for z in zeilen)
    assert zeilen[-1].endswith(ABSCHLUSS)
    assert not _docwacht(out), "Anzeige gehört auf stderr, stdout bleibt unverändert"

    # Ohne --hauptplan: keine Liste (das frische Gerüst selbst wird nicht geprüft).
    # W4 E1: "konzept" wird abgelehnt; der Fall "ohne --hauptplan" laeuft ueber den Hauptplan.
    rc2, _ = gate_vorflug.write_skelett("bauplan", str(tmp_path / "BAUPLAN_X.md"), _REPO)
    out2, err2 = capsys.readouterr()
    assert rc2 == 0
    assert not _docwacht(out2 + err2)

    # W13-D6: Teil-Plan bricht vor Write ab; nur Nicht-Teil-Plaene erlauben Zukunftslinks.
    ziel2 = h.parent / "BAUPLAN_PROBE_W2.md"
    fehlt = h.parent / "BAUPLAN_GIBTSNOCHNICHT.md"
    rc3, msg3 = gate_vorflug.write_skelett(
        "wellenbauplan", str(ziel2), _REPO, hauptplan=str(fehlt), kernziele="Z1")
    assert rc3 == 2 and "Hauptplan nicht lesbar" in msg3
    assert not ziel2.exists()
    rc4, _ = gate_vorflug.write_skelett("bauplan", str(ziel2), _REPO, hauptplan=str(fehlt))
    out3, err3 = capsys.readouterr()
    assert rc4 == 0
    assert len(_docwacht(err3)) == 1 and _docwacht(err3)[0].startswith(WARNUNG)
    assert not _docwacht(out3)


def test_skelett_cli_json_bleibt_gueltiges_json(tmp_path, capsys):
    h = _hauptplan(tmp_path)
    ziel = h.parent / "BAUPLAN_PROBE_W1.md"
    rc = gate_vorflug.main(["--json", "skelett", "--doc-typ", "wellenbauplan",
                            "--ziel", str(ziel), "--hauptplan", str(h), "--kernziele", "Z1"])
    out, err = capsys.readouterr()
    assert rc == 0
    daten = json.loads(out)
    assert daten["exit"] == 0 and daten["cmd"] == "skelett"
    assert _docwacht(err) and _docwacht(err)[-1].endswith(ABSCHLUSS)


def test_skelett_ladefehler_ist_laute_zeile_ohne_exitwechsel(tmp_path, capsys, monkeypatch):
    h = _hauptplan(tmp_path)
    monkeypatch.setattr(wd, "pruefe_plan",
                        lambda *a: (_ for _ in ()).throw(wd.KernFehler("kaputt")))
    rc, _ = gate_vorflug.write_skelett("wellenbauplan", str(h.parent / "BAUPLAN_PROBE_W1.md"),
                                       _REPO, hauptplan=str(h), kernziele="Z1")
    err = capsys.readouterr().err
    assert rc == 0
    assert _docwacht(err) == [z for z in err.splitlines() if z.startswith(WARNUNG)]
    assert len(_docwacht(err)) == 1 and "kaputt" in err


# ---------------------------------------------------------------------------
# BW4-3 — Anmelden: frueheres Anmelde-Skript, `_doc_form_tor`
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# BW4-4 — Anmelden gemeinsamer Kern: `cmd_claim` der frueheren Sperrtafel
# ---------------------------------------------------------------------------


def _claim_args(tmp_path, text, **abweichung):
    bauplan = tmp_path / "BAUPLAN_T.md"
    io.open(str(bauplan), "w", encoding="utf-8").write(text)
    vorgabe = dict(welle_id="W-B-1", set_id="ticket-9001", klasse="2",
                   substance="BW4-Test", file=[PROBE_LAUFWERK + "/01_Agent/regie_agent.py"],
                   plan_doc=[str(bauplan)], router_model=None,
                   guide_skip_audit=False, initiative=None, gate_override="Test",
                   panel_override="Test", dry_run=False,
                   main_root=str(tmp_path).replace("\\", "/"), worktree=None,
                   lock_timeout=5.0)
    vorgabe.update(abweichung)
    return argparse.Namespace(**vorgabe)


# Vision-Anker in voller Form + Hans-Übersicht; mit `gate_override` (wie im
# Vorbild tests/test_prozess_kennung_startzeit.py) sind die vorhandenen Gates grün.
BAUPLAN_GRUEN = ("# BAUPLAN — Testwelle\n\n## Vision-Anker\n\nIn einem Satz: Test.\n\n"
                 "1. eins\n2. zwei\n\n**Visuelle Karte:**\n```\nA → B\n```\n\n"
                 "## Hans-Übersicht\nx\n")


