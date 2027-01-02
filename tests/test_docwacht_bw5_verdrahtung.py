"""Tests SYS-DOCWACHT-01 BW-5 Teil A — Verdrahtung der vier Halt-Stellen.

BW5-2 Halt vor der Prüfung (`kontra.py` run/treue, `gegencheck.py --pruef-art
plan`) · BW5-3 Halt vor dem Bau-Auftrag (`brief_preflight.self_check` Punkt 20)
· BW5-4 Halt am Abschluss ist mit W-ABBAU-4A entfallen · Teil B: BW5-5
Übersicht (`uebersicht_halt_regeln`,
unten). Hermetisch: alles unter tmp_path, kein Prüfer-
Modell, kein Netz, keine echten Notiz-Schreibungen (Fake-`ticket_sitzung._gh`).

Exit-Verträge je Stelle: Plan §6 (BAUPLAN_SYS-DOCWACHT-01_BW5.md).
"""

import argparse
import contextlib
import io
import json
import os
import sys
import types

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_ROOT, os.path.join(_ROOT, "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import docwacht_bauplan_waechter as wd  # noqa: E402
import kontra  # noqa: E402
import gegencheck as gc  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Datei importiert tests/test_docwacht_bauplan_waechter.py, dessen Messlauf den Waechter als echten Kindprozess startet; die Verdrahtung der Halt-Stellen laesst sich ohne diese Hilfen nicht gegen den echten Waechter pruefen",
    zustaendig="SYS-DOCWACHT-01",
)

PAPIER_ORDNER = _REL_VORHABEN + "/bau-system/1500-t"
HALT_PRAEFIX = wd.HALT_PRAEFIX  # "[DOCWACHT] HALT"

# Plan mit Form-Fehler (R4: Vision vor Hans-Übersicht) + Ziel-Karte-Tabelle
# mit Versuchsobjekt-Zeile (Treue braucht sie).
_ZF = ("\n## Ziel-Karte\n| **Versuchsobjekt** | keins |\n"
       "\n## Zuordnung Kernziel → Welle\n")
KONZEPT_TEXT = "# KONZEPT — Probe\n\n## Ziel-Karte\n\n| **Versuchsobjekt** | keins |\n"


def _schreibe(tmp_path, ordner, name, text):
    ziel = tmp_path / ordner.replace("/", os.sep)
    ziel.mkdir(parents=True, exist_ok=True)
    datei = ziel / name
    datei.write_text(text, encoding="utf-8")
    return datei


def _plan_halt_fehler(tmp_path, name="BAUPLAN_BW5.md"):
    return _schreibe(tmp_path, PAPIER_ORDNER, name, (
        "# BAUPLAN — Probe\n\n## Vision-Anker\n\nText\n\n"
        "## Hans-Übersicht\n\nText\n" + _ZF))


def _konzept(tmp_path, name="KONZEPT_BW5.md"):
    return _schreibe(tmp_path, PAPIER_ORDNER, name, KONZEPT_TEXT)


def _fake_notiz(monkeypatch, ok=True):
    """W-ABBAU-3 E7: die Notausgang-Notiz ist ein Kommentar am Ticket
    (`ticket_sitzung._gh`, geteiltes Modul — die Stellen laden den Wächter je
    Dateipfad, `ticket_sitzung` aber über sys.modules). Kein Netz."""
    import ticket_sitzung as _ts
    import set_schalter  # noqa: F401  (vor dem subprocess-Doppel laden)
    aufzeichnung = []

    def fake(*args):
        aufzeichnung.append({"args": args, "text": args[-1]})
        if not ok:
            sys.exit("ABBRUCH: `gh issue comment` fehlgeschlagen: Probe")
        return ""
    monkeypatch.setattr(_ts, "_gh", fake)
    return aufzeichnung


def _kernfehler(monkeypatch):
    """Kernfehler in der lokal per Dateipfad geladenen Fassung jeder Stelle
    (die Stellen benutzen nicht das Test-Modul `wd`)."""
    for mod in _kern_stellen():
        kern = mod._docwacht_kern_lokal()

        def kaputt(text, pfad, _k=kern):
            raise _k.KernFehler("leser weg")
        monkeypatch.setattr(kern, "pruefe_plan", kaputt)


# ---------------------------------------------------------------------------
# BW5-2 — kontra.py run
# ---------------------------------------------------------------------------

def _run_args(plan_pfad, notausgang=None, set_id=None, welle_id=None):
    return types.SimpleNamespace(
        native="claude", plan_doc=[str(plan_pfad)], suchauftrag=None,
        out=None, force=False, effort=None, timeout=None, pruef_runde=None,
        pruefer_override=[], effort_slot=[],
        set_id=set_id, welle_id=welle_id, docwacht_notausgang=notausgang)


