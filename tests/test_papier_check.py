#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer die Dateinamen-Grenze in `papier_check.LINK_RE`
(Mini-Welle W-TESTGATE-T5-E4-P1-1, T5-Bauplan).

`LINK_RE` liest den PFAD-Teil eines Markdown-Links auf `.md`/`.svg` - auch bei
Anker (`#`), Query (`?`), Titel (`" ..."`) oder umschliessenden `<...>`. Die
Lookahead-Grenze direkt hinter dem Ziel stellt sicher, dass das Muster dort
endet: `](y.md.bak)` ist kein Link auf `y.md` mehr (der Doc-Tor-Check A meldete
dafuer sonst einen falschen toten Link).
"""

import os
import sys

import pytest

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO, "scripts"))

import papier_check as rdc  # noqa: E402


def test_link_re_dateinamen_grenze_negativ():
    """`.md.bak`/`.svg.bak` sind keine Ziele mehr."""
    assert rdc.LINK_RE.findall("](y.md.bak)") == []
    assert rdc.LINK_RE.findall("](x.svg.bak)") == []


@pytest.mark.parametrize("text, erwartet", [
    ("](y.md)", ["y.md"]),
    ("](y.md#a)", ["y.md"]),
    ("](y.md?q)", ["y.md"]),
    ('](y.md "t")', ["y.md"]),
    ("](<y.md>)", ["y.md"]),
    ("](pfad/x.svg)", ["pfad/x.svg"]),
])
def test_link_re_dateinamen_grenze_positiv(text, erwartet):
    assert rdc.LINK_RE.findall(text) == erwartet

# ===========================================================
# Check K — Sauberkeit der Bauplan-Hans-Übersicht + Kopfzeile
# (aus 8e484c424, Beweg-Name heute Papier-Check; Reha E2b W-E2:
#  Namens-Norm papier_check, D6 ohne base-Tor)
# ===========================================================
import papier_check as rdc  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_PAPIER = os.path.normpath(_ort_wurzeln.papier_basis())  # Papier-Ort (#3544)
_BAUPLAN_PFAD = os.path.join(_PAPIER, _ort_wurzeln.REL_VORHABEN, "bau-system", "1500-t", "BAUPLAN_TEST_K.md")


def _k_befunde(text):
    return rdc.check_k(_BAUPLAN_PFAD, text, repo_root=_PAPIER)


def _kopf(label, gezitet, extra="", stand="2026-10-04"):
    """Eine Kopfzeile in einer der beiden belegten Formen."""
    if gezitet:
        return f"> **{label}:** set-x · **Stand:** {stand}{extra}"
    return f"**Stand:** {stand} · **Konzept:** [K](k.md) · **{label}:** set-x{extra}"


def _doc(kopf, folge="", rest=""):
    return f"# BAUPLAN — Test\n\n{kopf}\n{folge}\n## Abschnitt\n\n{rest}\n"


_LABEL_FORM = [("Bearbeiter", True), ("Bearbeiter", False), ("Owner", True), ("Owner", False)]


@pytest.mark.parametrize("label, gezitet", _LABEL_FORM)
def test_check_k_sauberer_kopf_kein_befund(label, gezitet):
    assert _k_befunde(_doc(_kopf(label, gezitet))) == []


@pytest.mark.parametrize("label, gezitet", _LABEL_FORM)
def test_check_k_regel_1a_br_loest_genau_einen_befund_aus(label, gezitet):
    b = _k_befunde(_doc(_kopf(label, gezitet, extra=" <br> mehr")))
    assert [x["detail"] for x in b if "Zeilenumbruch" in x["detail"]] != []
    assert len(b) == 1 and b[0]["zeile"] == 3


@pytest.mark.parametrize("label, gezitet", _LABEL_FORM)
def test_check_k_regel_1b_fortsetzung_loest_genau_einen_befund_aus(label, gezitet):
    if gezitet:
        folge = "\n> **Klasse:** X · **Zone:** Y"
    else:
        folge = "\n**Klasse:** X · **Zone:** Y"
    b = _k_befunde(_doc(_kopf(label, gezitet), folge=folge))
    assert len(b) == 1 and "fortgesetzt" in b[0]["detail"] and b[0]["zeile"] == 5


@pytest.mark.parametrize("label, gezitet", _LABEL_FORM)
def test_check_k_regel_2_datum_in_fremder_zelle_loest_genau_einen_befund_aus(label, gezitet):
    b = _k_befunde(_doc(_kopf(label, gezitet, extra=" · **Klasse:** X 2026-01-02")))
    assert len(b) == 1 and "Nicht-`Stand:`" in b[0]["detail"] and b[0]["zeile"] == 3


@pytest.mark.parametrize("label, gezitet", _LABEL_FORM)
def test_check_k_spaeteres_zitat_nach_erster_h2_zaehlt_nicht(label, gezitet):
    zitat = _kopf(label, gezitet, extra=" <br> mehr")
    assert _k_befunde(_doc("(kein Kopf)", rest=zitat)) == []


def test_check_k_fehlender_kopf_ohne_praesenz_befund():
    assert _k_befunde("# BAUPLAN — Test\n\nText ohne Kopf.\n\n## Abschnitt\n") == []


def test_check_k_kopf_im_codeblock_vor_h2_zaehlt_nicht():
    text = "# BAUPLAN — Test\n\n```\n> **Bearbeiter:** x <br> y\n```\n\n## Abschnitt\n"
    assert _k_befunde(text) == []


@pytest.mark.parametrize("symbol", ["🧭", "⬆"])
def test_check_k_navigation_vor_echtem_kopf(symbol):
    nav = f"> {symbol} **Bearbeiter:** x · **Memo:** [M_2026-10-01](M_2026-10-01.md)"
    text = _doc(nav + "\n\n" + _kopf("Bearbeiter", False, " · **Klasse:** 2026-01-02"))
    b = _k_befunde(text)
    assert rdc._kopfzeile_index(text) == 4
    assert len(b) == 1 and b[0]["zeile"] == 5


@pytest.mark.parametrize("link", [
    "[MEMO_2026-10-01](MEMO_2026-10-01.md)",
    '[2026-10-01](<memo_2026-10-01.md> "2026-10-01")',
    "[2026-10-01](dir_(2026-10-01)/memo.md)",
    "[M · 2026-10-01](memo_2026-10-01.md)",
])
def test_check_k_datum_nur_in_markdown_link_kein_kopfdatum(link):
    assert _k_befunde(_doc(_kopf("Bearbeiter", False) + f" · **Memo:** {link}")) == []


def test_check_k_link_darf_echtes_datum_nicht_verdecken():
    b = _k_befunde(_doc(_kopf("Bearbeiter", False) +
                       " · **Memo:** [2026-01-01](m.md) beschlossen 2026-02-02"))
    assert len(b) == 1 and "2026-02-02" in b[0]["detail"]
    assert "2026-01-01" not in b[0]["detail"]


@pytest.mark.parametrize("pfad", [
    "plan/protokolle/PROT_2026-09-23_set-r.md",   # Pfad mit `/`
    "PROT_2026-09-23_set-r.md",                   # nackter Dateiname mit Endung
    "tests\\test_papier_check.py",              # Windows-Pfad mit `\`
])
def test_check_k_datum_nur_in_inline_code_pfad_kein_kopfdatum(pfad):
    assert _k_befunde(_doc(_kopf("Bearbeiter", False) +
                           f" · **Konzept:** — (Befund aus `{pfad}`)")) == []


def test_check_k_inline_code_pfad_darf_echtes_datum_nicht_verdecken():
    b = _k_befunde(_doc(_kopf("Bearbeiter", False) +
                        " · **Herkunft:** Hans-Frage 2026-10-01 "
                        "(`plan/protokolle/PROT_2026-09-27_set-r-6.md:30,34`)"))
    assert len(b) == 1 and "Nicht-`Stand:`" in b[0]["detail"]
    assert "2026-10-01" in b[0]["detail"]
    assert "2026-09-27" not in b[0]["detail"]


def test_check_k_inline_code_nur_datum_bleibt_kopfdatum():
    b = _k_befunde(_doc(_kopf("Bearbeiter", False) + " · **Klasse:** `2026-01-02`"))
    assert len(b) == 1 and "2026-01-02" in b[0]["detail"]


def test_check_k_orient_anzeige_form_kein_befund():
    kopf = ("**Stand:** 2026-09-24 (beide Anzeige-Defekte behoben, Merge ausstehend)"
            " · **Konzept:** — (Befund aus `plan/protokolle/PROT_2026-09-23_set-r.md`)"
            " · **Memo:** — · **Bearbeiter:** Set-R")
    assert _k_befunde(_doc(kopf)) == []


@pytest.mark.parametrize("gezitet", [False, True])
@pytest.mark.parametrize("stand_zuerst", [False, True])
def test_check_k_stand_und_bearbeiter_getrennt(gezitet, stand_zuerst):
    prefix = "> " if gezitet else ""
    stand = prefix + "**Stand:** 2026-10-04 · **Klasse:** 2"
    bearbeiter = prefix + "**Konzept:** [K](k.md) · **Bearbeiter:** x"
    kopf = "\n".join([stand, bearbeiter] if stand_zuerst else [bearbeiter, stand])
    text = _doc(kopf)
    b = _k_befunde(text)
    assert rdc._kopfzeile_index(text) == 2
    assert len(b) == 1 and "fortgesetzt" in b[0]["detail"] and b[0]["zeile"] == 4


@pytest.mark.parametrize("folge", [
    "**Wichtig** ist die Erklärung · kein Metadatenfeld.",
    "**Wichtig: keine Kopfzelle** · nur ein fett gesetzter Satz.",
    "> **Wichtig: keine Kopfzelle** · nur ein fett gesetzter Satz.",
    "> **Wichtig** ist die Erklärung · kein Metadatenfeld.",
    "> 🧭 **Konzept:** [K](k.md) · **Bearbeiter:** x",
    "> ⬆ **Konzept:** [K](k.md) · **Bearbeiter:** x",
    "## Abschnitt · **Klasse:** 2",
])
def test_check_k_fett_und_mittelpunkt_allein_keine_fortsetzung(folge):
    assert _k_befunde(_doc(_kopf("Bearbeiter", False), folge)) == []


def test_check_k_bilanz_execute_form():
    text = ("# BAUPLAN\n"
            "> 🧭 **Konzept:** entfällt · **Memo:** [MEMO_2026-09-26](MEMO_2026-09-26.md) · **Bearbeiter:** x\n"
            "\n---\n\n"
            "**Stand:** 2026-09-26 · **Memo:** [Befund](MEMO_2026-09-26.md) · **Bearbeiter:** x\n"
            "\n## Abschnitt\n")
    assert rdc._kopfzeile_index(text) == 5
    assert _k_befunde(text) == []


def test_check_k_docarchiv_w10_form():
    text = ("# BAUPLAN\n\n> ⬆ [Plan](plan.md)\n\n"
            "**Stand:** 2026-10-02 · Fassung 2 · A+B gebaut\n"
            "**Konzept:** [K](k.md) · **Memo:** [MEMO_2026-10-01](MEMO_2026-10-01.md) · **Bearbeiter:** x\n"
            "\n## Abschnitt\n")
    b = _k_befunde(text)
    assert rdc._kopfzeile_index(text) == 4
    assert len(b) == 1 and b[0]["zeile"] == 6 and "fortgesetzt" in b[0]["detail"]


def test_check_k_skills_kern_form():
    text = ("# BAUPLAN\n\n> ⬆ [Plan](plan.md)\n\n"
            "**Welle:** W-1 · **Initiative:** SYS-1 · **Bearbeiter:** x\n"
            "**Stand:** 2026-07-24 (gebaut) · **Klasse 2**\n"
            "**Eltern-Bauplan:** [B](b.md) · **Konzept:** [K](k.md)\n"
            "\n## Abschnitt\n")
    b = _k_befunde(text)
    assert rdc._kopfzeile_index(text) == 4
    assert [x["zeile"] for x in b] == [6, 7]
    assert all("fortgesetzt" in x["detail"] for x in b)


def test_check_k_owner_altform_status_kopf_bleibt_erkannt():
    b = _k_befunde(_doc("> **Status: gebaut (2026-07-03).** Owner: Set-R."))
    assert len(b) == 1 and "2026-07-03" in b[0]["detail"]


def test_check_k_datum_und_br_auch_in_kopf_fortsetzung():
    b = _k_befunde(_doc("**Stand:** 2026-10-04 · Fassung 1",
                        "**Bearbeiter:** x · **Herkunft:** 2026-09-01 <br> y"))
    assert len(b) == 3 and all(x["zeile"] == 4 for x in b)


def test_check_k_navigation_allein_kein_kopf():
    assert _k_befunde(_doc("> 🧭 **Bearbeiter:** x · **Datum:** 2026-01-01 <br>")) == []


def test_check_k_fett_gesetzter_satz_kein_stand_anker():
    assert _k_befunde(_doc("**Stand: 2026-01-01 ist nur Prosa** · mehr Text")) == []


def test_d6_check_k_laeuft_nicht_in_run_und_gate():
    """D6 (Reha E2b, Plan 2.1): `check_k` kommt als Funktion zurück, aber das
    Landen-Tor `papier_check --gate` hängt ihn NICHT wieder ein — keine
    Doppelmeldung neben der Docwacht; der Docwacht-Kern ruft ihn."""
    import inspect
    import papier_check
    assert callable(papier_check.check_k)
    assert "check_k" not in inspect.getsource(papier_check.run)


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_ort_aktive_docs_kommen_aus_papier_root(tmp_path, monkeypatch):
    """Faengt: papier_check scannt trotz KS_PAPIER_ROOT die Papiere im Code-Baum."""
    from pathlib import Path
    from _ort_hilfe import REPO, frisch, ohne_orte
    ohne_orte(monkeypatch)
    doc = tmp_path / "docs" / "vorhaben" / "bau-system" / "1500-t" / "BAUPLAN_Ort.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# Ort\n", encoding="utf-8")
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/papier_check.py")
    assert [Path(p) for p in modul.aktive_docs()] == [doc]
    assert Path(modul.OC_PIN).is_relative_to(REPO)


def _getrennte_ablage(tmp_path, monkeypatch):
    """KS_PAPIER_ROOT auf eine Ablage ohne `regeln/` und ohne Git; Arbeitsverzeichnis = Repo."""
    from _ort_hilfe import REPO, frisch, ohne_orte
    ohne_orte(monkeypatch)
    ablage = tmp_path / "ablage"
    (ablage / "docs" / "vorhaben").mkdir(parents=True)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(ablage))
    monkeypatch.chdir(REPO)
    return REPO, frisch(monkeypatch, "scripts/papier_check.py")


def test_ort_titelquelle_kommt_aus_dem_arbeitsbaum(tmp_path, monkeypatch):
    """Faengt: die Titelquelle unter `regeln/` folgt der Papierablage und gilt als unlesbar."""
    from pathlib import Path
    repo, modul = _getrennte_ablage(tmp_path, monkeypatch)
    assert Path(modul.TITEL_QUELLE) == repo / "regeln" / "disziplin_kern_titel.txt"
    erg = modul.check_disziplin_drift(live_hook=str(tmp_path / "fehlt.sh"), run_opencode=False)
    assert erg["titel_n"].get("titel.txt") == modul.DISZIPLIN_TITEL_ERWARTET
    assert not [b for b in erg["portable"] if b["datei"] == "titel.txt"]


@pytest.mark.parametrize("aufruf", ["f6_gh_abruf", "offene_tickets_vollstaendig"])
def test_ort_gh_laeuft_im_arbeitsbaum_nie_in_der_papierablage(tmp_path, monkeypatch, aufruf):
    """Faengt: `gh` startet in der Papierablage ohne Git und findet kein Repository."""
    from pathlib import Path
    from types import SimpleNamespace
    repo, modul = _getrennte_ablage(tmp_path, monkeypatch)
    orte = []

    def lauf(_argv, **kw):
        orte.append(Path(kw["cwd"]))
        return SimpleNamespace(returncode=0, stdout="[]", stderr="")
    monkeypatch.setattr(modul, "subprocess", SimpleNamespace(run=lauf, DEVNULL=None))
    assert getattr(modul, aufruf)() == []
    assert orte == [repo]


def test_ort_papiere_folgen_dem_arbeitsbaum_nicht_dem_code_baum(tmp_path, monkeypatch):
    """Faengt: ohne KS_PAPIER_ROOT bleibt die Papier-Wurzel am Code-Baum des Pruefers haengen."""
    from pathlib import Path
    from _ort_hilfe import REPO, frisch, ohne_orte
    ohne_orte(monkeypatch)
    doc = tmp_path / "docs" / "vorhaben" / "bau-system" / "1500-t" / "BAUPLAN_Ort.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# Ort\n", encoding="utf-8")
    monkeypatch.setenv("REPO_ROOT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/papier_check.py")
    assert [Path(p) for p in modul.aktive_docs()] == [doc]
    assert Path(modul.OC_PIN).is_relative_to(REPO)


# --- O6 (Ticket #4090): Kern-Anker statt Zeilennummer --------------------------------------
# Fixtures werden zur Laufzeit gebaut, damit diese Datei selbst keinen Zeilen-Anker traegt.
_KERN = "AGENTS" + ".md"
_KERN_TEXT = "# Kern\n## Halte-Liste\n- **Go nur am echten Halt.** Regeltext\n"


def _kern_baum(tmp_path, inhalt, ordner="regeln"):
    """Mini-Arbeitsbaum: Kern-Datei + eine lebende Datei mit `inhalt`."""
    (tmp_path / _KERN).write_text(_KERN_TEXT, encoding="utf-8")
    ziel = tmp_path / ordner / "regel_x.md"
    ziel.parent.mkdir(parents=True)
    ziel.write_text(inhalt, encoding="utf-8")
    return tmp_path


def test_o6_zeilenanker_gemeldet(tmp_path):
    """Faengt: ein Zeilen-Anker der Kern-Datei in einer lebenden Datei bleibt unbemerkt."""
    root = _kern_baum(tmp_path, f"Regel steht in `{_KERN}:83` (Seite 83).\n")
    anzahl, befunde = rdc.run_kernanker(root=str(root))
    assert anzahl >= 2
    assert len(befunde) == 1
    b = befunde[0]
    assert (b["check"], b["datei"], b["zeile"]) == ("O6", "regeln/regel_x.md", 1)
    assert "Reparatur" in b["detail"] and "§" in b["detail"]


def test_o6_abschnitt_unbekannt(tmp_path):
    """Faengt: ein Verweis auf einen Abschnitt, den die Kern-Datei nicht hat (Tippfehler/abgeloest)."""
    root = _kern_baum(tmp_path, f"Siehe `{_KERN}` §„Gibt es nicht“ und {_KERN} §„Halte Liste“.\n")
    _, befunde = rdc.run_kernanker(root=str(root))
    assert len(befunde) == 2
    assert all(b["check"] == "O6" for b in befunde)
    assert "Gibt es nicht" in befunde[0]["detail"]
    assert "„Halte-Liste“" in befunde[1]["detail"]          # aehnlichster gueltiger Name wird genannt


def test_o6_gueltiger_abschnitt_still(tmp_path):
    """Gegenprobe: gueltige Namen (Ueberschrift, fetter Anfang mit/ohne Punkt, Vorlage) -> kein Befund."""
    root = _kern_baum(tmp_path, (
        f"{_KERN} §„Halte-Liste“\n`{_KERN}` §„Go nur am echten Halt“\n"
        f"`{_KERN}` §„Go nur am echten Halt.“\n`{_KERN}` §„<Name>“\n"))
    _, befunde = rdc.run_kernanker(root=str(root))
    assert befunde == []


def test_o6_commit_gepinnt_ausgenommen(tmp_path):
    """Gegenprobe: ein Anker mit Commit-Pin ist wahr und bleibt still; ohne Pin wird er gemeldet."""
    root = _kern_baum(tmp_path, f"alter Wortlaut (`{_KERN}:80 @ b57825692b`)\nneu `{_KERN}:80`\n")
    _, befunde = rdc.run_kernanker(root=str(root))
    assert [b["zeile"] for b in befunde] == [2]


def test_o6_archiv_ordner_ausgenommen(tmp_path):
    """Gegenprobe: Archiv-/Veraltet-Ordner sind nicht lebend und werden nicht geprueft."""
    root = _kern_baum(tmp_path, "sauber\n")
    for ordner in ("_archive", "_veraltet"):
        alt = root / "regeln" / ordner / "alt.md"
        alt.parent.mkdir(parents=True)
        alt.write_text(f"{_KERN}:83\n", encoding="utf-8")
    _, befunde = rdc.run_kernanker(root=str(root))
    assert befunde == []


def test_o6_ohne_kerndatei_laut(tmp_path):
    """Faengt: fehlende Kern-Datei darf nie ein stilles Gruen sein (Werkzeug-Fehler)."""
    with pytest.raises(RuntimeError):
        rdc.run_kernanker(root=str(tmp_path))


def test_o6_cli_exit_2_bei_befund_0_ohne(tmp_path, monkeypatch):
    """Faengt: Exit-Vertrag SYS-TOR-EXITCODE-01 - Doc-Befund = 2, sauber = 0."""
    root = _kern_baum(tmp_path, f"`{_KERN}:83`\n")
    monkeypatch.setattr(rdc, "WORKSPACE_ROOT", str(root))
    assert rdc.main(["--kernanker"]) == 2
    (root / "regeln" / "regel_x.md").write_text("sauber\n", encoding="utf-8")
    assert rdc.main(["--kernanker"]) == 0


def test_o6_unlesbare_datei_werkzeugfehler(tmp_path, monkeypatch, capsys):
    """Faengt: eine nicht-UTF-8-Datei im lebenden Bereich wurde still uebersprungen und als geprueft gezaehlt."""
    root = _kern_baum(tmp_path, "sauber\n")
    (root / "regeln" / "kaputt.md").write_bytes(b"\xff\xfe\x80 kaputt")
    anzahl, befunde = rdc.run_kernanker(root=str(root))
    assert anzahl == 2  # unlesbare Datei zaehlt nicht als geprueft
    assert len(befunde) == 1 and befunde[0]["check"] == "Ausfall"
    assert "kaputt.md" in befunde[0]["detail"]
    monkeypatch.setattr(rdc, "WORKSPACE_ROOT", str(root))
    # W13-C2 E4: Ausfall bleibt von einem echten Fund (2) getrennt.
    assert rdc.main(["--kernanker"]) == 3
    assert "kaputt.md" in capsys.readouterr().out


def test_o6_wortgrenze_links(tmp_path):
    """Faengt: `fremd-<Kern>:83` / `x_<Kern>:83` zaehlten als Zeilen-Anker der eigenen Kern-Datei.

    Abweichung (Audit O6 Runde 2): `x/<Kern>:83` ist ein Pfad-Praefix und zaehlt wieder
    (siehe test_o6_relativer_pfad_gemeldet)."""
    root = _kern_baum(tmp_path, f"fremd-{_KERN}:83\nx_{_KERN}:83\n(`{_KERN}:83`)\n")
    _, befunde = rdc.run_kernanker(root=str(root))
    assert [b["zeile"] for b in befunde] == [3]


def test_o6_relativer_pfad_gemeldet(tmp_path):
    """Faengt: `../<Kern>:83` / `regeln/../<Kern>:83` (Pfad-Praefix) wurden nicht gemeldet."""
    root = _kern_baum(tmp_path, f"../{_KERN}:83\nregeln/../{_KERN}:83\nEntwurf-{_KERN}:5\n")
    _, befunde = rdc.run_kernanker(root=str(root))
    assert [b["zeile"] for b in befunde] == [1, 2]


def test_o6_pin_grossbuchstaben_hex(tmp_path):
    """Faengt: ein Commit-Pin mit Grossbuchstaben-Hex wurde nicht als Pin erkannt (falscher Befund)."""
    root = _kern_baum(tmp_path, f"alt (`{_KERN}:80 @ B57825692B`)\n")
    _, befunde = rdc.run_kernanker(root=str(root))
    assert befunde == []


def test_gate_ausfall_eigener_code_fund_geht_vor(tmp_path, monkeypatch, capsys):
    """W13-C2: D-Prueferausfall ist kein Fund; echte Funde haben Vorrang."""
    import json
    import gate_vorflug
    plan = tmp_path / "BAUPLAN_X.md"
    text = "## Hans-Übersicht\n## Vision-Anker\n"
    monkeypatch.setattr(rdc, "DOCS", str(tmp_path))
    monkeypatch.setattr(rdc, "aktive_docs", lambda files=None: [str(plan)])
    monkeypatch.setattr(rdc, "check_f6", lambda: ("ok", "Probe", []))
    monkeypatch.setattr(rdc, "_abs_to_repo_rel", lambda *a, **k: f"{_ort_wurzeln.REL_VORHABEN}/bau-system/1500-t/BAUPLAN_X.md")
    monkeypatch.setattr(gate_vorflug, "zielfaden_tor_defekte", lambda *a: (["Ziel-Karte"], "git kaputt"))
    monkeypatch.setattr(gate_vorflug, "planform_tor_defekte", lambda *a: ([], None))
    plan.write_text(text, encoding="utf-8")
    # Pruefung selbst laeuft; nur Git-Antwort und der Pfad zur Papierablage sind ersetzt.
    for json_flag in ([], ["--json"]):
        assert rdc.main(["--gate", *json_flag]) == 3
        aus = capsys.readouterr()
        assert "git kaputt" in aus.out + aus.err and "Ziel-Karte" in aus.out + aus.err
        if json_flag:
            assert any(b["check"] == "Ausfall" for b in json.loads(aus.out))
        plan.write_text(text.replace("## Vision-Anker\n", ""), encoding="utf-8")
        assert rdc.main(["--gate", *json_flag]) == 2
        aus = capsys.readouterr()
        assert "git kaputt" in aus.out + aus.err and "Vision-Anker" in aus.out
        plan.write_text(text, encoding="utf-8")
    assert rdc.main(["--gate", "--files-from", str(tmp_path / "fehlt")]) == 3
    capsys.readouterr()
    def kaputt(**kwargs):
        raise RuntimeError("Pruefer kaputt")
    monkeypatch.setattr(rdc, "run", kaputt)
    assert rdc.main(["--gate"]) == 3
    assert "Pruefer kaputt" in capsys.readouterr().err


def test_ausfall_text_und_default_vertrag(tmp_path, monkeypatch, capsys):
    """W13-C2 Runde 2: Ausfall ist keine objektive A/D/H-Zahl; Melder bleibt main-treu."""
    ausfall = rdc._befund("Ausfall", "probe.md", None, "git kaputt")
    text = rdc.render_text(["probe.md"], [ausfall], [ausfall], [])
    assert "Ausfall" in text and "git kaputt" in text
    assert "objektive(r) Befund(e)" not in text
    assert "OK" not in text and "keine Befunde" not in text
    assert "0 Befund(e)" in text
    assert rdc.main(["--files-from", str(tmp_path / "fehlt")]) == 1
    capsys.readouterr()
    def kaputt(argv):
        raise RuntimeError("unerwartet kaputt")
    monkeypatch.setattr(rdc, "_main", kaputt)
    for argv in ([], ["--selftest"], ["--disziplin-drift"]):
        with pytest.raises(RuntimeError, match="unerwartet kaputt"):
            rdc.main(argv)
    for argv, code in ((["--gate"], 3), (["--kernanker"], 3), (["--gate-main"], 1)):
        assert rdc.main(argv) == code
        assert "Traceback" in capsys.readouterr().err


@pytest.mark.parametrize("json_flag", [[], ["--json"]])
@pytest.mark.parametrize("mit_fund", [False, True])
def test_kernanker_fund_neben_lesefehler(tmp_path, monkeypatch, capsys, json_flag, mit_fund):
    """W13-C2 E4: Lesefehler darf bewiesene Anker nicht verdecken, auch in JSON."""
    import json
    root = _kern_baum(tmp_path, f"`{_KERN}:83`\n" if mit_fund else "sauber\n")
    (root / "regeln" / "kaputt.md").write_bytes(b"\xff")
    monkeypatch.setattr(rdc, "WORKSPACE_ROOT", str(root))
    assert rdc.main(["--kernanker", *json_flag]) == (2 if mit_fund else 3)
    aus = capsys.readouterr()
    assert "kaputt.md" in aus.out
    if json_flag:
        befunde = json.loads(aus.out)
        assert any(b["check"] == "Ausfall" for b in befunde)
        assert any(b["check"] == "O6" for b in befunde) is mit_fund
    else:
        assert "Ausfall" in aus.out
        assert ("Reparatur" in aus.out) is mit_fund
        assert "🟢" not in aus.out


@pytest.mark.parametrize("json_flag", [[], ["--json"]])
@pytest.mark.parametrize("fall", ["papier", "f6"])
@pytest.mark.parametrize("mit_fund", [False, True])
def test_gate_fund_neben_ausnahme_im_zweiten_papier(
        tmp_path, monkeypatch, capsys, json_flag, fall, mit_fund):
    """W13-C2 E4: Gate sammelt Ausnahmen, Default wirft sie unveraendert."""
    import json
    gut = tmp_path / "BAUPLAN_Gut.md"
    kaputt = tmp_path / "BAUPLAN_Kaputt.md"
    gut.write_text("## Hans-Übersicht\n## Vision-Anker\n" +
                   ("[toter Link](fehlt.md)\n" if mit_fund else ""), encoding="utf-8")
    kaputt.write_text("## Hans-Übersicht\n## Vision-Anker\n", encoding="utf-8")
    monkeypatch.setattr(rdc, "DOCS", str(tmp_path))
    monkeypatch.setattr(rdc, "aktive_docs", lambda files=None: [str(kaputt), str(gut)])
    echt = rdc.check_a
    def pruefen(path, text):
        if fall == "papier" and path == str(kaputt):
            raise RuntimeError("Probe Papier kaputt")
        return echt(path, text)
    def f6():
        if fall == "f6":
            raise RuntimeError("Probe F6 kaputt")
        return "ok", "Probe", []
    monkeypatch.setattr(rdc, "check_a", pruefen)
    monkeypatch.setattr(rdc, "check_f6", f6)
    assert rdc.main(["--gate", *json_flag]) == (2 if mit_fund else 3)
    aus = capsys.readouterr()
    assert "Traceback" in aus.err and "kaputt" in aus.err
    assert "Ausfall" in aus.out
    if json_flag:
        befunde = json.loads(aus.out)
        assert any(b["check"] == "Ausfall" for b in befunde)
        assert any(b["check"] == "A" for b in befunde) is mit_fund
    else:
        assert ("fehlt.md" in aus.out) is mit_fund
    with pytest.raises(RuntimeError, match="Probe .* kaputt"):
        rdc.main([])


def test_o6_lebende_dateien_ohne_zeilenanker():
    """W13-C2 C18: Formfunde und Ausfall melden, Mindestumfang bleibt hart."""
    import warnings
    from ci_meldung import ausfall_warnung
    try:
        anzahl, befunde = rdc.run_kernanker(root=_REPO)
    except RuntimeError as exc:
        text = f"Kern-Anker nicht pruefbar: {exc}; haelt nicht an"
    else:
        assert anzahl > 50
        if not befunde:
            return
        text = "Kern-Anker: " + "\n".join(
            f"{b['datei']}:{b['zeile']} {b['detail']}" for b in befunde) + "; haelt nicht an"
    meldung = ausfall_warnung(text, annotation=False)
    warnings.warn(text + "\n" + meldung, UserWarning, stacklevel=2)


def test_kernanker_live_meldet_fund_neben_lesefehler(tmp_path, monkeypatch):
    """W13-C2 E4: der Live-Melder zeigt Funde trotz Lesefehler, Mindestmenge bleibt echt."""
    root = _kern_baum(tmp_path, f"`{_KERN}:83`\n")
    for nr in range(51):  # Gegenprobe fuer die stehende Mindestmenge > 50
        (root / "regeln" / f"sauber_{nr}.md").write_text("sauber\n", encoding="utf-8")
    (root / "regeln" / "kaputt.md").write_bytes(b"\xff")
    monkeypatch.setitem(globals(), "_REPO", str(root))
    with pytest.warns(UserWarning) as warnungen:
        test_o6_lebende_dateien_ohne_zeilenanker()
    text = "\n".join(str(w.message) for w in warnungen)
    assert "kaputt.md" in text and "Reparatur" in text
