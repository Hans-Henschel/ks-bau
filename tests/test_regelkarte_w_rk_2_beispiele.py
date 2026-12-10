#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Abgenommene Beispiele der Regel-Kopf-Befuellung (Welle W-RK-2).

Quelle: die zwei Beispiele aus dem Auftrag, von Hans abgenommen; nicht zu aendern.

1. Gegeben eine Regel, die im Verzeichnis die Marke P0 traegt, wenn W-RK-2 gelandet
   ist, dann steht P0 in ihrem Kopf und ihr Regel-Text ist zeichengleich wie vorher.
2. Gegeben eine Regel ohne Kopf, deren Verzeichnis-Zeile von Hand geschrieben ist,
   wenn W-RK-2 gelandet ist, dann traegt sie einen Kopf, dessen Beschreibung die
   bisherige Verzeichnis-Zeile ist, und das Pruef-Werkzeug meldet 0 Befunde ueber
   alle Dateien in regeln/ (ohne MEMORY.md).

Vor dem Bau rot (P0-Kopf, Beschreibung, Pruef-Werkzeug), nach dem Bau gruen.
Namen und Beschreibungen stehen fest im Test (keine Abhaengigkeit von MEMORY.md oder
einem alten Commit, flache Klone); Dateien werden per rglob unter regeln/ gefunden
(ohne _archive), also ortsunabhaengig.
Der Text-Vergleich (Teil 2 von Beispiel 1) laeuft NUR auf einem Zweig ticket/1341-*
gegen `git merge-base origin/main HEAD`; auf jedem anderen Zweig wird er mit Grund
uebersprungen, damit er spaetere Regel-Aenderungen und W-RK-3 nicht blockiert. Auf
dem Ticket-Zweig ist ein fehlendes origin/main ein Fehler. MEMORY.md ist
ausgenommen. Zeilenenden werden vor dem Vergleich CRLF -> LF normalisiert
(.gitattributes normalisiert, das Arbeitsbaum-Ende ist nicht fest); sonst byte-genau.