def test_kontra_run_haelt_vor_prompt(tmp_path, monkeypatch):
    plan = _plan_halt_fehler(tmp_path)
    gesehen = []

    def fake_run(*a, **k):
        gesehen.append(a)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(kontra.subprocess, "run", fake_run)
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        rc = kontra.run(_run_args(plan))
    assert rc == 1, (rc, err.getvalue())
    assert gesehen == [], "Prüfer-Lauf darf bei Halt nicht starten"
    zeilen = [z for z in err.getvalue().splitlines() if z.startswith("[DOCWACHT]")]
    assert any(z.startswith(HALT_PRAEFIX) for z in zeilen), zeilen
    assert any("R4" in z for z in zeilen), zeilen


def test_kontra_run_nicht_geprueft_laeuft_weiter(tmp_path, monkeypatch):
    """E6: Kern-Ladefehler → laute Zeile, Lauf wie heute (kein Halt)."""
    plan = _schreibe(tmp_path, "_runtime", "KEIN_PLAN.md", "# x\n")
    gesehen = []

    def fake_run(*a, **k):
        gesehen.append(a)
        return types.SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"findings": [{"run_status": "ok",
                                             "raw_output": "## KONTRA-BEFUND\n"
                                             "Bauteil A -> streichen - Beleg: scripts/a.py:10"}]}),
            stderr="")
    monkeypatch.setattr(kontra.subprocess, "run", fake_run)
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        rc = kontra.run(_run_args(plan))
    assert rc == 0
    assert gesehen, "Lauf läuft bei nicht geprüftem Wächter wie heute weiter"
    assert any("Wächter nicht geprüft" in z for z in err.getvalue().splitlines())


def test_kontra_notausgang_laeuft_weiter(tmp_path, monkeypatch):
    plan = _plan_halt_fehler(tmp_path)
    aufzeichnung = _fake_notiz(monkeypatch)
    gesehen = []

    def fake_run(*a, **k):
        gesehen.append(a)
        return types.SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"findings": [
                {"run_status": "ok",
                 "raw_output": "## KONTRA-BEFUND\n"
                               "Bauteil A -> streichen - Beleg: scripts/a.py:10"}]}),
            stderr="")
    monkeypatch.setattr(kontra.subprocess, "run", fake_run)
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        rc = kontra.run(_run_args(plan, notausgang="bewusst: Probe",
                                  set_id="ticket-42", welle_id="W-BW5"))
    assert rc == 0, (rc, err.getvalue())
    assert gesehen, "Prüfer-Lauf läuft mit Notausgang wie heute weiter"
    assert any("NOTAUSGANG (plan_pruefung)" in z
               for z in err.getvalue().splitlines())
    assert len(aufzeichnung) == 1
    assert aufzeichnung[0]["args"][:3] == ("issue", "comment", "42")
    assert "DOCWACHT-NOTAUSGANG" in aufzeichnung[0]["text"]


# ---------------------------------------------------------------------------
# BW5-2 — kontra.py treue
# ---------------------------------------------------------------------------

def _treue_lauf(monkeypatch, tmp_path, plan_pfad, notausgang=None):
    konzept = _konzept(tmp_path)
    gesehen = []

    def fake_run(*a, **k):
        gesehen.append(a)
        # zwei auswertbare Prüfer → exit 0, wie ein Treue-Lauf heute
        report = {"findings": [
            {"run_status": "ok", "raw_output": "Antwort Platz 0"},
            {"run_status": "ok", "raw_output": "Antwort Platz 1"}]}
        return types.SimpleNamespace(returncode=0,
                                     stdout=json.dumps(report), stderr="")
    monkeypatch.setattr(kontra.subprocess, "run", fake_run)
    args = types.SimpleNamespace(
        native="claude",
        plan_doc=[str(konzept), str(plan_pfad)],
        versuchsobjekt_konzept=None, out=None, force=False, effort=None,
        timeout=None, pruef_runde=None, pruefer_override=[], effort_slot=[],
        set_id="ticket-42", welle_id="W-BW5", docwacht_notausgang=notausgang)
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        rc = kontra.treue(args)
    return rc, gesehen, err.getvalue(), buf.getvalue()


def test_kontra_treue_haelt_vor_lauf(tmp_path, monkeypatch):
    plan = _plan_halt_fehler(tmp_path)
    rc, gesehen, err, out = _treue_lauf(monkeypatch, tmp_path, plan)
    # Exit-Vertrag §6: `1` („Abbruch vor dem Lauf"); kein Grundlagen-Schreiben.
    assert rc == 1, (rc, err)
    assert gesehen == [], "Prüfer-Lauf darf bei Halt nicht starten"
    zeilen = [z for z in err.splitlines() if z.startswith("[DOCWACHT]")]
    assert any(z.startswith(HALT_PRAEFIX) for z in zeilen), zeilen


