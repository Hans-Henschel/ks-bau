"""E5e-2 (Ticket #1399, SYS-SCHLANK-01 A7): `plan/` und die alten Ablage-Ordner bleiben leer,
im lebenden Code steht kein alter Papier-Pfad.

Elternplan `<Archiv>/vorhaben/BAUPLAN_SYS-SCHLANK-01_Papier-Ordnung.md`, A7:
  sagt: plan/ und <Vorhaben>/_archive sind weg, <Archiv>/ ist das eine Archiv, und im lebenden
        Code steht kein alter Papier-Pfad mehr.
  nachweis: git ls-files plan <Vorhaben>/_archive leer; git grep auf plan/, <Vorhaben>/_archive
        und <Vorhaben>/bauplaene in scripts, .github, Hooks ohne Treffer ausser benannten Ausnahmen.

Drei Teile:
  (a) `git ls-files` auf die fuenf Altorte ist leer (Etappen-Beispiel 3: wer eine Datei unter `plan/`
      committet, macht den Test rot).
  (b) `papier_check` meldet eine Datei unter jedem der vier Altordner unter `<Vorhaben>/` laut als
      Befund (Elternplan Beispiel 2) - in einem Wegwerf-Baum unter tmp_path, nichts im Repo angelegt.
  (c) `git grep` der A7-Muster in `scripts` (inkl. `scripts/hooks`), `.github`, `tools` und den
      Wurzel-`*.py` hat keinen Treffer ausser den namentlichen Ausnahmen unten. Ausnahmen werden
      per Datei + Zeilen-Muster erkannt, nicht per Zeilennummer (Verschieben macht nicht rot); ein
      NEUER Treffer ist rot mit Fundstelle, eine Ausnahme ohne Treffer ist ebenfalls rot (tote Ausnahme).
      Ausgenommen vom Suchraum: `scripts/<Archiv>/**` und `scripts/bench/**` (Archiv bzw. Messbank).
      Ein Pfad mit Vorsatz `<Archiv>/` (`<Archiv>/plan/...`) ist der Archiv-Ort und kein Altpfad.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "scripts"))

import papier_check  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="liest git ls-files und git grep des echten Repos (Kindprozesse); ohne das Repo ist A7 nicht pruefbar",
    zustaendig="ticket-1399")

ALT_ORTE_GIT = ("plan", f"{_REL_VORHABEN}/_archive", f"{_REL_VORHABEN}/bauplaene",
                f"{_REL_VORHABEN}/konzepte", f"{_REL_VORHABEN}/memos")
ALT_ORDNER_VORHABEN = ("bauplaene", "konzepte", "memos", "_archive")

# A7-Muster (PCRE): `plan/` als Pfadanfang (nicht Teil eines Namens wie `zai-coding-plan/`, `art=plan/`
# bleibt Treffer und steht als Pruef-Art in der Liste) und die vier Altordner unter <Vorhaben>.
A7_MUSTER = (rf"(?<![A-Za-z0-9_.-])(?<!{_ARCHIV}/)plan/"
             rf"|{_REL_VORHABEN}/(?:bauplaene|konzepte|memos|_archive)(?![A-Za-z0-9_-])")
SUCHRAUM = ("scripts", ".github", "tools", ":(glob)*.py",
            ":(exclude)scripts/_archive", ":(exclude)scripts/bench")

_Z_RUNTIME = ("Herkunfts-Zitat eines Mess-/Beleg-Berichts unter dem frueheren, lokal unversionierten "
              "Wegwerf-Ort plan/_runtime/ (Text, kein Pfad, der gelesen oder geschrieben wird)")
_Z_PRUEFART = "Pruef-Art-String (plan/audit/kontra/treue), kein Papier-Pfad"
_Z_KOMMENTAR = "Kommentar, der den Wegfall von plan/ benennt (kein Pfad im Code)"
_Z_NEGATIV = "negatives Selbsttest-Beispiel: der alte Pfad muss als NICHT aktiv erkannt werden"

# (datei, zeilen_regex, grund) - JEDE Ausnahme namentlich; kein Eintrag gilt fuer eine ganze Datei
# ohne Zeilen-Muster.
AUSNAHMEN = [
    ("scripts/adapter_puls.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/bench_live_schema.py", r"art=plan/bau/einzellauf", _Z_PRUEFART),
    ("scripts/brief_preflight.py", r'os\.makedirs\(f"\{root\}/plan/protokolle"',
     "Selbsttest-Fixture im tempfile-Wurzelordner, kein Repo-Pfad"),
    ("scripts/build.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/cli_adapter.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/doc_paths.py", r"`plan/` ist abgeschafft", _Z_KOMMENTAR),
    ("scripts/docwacht_bauplan_waechter.py", r'"beleg": "plan/_runtime/', _Z_RUNTIME),
    ("scripts/experiment_backend.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/gate_vorflug_backtest.py", r"`plan/` ist abgeschafft|kein `plan/`-Muster", _Z_KOMMENTAR),
    ("scripts/gegencheck.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/gegencheck.py", r"plan/audit/kontra|plan/kontra/treue|Nur plan/audit", _Z_PRUEFART),
    ("scripts/graph_starter.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/hooks/codex_gate_adapter.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/hooks/pi_gate_adapter.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/hygiene_checks.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/langfuse_bewertung.py", r"plan/_runtime/",
     "Kommentar zur Schreibweise alter Beleg-Pfade im Langfuse-Praefix (Zitat, kein Pfad im Code)"),
    ("scripts/langfuse_verlust_bericht.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/langstack_ernte_urteil.py", r"plan/audit/kontra", _Z_PRUEFART),
    ("scripts/orca_ticket.py", r"plan/_runtime",
     "Schutzpfad: lokale Reste im frueheren Wegwerf-Ort bleiben 'unbekannt' (Tafel abschluss darf sie "
     "nicht ohne Einzelwort loeschen); schliesst einen Ort aus, legt keinen an"),
    ("scripts/papier_pfade.py",
     rf"plan/|{_REL_VORHABEN}/(?:bauplaene|konzepte|memos|_archive)",
     _Z_NEGATIV + " (Selbsttest-Tabelle und Docstring der Ausschluss-Regel)"),
    ("scripts/papier_umzug.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/po_auszaehlung/README.md", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/prozess_kennung.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/pruefer_rotation.py", r"frueher `plan/_runtime/`", _Z_KOMMENTAR),
    ("scripts/spuren_backend.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/welle_merge.py", r"plan/_runtime/", _Z_RUNTIME),
    ("scripts/wurzeln.py", r"nicht mehr unter `plan/`|`plan/` verschwindet", _Z_KOMMENTAR),
    ("tools/monitoring/README.md", r"plan/_runtime/", _Z_RUNTIME),
    ("tools/monitoring/grafana/abfragen/graph_lauf_bau_laeufe.sql", r"plan/_runtime/", _Z_RUNTIME),
]


def _git(*args):
    return subprocess.run(["git", *args], cwd=str(WURZEL), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60, **verborgen_kwargs())


# --- (a) ------------------------------------------------------------------------------------------

@pytest.mark.bestand
def test_a_keine_versionierte_datei_an_den_alten_orten():
    p = _git("ls-files", "--", *ALT_ORTE_GIT)
    assert p.returncode == 0, p.stderr
    dateien = [z for z in p.stdout.splitlines() if z.strip()]
    assert not dateien, (
        "Versionierte Dateien an abgeschafften Papier-Orten (A7, E5e): " + ", ".join(dateien[:10])
        + f" - Papier gehoert nach {_REL_VORHABEN}/<bereich>/<nr>-<name>/, Altes nach {_ARCHIV}/.")


# --- (b) ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ordner", ALT_ORDNER_VORHABEN)
def test_b_papier_check_meldet_datei_im_alten_ordner_laut(tmp_path, monkeypatch, ordner):
    docs = tmp_path / _REL_VORHABEN
    rel = f"{_REL_VORHABEN}/{ordner}/BAUPLAN_SYS-PROBE-01_Probe.md"
    ziel = tmp_path / rel
    ziel.parent.mkdir(parents=True)
    ziel.write_text("# Probe\n", encoding="utf-8", newline="\n")
    monkeypatch.setattr(papier_check, "DOCS", str(docs))
    monkeypatch.setattr(papier_check, "REPO_ROOT", str(tmp_path))
    _docs, _a, _d, h = papier_check.run()
    assert [b for b in h if str(b.get("datei", "")).replace("\\", "/") == rel], (
        f"papier_check meldet {rel} nicht als Befund; Befunde: {h}")


# --- (c) ------------------------------------------------------------------------------------------

def _a7_treffer():
    p = _git("grep", "-nIP", A7_MUSTER, "--", *SUCHRAUM)
    assert p.returncode in (0, 1), p.stderr  # 1 = keine Treffer
    out = []
    for z in p.stdout.splitlines():
        datei, _nr, inhalt = z.split(":", 2)
        out.append((datei, _nr, inhalt))
    return out


@pytest.mark.bestand
def test_c_kein_alter_papier_pfad_im_lebenden_code():
    treffer = _a7_treffer()
    benutzt = set()
    neu = []
    for datei, nr, inhalt in treffer:
        passend = [i for i, (d, rx, _g) in enumerate(AUSNAHMEN)
                   if d == datei and re.search(rx, inhalt)]
        if passend:
            benutzt.update(passend)
        else:
            neu.append(f"{datei}:{nr}: {inhalt.strip()[:140]}")
    assert not neu, (
        "Alter Papier-Pfad im lebenden Code (A7). Entweder auf den neuen Ort umstellen oder, nur mit "
        "Grund, namentlich in AUSNAHMEN aufnehmen:\n  " + "\n  ".join(neu))
    tot = [f"{AUSNAHMEN[i][0]} ~ {AUSNAHMEN[i][1]}" for i in range(len(AUSNAHMEN)) if i not in benutzt]
    assert not tot, ("Tote Ausnahme(n) ohne Treffer - aus AUSNAHMEN entfernen:\n  " + "\n  ".join(tot))


def test_c_ausnahmen_haben_datei_regex_und_grund():
    for datei, rx, grund in AUSNAHMEN:
        assert datei and rx and grund, (datei, rx, grund)
        assert os.path.isfile(WURZEL / datei), f"Ausnahme nennt keine versionierte Datei: {datei}"
        re.compile(rx)