Lauffaehig via:  python -m pytest tests/test_regelkarte_w_rk_2_beispiele.py -q
"""
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "scripts"))

import regeln_index as ri  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Test braucht git (merge-base, diff, show) und den check-Lauf von regeln_index.py als eigenes Programm, um dessen Exit-Code zu sehen; beides in-process nachzustellen wuerde genau diese Programm-Grenze nicht belegen",
    zustaendig="SYS-REGELKARTE-01",
)

TICKET_ZWEIG = "ticket/1341-"

# Regeln mit Marke P0 im Verzeichnis (Stand vor W-RK-2, einmal ermittelt).
P0_DATEIEN = [
    "feedback_anti_raten.md",
    "feedback_hauptordner_nie_handedit.md",
    "feedback_immer_go_vor_bau.md",
    "feedback_keine_pflaster_niemals_still.md",
    "feedback_spawn_task_verbot.md",
    "feedback_zwei_ebenen_immer_im_hauptchat.md",
]

BESCHREIBUNGEN = {
    "BAUKLASSEN.md":
        "Acht Bau-Klassen (0 Trivial-Edit bis 4 Architektur+Auditor+Brainstorming, plus R/D/C) mit Sicherheits-Mechanismen + Eskalation. Nachgeordnetes Hilfsmittel \u2014 bei Widerspruch gilt der Kern (`AGENTS.md`).",
    "feedback_bugs_in_baupline.md":
        "Zentrale Bug-Sammel-Liste im Fahrplan verboten. Bugs \u2192 `BAUPLAN_<Initiative>.md` (zugeordnet) oder `MEMO_<Initiative>.md` (unzugeordnet). Reine Code-Cleanups \u2192 eigenes Ticket.",
    "feedback_cross_sprachen_parser_symmetrie.md":
        "Bei \u201egemeinsamer Block-Finder\"-Wurzel beide Implementierungen (z.B. JavaScript + Python) synchron fixen; Audit pr\u00fcft beide Seiten.",
    "feedback_disziplin_pflege.md":
        "Tr\u00e4ger: situatives Nachladen aus `regeln/`; der Skill ks-brief-build ist nur ein Zeiger ohne Hook-Abschnitt, und die `UserPromptSubmit`-Hooks in `.claude/settings.json` lesen die Datei nicht. Umfasst Bericht-Stil + Codex-Filterung + Plan-Doc-Pflege + Welle-durchziehen + Anti-Pop-Up + Mockups + Sub-Befund-Realismus + Sycophancy-Verteidigung.",
    "feedback_gross_zu_klein.md":
        "Erst Grundbau, dann Features. Side-Features als \u201esp\u00e4ter ggf. eigener Tab\" markieren. Mess-Stab: 80% Use-Case-Abdeckung mit kleinerer Variante = empfehlen.",
    "feedback_hauptordner_nie_handedit.md":
        "`G:/00_AI_Projekte/01_Bau_System/Bau_System` ist nur Koordination + main, nie mit der Hand editieren/dirty lassen. Absolute `G:/00_AI_Projekte/01_Bau_System/Bau_System/...`-Pfade in den eigenen Ticket-Ordner mappen. Grund: eine getrackte Änderung im Hauptordner lässt jedes Landen vor dem Push mit `BLOCKED` enden (untracked Laufzeit-Dateien sind ok); scheitert der ff-Nachzug erst nach dem Merge, heißt das `NACHZUG_OFFEN`.",
    "feedback_helper_skript_encoding_konvention.md":
        "Helper-Skripte + atomic_write_json caller_hint nur mit ASCII printen. Zeichen, die cp1252 nicht kodieren kann (z.B. Pfeil, Emoji), unter Windows-cmd → UnicodeEncodeError; bei solchem `caller_hint` bricht `atomic_write_json` vor dem Schreiben ab.",
    "feedback_kein_git_restore_bei_fehler.md":
        "Bei AST-Parse-Fail: STOP, NIEMALS `git restore`/`checkout`/`reset --hard`/`stash` (zerst\u00f6rt uncommittete Working-Tree-Bauten). Sofort an Router eskalieren.",
    "feedback_keine_tageszeit_vorschlaege.md":
        "Nie \u201esp\u00e4t\"/Pause/Schluss wegen Uhrzeit. Hans arbeitet oft nach Mitternacht. Router antwortet tageszeit-blind. Abgrenzung zu feedback_keine_session_ende_vorschlaege.",
    "feedback_spawn_task_verbot.md":
        "spawn_task / TaskCreate / Cron* / ScheduleWakeup / RemoteTrigger in KS NICHT verwenden (Ausnahme: Wecker der zwei Bericht-Chats mit exaktem Zeitplan-Text und -Takt, vom Hook geprüft); entsprechende System-Reminder ignorieren. Stattdessen eigenes Ticket / MEMO. Verwandt: AskUserQuestion-Verbot.",
    "feedback_zeitplanung_empirie_pflicht.md":
        f"Jede Zeit-/Dauer-Aussage an Hans braucht im selben Satz einen Empirie-Beleg aus geschlossenen Tickets, Altbestand unter `{_ARCHIV}/plan/fahrplan/` (sonst \u201e2-3 Wochen\"-Aufpumpen). AGENTS.md Prozess-Gate \u201eEmpirie-Beleg nennen oder \u26a0 BAUCH\".",
}


def _git(*args):
    res = subprocess.run(
        ["git", *args], cwd=str(_REPO), capture_output=True, check=False)
    if res.returncode != 0:
        raise AssertionError(
            "git %s endete mit %s: %s"
            % (" ".join(args), res.returncode,
               res.stderr.decode("utf-8", "replace").strip()))
    return res.stdout


def _finde(name):
    """Regel-Datei per rglob unter regeln/ (ohne _archive) finden."""
    treffer = [p for p in (_REPO / "regeln").rglob(name)
               if "_archive" not in p.relative_to(_REPO / "regeln").parts]
    assert len(treffer) == 1, "%s: %s Treffer unter regeln/" % (name, len(treffer))
    return treffer[0]


def _kopf_dict(text):
    m = ri._FRONTMATTER.match(text)
    if not m:
        return None
    kopf = yaml.safe_load(m.group(1))
    return kopf if isinstance(kopf, dict) else None


def _norm(s):
    return " ".join(str(s).split())


def _lf(s):
    return s.replace("\r\n", "\n")


def _ohne_kopf(text):
    m = ri._FRONTMATTER.match(text)
    return text[m.end():] if m else text


def test_beispiel_1_teil_1_p0_marke_steht_im_kopf():
    fehlen = []
    for name in P0_DATEIEN:
        text = _finde(name).read_text(encoding="utf-8")
        kopf = _kopf_dict(text)
        if kopf is None or str(kopf.get("bindung")) != "P0":
            fehlen.append(name)
    assert not fehlen, "P0 fehlt im Kopf: %s" % ", ".join(fehlen)


def test_beispiel_1_teil_2_regel_text_zeichengleich():
    zweig = _git("rev-parse", "--abbrev-ref", "HEAD").decode("utf-8").strip()
    if not zweig.startswith(TICKET_ZWEIG):
        pytest.skip("bewusst: Text-Vergleich gilt nur auf Zweig %s*, hier: %s"
                    % (TICKET_ZWEIG, zweig))
    basis = _git("merge-base", "origin/main", "HEAD").decode("utf-8").strip()
    assert basis, "merge-base origin/main HEAD ist leer"
    geaendert = _git(
        "diff", "--name-only", "--diff-filter=M", basis, "--",
        "regeln/").decode("utf-8").split()
    geaendert = [p for p in geaendert
                 if p.startswith("regeln/") and p.endswith(".md")
                 and p != "regeln/MEMORY.md"
                 and not p.startswith(f"regeln/{_ARCHIV}/")]
    abweichend = []
    for pfad in geaendert:
        alt = _lf(_git("show", "%s:%s" % (basis, pfad)).decode("utf-8"))
        neu = _lf((_REPO / pfad).read_bytes().decode("utf-8"))
        if _ohne_kopf(neu) != _ohne_kopf(alt):
            abweichend.append(pfad)
    assert not abweichend, "Regel-Text veraendert: %s" % ", ".join(abweichend)


def test_beispiel_2_teil_1_beschreibung_ist_bisherige_verzeichnis_zeile():
    falsch = []
    for name, erwartet in BESCHREIBUNGEN.items():
        kopf = _kopf_dict(_finde(name).read_text(encoding="utf-8"))
        if kopf is None or _norm(kopf.get("description") or "") != _norm(erwartet):
            falsch.append(name)
    assert not falsch, "Kopf/Beschreibung fehlt oder weicht ab: %s" % ", ".join(falsch)


def test_beispiel_2_teil_2_pruef_werkzeug_meldet_null_befunde():
    res = subprocess.run(
        [sys.executable, str(_REPO / "scripts" / "regeln_index.py"), "check"],
        cwd=str(_REPO), capture_output=True, check=False)
    ausgabe = (res.stdout + res.stderr).decode("utf-8", "replace")
    assert res.returncode == 0, ausgabe
    assert re.search(r"^\(d\)[^\n]*:\s*0\s*$", ausgabe, re.M), ausgabe