def test_kontra_treue_notausgang_notiz(tmp_path, monkeypatch):
    plan = _plan_halt_fehler(tmp_path)
    aufzeichnung = _fake_notiz(monkeypatch)
    rc, gesehen, err, _out = _treue_lauf(monkeypatch, tmp_path, plan,
                                         notausgang="bewusst: Treue-Probe")
    assert rc == 0 and gesehen
    assert any("NOTAUSGANG (plan_pruefung)" in z for z in err.splitlines())
    assert "DOCWACHT-NOTAUSGANG" in (aufzeichnung[0]["text"]
                                     if aufzeichnung else "")


# ---------------------------------------------------------------------------
# BW5-2 — gegencheck.py cmd_check (nur --pruef-art plan)
# ---------------------------------------------------------------------------

def _gc_args(plan_pfad, pruef_art="plan", notausgang=None, set_id=None,
             welle_id=None):
    return argparse.Namespace(
        native="claude", prompt_file=str(plan_pfad),
        papier_datei=None, pruef_art=pruef_art, pruef_runde=None,
        set_id=set_id, welle_id=welle_id, docwacht_notausgang=notausgang)


def test_gegencheck_plan_haelt_vor_pruefer_wahl(tmp_path, monkeypatch, capsys):
    plan = _plan_halt_fehler(tmp_path)
    marcator = {"pruefkarte": False}

    def spion_karte(*a, **k):
        marcator["pruefkarte"] = True
        raise RuntimeError("Probe: _pruefkarte soll nicht erreicht werden")
    monkeypatch.setattr(gc, "_pruefkarte", spion_karte)
    rc = gc.cmd_check(_gc_args(plan))
    out, err = capsys.readouterr()
    assert rc == gc.EX_RUN_ERROR, (rc, out, err)
    assert marcator["pruefkarte"] is False, "Halt liegt vor der Prüfer-Wahl"
    zeilen = [z for z in err.splitlines() if z.startswith("[DOCWACHT]")]
    assert any(z.startswith(HALT_PRAEFIX) for z in zeilen), zeilen


def test_gegencheck_audit_ungeprueft(tmp_path, monkeypatch, capsys):
    """Andere Prüf-Arten: der Halt greift nicht (unverändert, Exit hier durch
    den gepatchten Karten-Leser, aber ohne DOCWACHT-Halt-Zeile)."""
    plan = _plan_halt_fehler(tmp_path)
    def kaputt(*a, **k):
        raise RuntimeError("probe-karte")
    monkeypatch.setattr(gc, "_pruefkarte", kaputt)
    rc = gc.cmd_check(_gc_args(plan, pruef_art="audit"))
    out, err = capsys.readouterr()
    # Exit 1 = der Karten-Lauf-Fehler aus der Attrappe, NICHT der Wächter-Halt.
    assert rc == gc.EX_RUN_ERROR, (rc, err)
    assert "Modellkarte nicht lesbar" in err, err
    assert not any(z.startswith(HALT_PRAEFIX)
                   for z in err.splitlines()), err


def test_gegencheck_plan_notausgang_leerer_grund_ist_aufruf_fehler(tmp_path):
    plan = _plan_halt_fehler(tmp_path)
    rc = gc.cmd_check(_gc_args(plan, notausgang="", set_id="ticket-9003"))
    assert rc == gc.EX_RUN_ERROR  # Exit-Vertrag §6: Aufruf-Fehler = 1


# ---------------------------------------------------------------------------
# BW5-3 — brief_preflight.self_check Punkt 20
# ---------------------------------------------------------------------------

import brief_preflight as bp  # noqa: E402



def _p20(brief, entry, notausgang=None, main_root=None, repo_root=None,
         monkeypatch=None):
    """Punkt 20 mit Eintrag (Plan-Menge). W-ABBAU-3 (E6): `self_check` liest
    keine Sperrtafel mehr, ein Claim-Eintrag kommt dort nicht an — die Pruefung
    `_p20_docwacht` bleibt und wird mit dem Eintrag direkt gefahren. Rueckgabe
    (rc, reihe20, aufzeichnung); rc nach dem self_check-Vertrag (IO 3,
    Block 2, sonst 0). `brief` bleibt fuer die Aufrufer, #20 liest ihn nicht."""
    aufzeichnung = []
    if monkeypatch is not None:
        aufzeichnung = _fake_notiz(monkeypatch)
    marker, text = bp._p20_docwacht(entry, repo_root or str(_TMP["root"]),
                                    main_root or str(_TMP["root"]),
                                    "W-BW5", "ticket-42", notausgang)
    rc = 3 if marker == bp._SC_IO else 2 if marker == bp._SC_BLOCK else 0
    return rc, (20, marker, "Bauplan-Wächter (Form-Halt)", text), aufzeichnung


_TMP = {"root": None}


@pytest.fixture()
def lock_tmp(tmp_path):
    """Claim-Eintrag zum tmp-Root mit einem Plan-Papier im Manifest (#20 liest
    dieselbe Plan-Menge wie #19)."""
    datei = _plan_halt_fehler(tmp_path)
    rel = PAPIER_ORDNER + "/" + datei.name
    _eintrag_merken(tmp_path, _golden_entry(tmp_path, claimed_files=[rel]))
    _TMP["root"] = str(tmp_path).replace("\\", "/")
    return tmp_path, rel


_EINTRAEGE = {}


def _read_entry(tmp_path):
    return _EINTRAEGE[str(tmp_path)]


def _golden_entry(tmp_path, welle_id="W-BW5", set_id="ticket-9004", klasse=2,
                  claimed_files=None, claimed_plan_docs=None):
    """Claim-Eintrag mit den Feldern, die `_p20_docwacht` liest (Plan-Menge aus
    `claimed_files` + `claimed_plan_docs`)."""
    return {"welle_id": welle_id, "chat_id": set_id, "klasse": klasse,
            "pending_idee_quittung": 0,
            "claimed_files": list(claimed_files or []),
            "claimed_plan_docs": list(claimed_plan_docs or [])}


def _eintrag_merken(tmp_path, entry):
    _EINTRAEGE[str(tmp_path)] = entry


def test_punkt20_zeigt_gemeldete_funde(lock_tmp, monkeypatch):
    """#6065: echter R6 bleibt mit allen Zeilen bedingt, kein importierter Fremdkern."""
    import test_docwacht_bauplan_waechter as tw
    tmp_path, rel = lock_tmp
    (tmp_path / rel).write_text(tw.welle_text(), encoding="utf-8")
    marker, text = bp._p20_docwacht(_read_entry(tmp_path), str(tmp_path), str(tmp_path), "W-BW5", "ticket-42", None)
    assert marker == bp._SC_BEDINGT
    assert " R6 " in text and wd.MELDE_PRAEFIX in text and "hält nicht an" in text
    monkeypatch.setitem(sys.modules, "docwacht_bauplan_waechter", None)
    for ergebnis, zeilen in (("nicht_geprueft", ["Kern nicht ladbar"]),
                            ("weiter", ["R6 Fund", wd.MELDE_PRAEFIX + " Schluss"])):
        monkeypatch.setattr(bp, "_docwacht_tor_sicher", lambda *a, **k: (ergebnis, zeilen))
        def lokal():
            assert ergebnis != "nicht_geprueft", "Ausfall darf Kern nicht erneut laden"
            return types.SimpleNamespace(MELDE_PRAEFIX=wd.MELDE_PRAEFIX)
        monkeypatch.setattr(bp, "_docwacht_kern_lokal", lokal)
        marker, text = bp._p20_docwacht(_read_entry(tmp_path), str(tmp_path), str(tmp_path), "W-BW5", "ticket-42", None)
        assert marker == bp._SC_BEDINGT and all(z in text for z in zeilen)


@pytest.mark.parametrize("wiederholung", [False, True])
@pytest.mark.parametrize("hart", [False, True])
def test_gegencheck_knoten_zeigt_formfund(tmp_path, monkeypatch, capsys, wiederholung, hart):
    """#6065: je Kindlauf Fund-Zeilen genau einmal, auch beim Halt."""
    import graph_prototype_w_graph2 as gp
    plan = _plan_halt_fehler(tmp_path)
    laeufe = []
    def lauf(cmd):
        nr = len(laeufe) + 1
        zeilen = [f"[DOCWACHT] {'R4' if hart else 'R6'} Fund Lauf {nr}",
                  f"{wd.HALT_PRAEFIX if hart else wd.MELDE_PRAEFIX} Lauf {nr}"]
        laeufe.append(zeilen)
        result = types.SimpleNamespace(returncode=1 if hart else (0 if wiederholung and nr == 1 else 5),
                                       stdout="", stderr="\n".join(zeilen) + "\nsonstige Ausgabe\n")
        return result, {}, {"geheimnis": False, "bindend": None, "ausgefallen": ["Pruefer fehlt"]}
    monkeypatch.setattr(gp, "_plan_gc_lauf", lauf)
    monkeypatch.setattr(gp, "_pruefrunden_halt", lambda *a: {"rundenhalt": True})
    out = gp.gegencheck_node({"vorfeld_tor_scharf": True, "native": "claude", "plan_docs": [str(plan)]})
    assert out.get("docwacht_halt") if hart else out == {"rundenhalt": True}
    assert len(laeufe) == (2 if wiederholung and not hart else 1)
    text = capsys.readouterr().err
    for zeilen in laeufe:
        for zeile in zeilen:
            assert text.splitlines().count(zeile) == 1


@pytest.mark.parametrize("notiz_ok", [True, False])
def test_punkt20_notausgang_zeigt_alle_zeilen(lock_tmp, monkeypatch, notiz_ok):
    """#6065 Runde 12: Notausgang behaelt harte, gemeldete und Ausfall-Zeilen.

    Naechster Test: test_brief_preflight_punkt20_notausgang_bedingt;
    dort fehlen weitere Papiere und der Fall einer fehlgeschlagenen Notiz.
    Rueckverfolgung: Auftrag Runde 12 Punkt 2; liste.md E3/E4.
    """
    import test_docwacht_bauplan_waechter as tw
    tmp_path, rel = lock_tmp
    unlesbar = _schreibe(tmp_path, PAPIER_ORDNER, "BAUPLAN_B.md", "")
    unlesbar.write_bytes(b"\xff")
    gemeldet = _schreibe(tmp_path, PAPIER_ORDNER, "BAUPLAN_C.md", tw.welle_text())
    entry = _golden_entry(tmp_path, claimed_files=[
        rel, PAPIER_ORDNER + "/" + unlesbar.name,
        PAPIER_ORDNER + "/" + gemeldet.name])
    _fake_notiz(monkeypatch, ok=notiz_ok)
    marker, text = bp._p20_docwacht(entry, str(tmp_path), str(tmp_path),
                                   "W-BW5", "ticket-42", "bewusst: P20")
    assert marker == (bp._SC_BEDINGT if notiz_ok else bp._SC_IO)
    for name in (os.path.basename(rel), unlesbar.name, gemeldet.name):
        assert name in text
    assert " R4 " in text and " R6 " in text and "Wächter nicht geprüft" in text
    assert text.endswith("Notausgang: bewusst: P20 · Notiz auf dem Board" if notiz_ok else
                         "Notausgang-Notiz nicht geschrieben — Halt bleibt (override nie still)")


def test_brief_preflight_punkt20_blockt(lock_tmp):
    tmp_path, datei_rel = lock_tmp
    _eintrag_merken(tmp_path, _golden_entry(tmp_path, claimed_files=[datei_rel]))
    rc, reihe20, _az = _p20("x\n", _read_entry(tmp_path))
    assert reihe20[1] == bp._SC_BLOCK, reihe20
    assert HALT_PRAEFIX in reihe20[3]
    assert rc == 2  # Block = Exit 2 wie irgendein Block (§6)


def test_brief_preflight_punkt20_notausgang_bedingt(lock_tmp, monkeypatch):
    tmp_path, datei_rel = lock_tmp
    _eintrag_merken(tmp_path, _golden_entry(tmp_path, claimed_files=[datei_rel]))
    rc, reihe20, aufzeichnung = _p20(
        "x\n", _read_entry(tmp_path), notausgang="bewusst: P20",
        monkeypatch=monkeypatch)
    assert reihe20[1] == bp._SC_BEDINGT, reihe20
    assert "Notausgang: bewusst: P20" in reihe20[3] and "Notiz" in reihe20[3]
    assert len(aufzeichnung) == 1


def test_brief_preflight_punkt20_kernfehler_bedingt(lock_tmp, monkeypatch):
    tmp_path, datei_rel = lock_tmp
    _eintrag_merken(tmp_path, _golden_entry(tmp_path, claimed_files=[datei_rel]))
    _kernfehler(monkeypatch)
    rc, reihe20, _az = _p20("x\n", _read_entry(tmp_path))
    assert reihe20[1] == bp._SC_BEDINGT, reihe20
    assert "Wächter nicht geprüft" in reihe20[3]


def test_brief_preflight_punkt20_leerer_notausgang_block(lock_tmp):
    tmp_path, datei_rel = lock_tmp
    _eintrag_merken(tmp_path, _golden_entry(tmp_path, claimed_files=[datei_rel]))
    rc, reihe20, _az = _p20("x\n", _read_entry(tmp_path), notausgang="  ")
    assert reihe20[1] == bp._SC_BLOCK, reihe20  # Aufruf-Fehler → exit 2 (§6)
    assert "Aufruf-Fehler" in reihe20[3]


# BW5-5 — Übersicht aller aktiven Pläne (Kern `uebersicht_halt_regeln`).
# Reine Anzeige: rechnet nur die Regeln aus HALT_FREIGABE, entscheidet über
# denselben `entscheide_weitergabe` (Papier gilt als angefasst), hält nie an.
# ---------------------------------------------------------------------------

def test_uebersicht_halt_regeln_nur_freigegebene(tmp_path):
    import test_docwacht_bauplan_waechter as tw
    tw.paar(tmp_path, PAPIER_ORDNER, haupt_status="✅", welle_status="✅")
    h_path = tmp_path / PAPIER_ORDNER / tw.HAUPT
    h_path.write_text(tw.doppelte_zeile(tw.haupt_text("✅")), encoding="utf-8")
    _plan_halt_fehler(tmp_path, "BAUPLAN_R4.md")          # R4 (Vision vor Hans-Übersicht)
    root = str(tmp_path)
    ue = wd.uebersicht_halt_regeln(root)
    assert ue["freigabe"] == wd.HALT_FREIGABE and ue["fehler"] == []
    assert ue["plaene"] == 3 and ue["voll_geprueft"] == []
    haupt_rel = "%s/%s" % (PAPIER_ORDNER, tw.HAUPT)
    r4_rel = "%s/BAUPLAN_R4.md" % PAPIER_ORDNER
    # #6065 Hans 2027-01-01: R7 bleibt Befund, aber kein haltender Plan.
    assert set(ue["haltende_plaene"]) == {r4_rel}, ue["haltende_plaene"]
    assert haupt_rel not in ue["haltende_plaene"]
    regeln_r4 = {wd.freigabe_kennung(b) for b in ue["haltende_plaene"][r4_rel]}
    assert regeln_r4 <= set(wd.HALT_FREIGABE) and "R4" in regeln_r4
    assert "R7" not in ue["je_regel"] and ue["je_regel"]["R4"] == 1
    # Nur freigegebene Regeln: leere Freigabe → nichts würde anhalten.
    leer = wd.uebersicht_halt_regeln(root, freigabe=())
    assert leer["haltende_plaene"] == {} and leer["je_regel"] == {}
    # Eine Regel ohne Schnell-Prüfung wird voll gerechnet und benannt (nicht still).
    r5 = wd.uebersicht_halt_regeln(root, freigabe=("R5",))
    assert r5["voll_geprueft"] == ["R5"]
    assert all(b["regel"] == "R5" for bs in r5["haltende_plaene"].values() for b in bs)
    assert wd.uebersicht_zeile(ue).startswith(
        "1 von 3 aktiven Plänen würden beim Anfassen anhalten")


def test_uebersicht_unlesbarer_plan_bricht_nicht_ab(tmp_path, monkeypatch):
    _plan_halt_fehler(tmp_path, "BAUPLAN_A.md")
    _plan_halt_fehler(tmp_path, "BAUPLAN_B.md")
    echt = wd._r4

    def r4(text, pfad):
        if pfad.endswith("BAUPLAN_A.md"):
            raise wd.KernFehler("kaputt")
        return echt(text, pfad)
    monkeypatch.setitem(wd._UEBERSICHT_EIGEN, "R4", r4)
    ue = wd.uebersicht_halt_regeln(str(tmp_path))
    assert [rel for rel, _ in ue["fehler"]] == ["%s/BAUPLAN_A.md" % PAPIER_ORDNER]
    assert "%s/BAUPLAN_B.md" % PAPIER_ORDNER in ue["haltende_plaene"]
    assert "1 Plan/Pläne nicht geprüft" in wd.uebersicht_zeile(ue)


# ---------------------------------------------------------------------------
# Nachbesserung Audit R1 — Lade-/Fassungsfehler des Kerns an allen Halt-Stellen
# (E6: laute `[DOCWACHT] ⚠`-Zeile, kein Halt, Exit wie ohne Halt)
# ---------------------------------------------------------------------------

def _kern_stellen():
    """Alle drei Halt-Stellen mit eigenem Lade-Zustand (Datei + Zwischenspeicher)."""
    import brief_preflight as _bp
    return [kontra, gc, _bp]


@pytest.fixture(params=["datei_fehlt", "aeltere_fassung", "syntaxfehler"])
def kern_laedt_nicht(request, monkeypatch, tmp_path):
    """Drei Ladefehler-Lagen: Kern-Datei fehlt (FileNotFoundError), ältere
    Fassung ohne `docwacht_tor` (getattr-Prüfung) bzw. Kern-Datei mit
    Syntaxfehler (Plan E6; Audit-Befund Haiku: `SyntaxError: '(' was never
    closed` darf die Halt-Stelle nicht abbrechen). Hermetisch: die Kern-Datei
    jeder Stelle zeigt auf eine Temp-Datei, der Zwischenspeicher ist leer."""
    if request.param == "datei_fehlt":
        ziel = str(tmp_path / "gibt_es_nicht" / "docwacht_bauplan_waechter.py")
    elif request.param == "syntaxfehler":
        ziel = str(tmp_path / "kaputte_klammer.py")
        with open(ziel, "w", encoding="utf-8") as fh:
            fh.write("X = (\n")          # SyntaxError: '(' was never closed
    else:
        ziel = str(tmp_path / "alt_docwacht.py")
        with open(ziel, "w", encoding="utf-8") as fh:
            fh.write("HALT_PRAEFIX = '[DOCWACHT] HALT'\n")
    for mod in _kern_stellen():
        monkeypatch.setattr(mod, "_DOCWACHT_KERN_DATEI", ziel)
        monkeypatch.setattr(mod, "_DOCWACHT_KERN_LOKAL", None)
    return request.param


def _laut(zeilen):
    treffer = [z.lstrip() for z in zeilen
               if z.lstrip().startswith("[DOCWACHT] ⚠")]
    assert len(treffer) == 1, zeilen
    assert "kein Halt" in treffer[0] and "nicht ladbar" in treffer[0]
    assert not any(HALT_PRAEFIX in z for z in zeilen), zeilen


def test_kontra_run_kern_ladefehler_laeuft_weiter(tmp_path, monkeypatch,
                                                  kern_laedt_nicht):
    plan = _plan_halt_fehler(tmp_path)  # würde mit Kern halten
    gesehen = []

    def fake_run(*a, **k):
        gesehen.append(a)
        return types.SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"findings": [{"run_status": "ok",
                                             "raw_output": "## KONTRA-BEFUND\n"
                                             "Bauteil A -> streichen - Beleg: scripts/a.py:10"}]}),
            stderr="")
    monkeypatch.setattr(kontra.subprocess, "run", fake_run)
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        rc = kontra.run(_run_args(plan))
    assert rc == 0, err.getvalue()
    assert gesehen, "Lauf geht ohne Wächter wie heute weiter"
    _laut(err.getvalue().splitlines())


def test_kontra_treue_kern_ladefehler_laeuft_weiter(tmp_path, monkeypatch,
                                                    kern_laedt_nicht):
    plan = _plan_halt_fehler(tmp_path)
    rc, gesehen, err, _out = _treue_lauf(monkeypatch, tmp_path, plan)
    assert rc == 0, err
    assert gesehen, "Treue-Lauf geht ohne Wächter wie heute weiter"
    _laut(err.splitlines())


def test_gegencheck_plan_kern_ladefehler_ohne_halt(tmp_path, monkeypatch,
                                                   capsys, kern_laedt_nicht):
    plan = _plan_halt_fehler(tmp_path)
    erreicht = {"pruefkarte": False}

    def spion_karte(*a, **k):
        erreicht["pruefkarte"] = True
        raise RuntimeError("probe-karte")
    monkeypatch.setattr(gc, "_pruefkarte", spion_karte)
    rc = gc.cmd_check(_gc_args(plan))
    out, err = capsys.readouterr()
    assert erreicht["pruefkarte"] is True, "Prüfer-Wahl wird erreicht (kein Halt)"
    assert rc == gc.EX_RUN_ERROR  # Exit aus dem Karten-Spion, nicht aus dem Wächter
    _laut(err.splitlines())


def test_brief_preflight_punkt20_kern_ladefehler_bedingt(lock_tmp,
                                                         kern_laedt_nicht):
    tmp_path, datei_rel = lock_tmp
    _eintrag_merken(tmp_path, _golden_entry(tmp_path, claimed_files=[datei_rel]))
    rc, reihe20, _az = _p20("x\n", _read_entry(tmp_path))
    assert reihe20[1] == bp._SC_BEDINGT, reihe20
    assert "[DOCWACHT] ⚠" in reihe20[3] and "kein Halt" in reihe20[3]
    assert "Aufruf-Fehler" not in reihe20[3]


# ---------------------------------------------------------------------------
# Nachbesserung Audit R2 — Kern per Dateipfad aus dem eigenen scripts-Ordner,
# nie ein fremdes `sys.modules["docwacht_bauplan_waechter"]`
# ---------------------------------------------------------------------------

def _fremd_modul():
    fremd = types.ModuleType("docwacht_bauplan_waechter")
    fremd.docwacht_tor = lambda *a, **k: ("halt", ["FREMD-HALT"])
    fremd.HALT_PRAEFIX = "FREMD"
    fremd.uebersicht_halt_regeln = lambda *a, **k: {"fremd": True}
    return fremd


def test_fremdes_sys_modules_modul_wird_nicht_benutzt(monkeypatch):
    """Ein in `sys.modules` eingesetztes Fremdmodul mit eigenem `docwacht_tor`
    wird an allen vier Tor-Stellen NICHT benutzt; der Kern kommt aus der Datei
    im eigenen scripts-Ordner."""
    monkeypatch.setitem(sys.modules, "docwacht_bauplan_waechter", _fremd_modul())
    eigene_datei = os.path.join(_ROOT, "scripts", "docwacht_bauplan_waechter.py")
    for mod in _kern_stellen():
        monkeypatch.setattr(mod, "_DOCWACHT_KERN_LOKAL", None)
        assert os.path.samefile(mod._DOCWACHT_KERN_DATEI, eigene_datei), mod
        kern = mod._docwacht_kern_lokal()
        assert kern is not sys.modules["docwacht_bauplan_waechter"], mod
        assert os.path.samefile(kern.__file__, eigene_datei), mod
        assert kern.docwacht_tor is not sys.modules["docwacht_bauplan_waechter"].docwacht_tor
        assert kern.__name__ == "_docwacht_kern_lokal"


def test_fremdes_sys_modules_modul_graph_und_reno(monkeypatch):
    import graph_prototype_w_graph2 as gp
    # Die zweite Lade-Stelle (alter Sitzungs-Start) entfiel mit W-ABBAU-4B (#1003).
    monkeypatch.setitem(sys.modules, "docwacht_bauplan_waechter", _fremd_modul())
    for mod in (gp,):
        monkeypatch.setattr(mod, "_DOCWACHT_KERN_LOKAL", None)
        kern = mod._docwacht_kern_lokal()
        assert kern is not sys.modules["docwacht_bauplan_waechter"], mod
        assert kern.HALT_PRAEFIX == HALT_PRAEFIX
    monkeypatch.setattr(gp, "_DOCWACHT_KERN_LOKAL", None)
    assert gp._docwacht_halt_praefix() == HALT_PRAEFIX          # nicht "FREMD"
    assert gp._plandoc_waechter_modul().__name__ == "_docwacht_kern_lokal"


def test_kern_wird_je_prozess_einmal_geladen():
    for mod in _kern_stellen():
        assert mod._docwacht_kern_lokal() is mod._docwacht_kern_lokal()


@pytest.mark.parametrize("lage", ["datei_fehlt", "aeltere_fassung"])
def test_graph_praefix_ladefehler_laut_ohne_halt(monkeypatch, tmp_path, capsys, lage):
    import graph_prototype_w_graph2 as gp
    if lage == "datei_fehlt":
        ziel = str(tmp_path / "nix" / "docwacht_bauplan_waechter.py")
    else:
        ziel = str(tmp_path / "alt.py")
        with open(ziel, "w", encoding="utf-8") as fh:
            fh.write("X = 1\n")
    monkeypatch.setattr(gp, "_DOCWACHT_KERN_DATEI", ziel)
    monkeypatch.setattr(gp, "_DOCWACHT_KERN_LOKAL", None)
    assert gp._docwacht_halt_praefix() is None
    err = capsys.readouterr().err
    assert "[VORFELD-DOCWACHT] ⚠" in err and "nicht ladbar" in err


def test_fehler_der_modul_ausfuehrung_ist_ein_ladefehler(monkeypatch, tmp_path):
    """Jede Ausnahme der Modul-Ausfuehrung ist ein LADEFEHLER (E6): laute
    `nicht_geprueft`-Zeile, kein Absturz - und kein halb geladener Kern im
    Zwischenspeicher."""
    ziel = tmp_path / "kaputt.py"
    ziel.write_text("raise RuntimeError('kern kaputt')\n", encoding="utf-8")
    for mod in _kern_stellen():
        monkeypatch.setattr(mod, "_DOCWACHT_KERN_DATEI", str(ziel))
        monkeypatch.setattr(mod, "_DOCWACHT_KERN_LOKAL", None)
        ergebnis, zeilen = mod._docwacht_tor_sicher()
        assert ergebnis == "nicht_geprueft", zeilen
        _laut(zeilen)
        assert "RuntimeError: kern kaputt" in zeilen[0], zeilen
        assert mod._DOCWACHT_KERN_LOKAL is None


def _stellen_id(mod):
    return mod.__name__


@pytest.mark.parametrize("mod", _kern_stellen(), ids=_stellen_id)
def test_feldloses_gate_vorflug_beim_laden_ist_nicht_geprueft(mod, monkeypatch):
    """Audit-Befund GPT-6.1-sol: ein feldloses `gate_vorflug` in `sys.modules`
    laesst den Kern beim Laden mit AttributeError abbrechen
    (`docwacht_bauplan_waechter.py:56`, `:75-76`) - ein Ladefehler (E6), kein
    Absturz der Halt-Stelle. `sys.modules` wird danach wiederhergestellt."""
    import gate_vorflug
    echt = sys.modules["gate_vorflug"]
    assert echt is gate_vorflug
    monkeypatch.setitem(sys.modules, "gate_vorflug",
                        types.ModuleType("gate_vorflug"))
    monkeypatch.setattr(mod, "_DOCWACHT_KERN_LOKAL", None)
    try:
        ergebnis, zeilen = mod._docwacht_tor_sicher()
    finally:
        sys.modules["gate_vorflug"] = echt
    assert sys.modules["gate_vorflug"] is echt
    assert ergebnis == "nicht_geprueft", zeilen
    _laut(zeilen)
    assert "AttributeError" in zeilen[0], zeilen
    assert "ZIELFADEN_PFLICHT_MARKER" in zeilen[0], zeilen
    assert mod._DOCWACHT_KERN_LOKAL is None


@pytest.mark.parametrize("mod", _kern_stellen(), ids=_stellen_id)
def test_logikfehler_aus_docwacht_tor_laeuft_zum_aufrufer(mod, monkeypatch):
    """Der Aufruf von `docwacht_tor` bleibt eng: ein Logikfehler AUS dem Kern
    (hier RuntimeError) geht unveraendert zum Aufrufer, nicht in die
    Lade-Zeile."""
    kern = mod._docwacht_kern_lokal()

    def kaputt(*a, **k):
        raise RuntimeError("kern-logik kaputt")
    monkeypatch.setattr(kern, "docwacht_tor", kaputt)
    with pytest.raises(RuntimeError, match="kern-logik kaputt"):
        mod._docwacht_tor_sicher("plan.md", "plan_pruefung")
