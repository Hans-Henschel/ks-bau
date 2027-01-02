"""BF4-7: reale CLI-Gerueste und gemeinsame Leser (Claim-Git-Vergleich von Check K entfiel mit W-ABBAU-6)."""
import importlib
from pathlib import Path
import re
import subprocess
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (git bzw. Python-CLI gegen Fixture-Repos); die Datei wurde in W-ABBAU-4B nur wegen geloeschter Alt-Module angefasst, ein Umbau auf In-Prozess-Laeufe gehoert nicht zu dieser Welle",
    zustaendig="SYS-SCHLANK-01",
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN
gv = importlib.import_module("gate_vorflug")
h = importlib.import_module("hygiene_checks")
pc = importlib.import_module("papier_check")
w = importlib.import_module("docwacht_bauplan_waechter")
from test_docwacht_bauplan_waechter import haupt_text  # noqa: E402


def _cli(*args, cwd=None):
    return subprocess.run([sys.executable, str(ROOT / "scripts/gate_vorflug.py"),
                           "--repo-root", str(ROOT), "--main-root", str(ROOT), *args],
                          capture_output=True, text=True, encoding="utf-8", cwd=cwd)


# Rückbau (Reha E2b): zwei Gerüste in alter Form (Hauptplan, Wellen-Bauplan); die Akte entfällt.
@pytest.mark.parametrize("typ,name", [("hauptplan", "BAUPLAN_Main.md"),
                                      ("wellenbauplan", "BAUPLAN_Main_Welle.md")])
def test_drei_skelett_cli_real(tmp_path, typ, name):
    ziel = tmp_path / name
    args = ["skelett", "--doc-typ", typ, "--ziel", str(ziel)]
    if typ == "wellenbauplan":
        (tmp_path / "BAUPLAN_Main.md").write_text(haupt_text(), encoding="utf-8")
        args += ["--hauptplan", str(tmp_path / "BAUPLAN_Main.md"), "--kernziele", "Z1"]
    r = _cli(*args)
    assert r.returncode == 0, r.stdout + r.stderr
    text = ziel.read_text(encoding="utf-8")
    assert "**Stand:**" in text and "**Bei Dir:**" in text and "**Legende:**" in text
    assert text.startswith("> ⬆") and "> 🧭" in text
    assert "**Ticket:**" in text
    assert "FORM-CHECKLISTE" not in text
    if typ == "hauptplan":
        assert gv.zielfaden_defekte("bauplan", text, pfad=str(ziel))
    assert _cli(*args).returncode == 2  # kein Ueberschreiben


@pytest.mark.parametrize("versuchsobjekt", ["keins", "SYS-PROBE-01", "I-Probe_1"])
def test_wellen_skelett_fuellt_verweis_zeile(tmp_path, versuchsobjekt):
    # W13-D6: gespeicherte Platzhalter erzwingen sonst eine gesperrte Karten-Aenderung.
    from test_docwacht_bauplan_waechter import haupt_text
    from hooks.einordnung_waechter import _ziel_karte

    haupt = tmp_path / "BAUPLAN_Main.md"
    haupt.write_text(haupt_text().replace("- **Z1", "- **Z3 — Drittes Ziel:** Probe.\n- **Z1")
                     .replace("| keins |", f"| {versuchsobjekt} |"), encoding="utf-8")
    ziel = tmp_path / "BAUPLAN_W.md"
    result = _cli("skelett", "--doc-typ", "wellenbauplan", "--ziel", str(ziel),
                  "--hauptplan", str(haupt), "--kernziele", "Z3, Z1 Z3")
    assert result.returncode == 0, result.stdout + result.stderr
    text = ziel.read_text(encoding="utf-8")
    block = gv._ziel_karte_block(text)
    assert "<" not in block
    assert "**Kernziele:** Z3, Z1" in block
    assert f"**Versuchsobjekt:** {versuchsobjekt}" in block
    assert gv.zielfaden_defekte("bauplan", text, pfad=str(ziel)) == []
    assert _ziel_karte("Edit", {"old_string": "<1-2 Sätze>",
                                "new_string": "Die Welle repariert das Geruest."}, ziel) is False


@pytest.mark.parametrize("fall,grund", [
    ("fehlt", "--kernziele fehlt"), ("leer", "--kernziele leer"),
    ("unbekannt", "unbekannte Kernziele: Z99; vorhanden: Z1"),
    ("haupt-fehlt", "Hauptplan nicht lesbar"),
    ("haupt-encoding", "Hauptplan nicht lesbar"),
    ("karte", "Hauptplan ohne Ziel-Karte"),
    ("ids", "Hauptplan ohne Z-Kennungen"),
    ("versuch-fehlt", "Versuchsobjekt nicht lesbar"),
    ("versuch-zeile-fehlt", "Versuchsobjekt nicht lesbar"),
    ("versuch-platzhalter", "Versuchsobjekt nicht lesbar"),
    ("versuch-falsch", "Versuchsobjekt nicht lesbar"),
    ("anderer-typ", "--kernziele nur bei wellenbauplan"),
])
@pytest.mark.parametrize("ticketweg", [False, True])
def test_wellen_skelett_bricht_ohne_datei_ab(tmp_path, capsys, monkeypatch, fall, grund, ticketweg):
    # Naechster Test prueft nur --hauptplan leer; hier muss jeder neue Abbruch vor mkdir liegen.
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    from test_docwacht_bauplan_waechter import haupt_text
    haupt = tmp_path / "BAUPLAN_Main.md"
    text = haupt_text()
    if fall == "karte":
        text = text.replace("## Ziel-Karte", "## Andere Karte")
    elif fall == "ids":
        text = text.replace("- **Z1", "- **X1")
    elif fall == "versuch-zeile-fehlt":
        text = text.replace("| **Versuchsobjekt** | keins |\n", "")
    elif fall.startswith("versuch-"):
        wert = {"versuch-fehlt": "", "versuch-platzhalter": "<Initiative-ID> \\| keins",
                "versuch-falsch": "anderes"}[fall]
        text = text.replace("| **Versuchsobjekt** | keins |", f"| **Versuchsobjekt** | {wert} |")
    if fall == "haupt-encoding":
        haupt.write_bytes(b"\xff")
    elif fall != "haupt-fehlt":
        haupt.write_text(text, encoding="utf-8")
    ziel = tmp_path / "BAUPLAN_W.md"
    args = ["--repo-root", str(tmp_path), "skelett", "--doc-typ",
            "bauplan" if fall == "anderer-typ" else "wellenbauplan",
            "--hauptplan", str(haupt)]
    if ticketweg:
        ziel = tmp_path / _REL_VORHABEN / "bau-system/1501-probew/BAUPLAN_probew.md"
        args += ["--ticket", "1501", "--name", "probew", "--marken-json", "[]"]
    else:
        args += ["--ziel", str(ziel)]
    if fall != "fehlt":
        args += ["--kernziele", " , \t" if fall == "leer" else "Z99" if fall == "unbekannt" else "Z1"]
    assert gv.main(args) == 2
    ausgabe = capsys.readouterr()
    assert grund in ausgabe.out + ausgabe.err
    assert not ziel.exists()
    if ticketweg:
        assert not ziel.parent.exists()


@pytest.mark.parametrize("zusatz,wert,kernziele,code,erwartet", [
    ("<!--\n- **Z2 — Alt:** gilt nicht.\n-->\n", "keins", "Z2", 2,
     "unbekannte Kernziele: Z2; vorhanden: Z1"),
    ("<!--\n| **Versuchsobjekt** | SYS-ALT-01 |\n-->\n", "keins", "Z1", 0,
     "**Versuchsobjekt:** keins"),
    ("```\n<!--\n```\n", "keins", "Z1", 0, "**Versuchsobjekt:** keins"),
    ("", "SYS-", "Z1", 2, "Versuchsobjekt nicht lesbar"),
    ("", "I-_", "Z1", 2, "Versuchsobjekt nicht lesbar"),
    ("", "SYS--X", "Z1", 2, "Versuchsobjekt nicht lesbar"),
    ("| **Versuchsobjekt** | SYS-ALT-01 |\n", "keins", "Z1", 2,
     "Versuchsobjekt steht 2-mal in der Ziel-Karte"),
    ("| **Versuchsobjekt** ||\n", "keins", "Z1", 2,
     "Versuchsobjekt steht 2-mal in der Ziel-Karte"),
])
def test_wellen_skelett_nimmt_nur_geltende_hauptplan_werte(
        tmp_path, zusatz, wert, kernziele, code, erwartet):
    # W13-D6: echte Dateianlage, kein Mock der Wertepruefung oder des Schreibers.
    haupt = tmp_path / "BAUPLAN_Main.md"
    zeile = "| **Versuchsobjekt** | keins |"
    text = haupt_text().replace(zeile, zusatz + zeile.replace("keins", wert))
    haupt.write_text(text, encoding="utf-8")
    ziel = tmp_path / "BAUPLAN_W.md"
    result, message = gv.write_skelett("wellenbauplan", str(ziel), str(ROOT),
                                      hauptplan=str(haupt), kernziele=kernziele)
    assert result == code, message
    if code == 0:
        block = gv._ziel_karte_block(ziel.read_text(encoding="utf-8"))
        assert erwartet in block
        assert "SYS-ALT-01" not in block
        assert "**Kernziele:** Z1" in block
        assert gv.zielfaden_defekte("bauplan", ziel.read_text(encoding="utf-8"),
                                    pfad=str(ziel)) == []
        assert haupt.read_text(encoding="utf-8") == text
    else:
        assert erwartet in message
        assert not ziel.exists()


@pytest.mark.parametrize("fall,zusatz", [
    ("versuchsobjekt", "<!--\n| **Versuchsobjekt** | SYS-ALT-01 |\n-->\n"),
    ("kernziel", "<!--\n- **Z2 — Alt:** gilt nicht.\n-->\n"),
])
def test_geruest_und_zielfaden_lesen_hauptplan_gleich(tmp_path, fall, zusatz):
    # Fehler: Das echte Geruest ignoriert alte Kommentarwerte, die Lande-Pruefung nicht.
    # Naechster Test oben prueft die Schreiberwerte, nicht beide Leser samt Z2-Ablehnung.
    haupt = tmp_path / "BAUPLAN_Main.md"
    zeile = "| **Versuchsobjekt** | keins |"
    haupt.write_text(haupt_text().replace(zeile, zusatz + zeile), encoding="utf-8")
    ziel = tmp_path / "BAUPLAN_W.md"
    code, message = gv.write_skelett("wellenbauplan", str(ziel), str(ROOT),
                                     hauptplan=str(haupt), kernziele="Z1")
    assert code == 0, message
    text = ziel.read_text(encoding="utf-8")
    assert gv.zielfaden_defekte("bauplan", text, pfad=str(ziel)) == []
    if fall == "kernziel":
        teilplan = text.replace("**Kernziele:** Z1", "**Kernziele:** Z2")
        assert teilplan != text
        assert "Kernziel-IDs aus Hauptplan fehlen/ungueltig" in gv.zielfaden_defekte(
            "bauplan", teilplan, pfad=str(ziel))


def test_skelett_akte_entfaellt(tmp_path):
    ziel = tmp_path / "MEMO_Main_Akte.md"
    code, message = gv.write_skelett("akte", str(ziel), str(ROOT),
                                      hauptplan=str(tmp_path / "BAUPLAN_Main.md"))
    assert code == 2 and "Akte" in message
    assert not ziel.exists()


def test_wellen_skelett_verlangt_eigene_hauptplan_angabe(tmp_path):
    assert _cli("skelett", "--doc-typ", "wellenbauplan", "--ziel",
                str(tmp_path / "BAUPLAN_W.md")).returncode == 2


@pytest.mark.parametrize("typ", ["wellenbauplan"])
@pytest.mark.parametrize("wert", ["", "   ", "\t"])
def test_hauptplan_leer_write_und_cli_kein_output(tmp_path, typ, wert):
    ziel = tmp_path / "BAUPLAN_W.md"
    code, message = gv.write_skelett(typ, str(ziel), str(ROOT), hauptplan=wert)
    assert code == 2 and "--hauptplan" in message
    assert not ziel.exists()
    result = _cli("skelett", "--doc-typ", typ, "--ziel", str(ziel),
                  "--hauptplan", wert)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "--hauptplan" in result.stdout and not result.stderr
    assert not ziel.exists()


def test_hauptplan_relpath_valueerror_rueckgabetext_vor_write(tmp_path, monkeypatch):
    ziel = tmp_path / "BAUPLAN_W.md"
    hauptplan = tmp_path / "BAUPLAN_Main.md"
    calls = []

    def crossdrive(path, start):
        calls.append((path, start))
        raise ValueError("path is on mount 'H:', start on mount 'G:'")

    # Nur die vorhandene relpath-Fehlerboundary, kein Renderer-/Write-Mock.
    monkeypatch.setattr(gv.os.path, "relpath", crossdrive)
    code, message = gv.write_skelett("wellenbauplan", str(ziel), str(ROOT),
                                      hauptplan=str(hauptplan))
    assert calls == [(str(hauptplan), str(tmp_path))]
    assert code == 2
    assert "--hauptplan nicht relativ zur Zieldatei darstellbar" in message
    assert "mount 'H:'" in message
    assert not ziel.exists()


@pytest.mark.parametrize("typ", ["wellenbauplan"])
def test_hauptplan_zukuenftiger_link_cwd_semantik_bleibt(tmp_path, typ):
    parent = tmp_path / "ablage"
    parent.mkdir()
    ziel = parent / "BAUPLAN_W.md"
    result = _cli("skelett", "--doc-typ", typ, "--ziel", str(ziel),
                  "--hauptplan", "BAUPLAN_Zukunft.md", "--kernziele", "Z1", cwd=tmp_path)
    assert result.returncode == 2, result.stdout + result.stderr
    assert not ziel.exists()
    (tmp_path / "BAUPLAN_Zukunft.md").write_text(haupt_text(), encoding="utf-8")
    result = _cli("skelett", "--doc-typ", typ, "--ziel", str(ziel),
                  "--hauptplan", "BAUPLAN_Zukunft.md", "--kernziele", "Z1", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[Hauptplan](../BAUPLAN_Zukunft.md)" in ziel.read_text(encoding="utf-8")


@pytest.mark.parametrize("typ", ["hauptplan", "bauplan", "wellenbauplan"])
@pytest.mark.parametrize("relativ", [False, True])
def test_skelett_generisches_projekt_echte_uebersicht(tmp_path, typ, relativ):
    projekt = tmp_path / "BeliebigerFilm"
    ablage = projekt / "plan/bauplaene"
    ablage.mkdir(parents=True)
    uebersicht = projekt / "Drehplan.md"
    uebersicht.write_text("# Unsere Übersicht\n", encoding="utf-8")
    hauptplan = projekt / "BAUPLAN_Film.md"
    hauptplan.write_text(haupt_text(), encoding="utf-8")
    ziel = ablage / "BAUPLAN_Welle.md"
    args = ["skelett", "--doc-typ", typ, "--ziel", str(ziel),
            "--uebersicht", uebersicht.name if relativ else str(uebersicht)]
    if typ == "wellenbauplan":
        args += ["--hauptplan", hauptplan.name if relativ else str(hauptplan), "--kernziele", "Z1"]
    result = _cli(*args, cwd=projekt)
    assert result.returncode == 0, result.stdout + result.stderr
    text = ziel.read_text(encoding="utf-8")
    # Tatsächliche Rücklink-Vorlage, nicht nur der Parameter am Renderer.
    link = re.search(r"\]\(([^)]+)\)", text.splitlines()[0]).group(1)
    assert link == "../../Drehplan.md"
    assert (ziel.parent / link).resolve() == uebersicht.resolve()
    assert (ziel.parent / link).is_file()
    assert "Kalter_Stern_Fahrplan_v26" not in text
    if typ == "wellenbauplan":
        assert "[Hauptplan](../../BAUPLAN_Film.md)" in text


@pytest.mark.parametrize("typ", ["hauptplan", "bauplan", "wellenbauplan"])
def test_skelett_plan_ablage_ist_keine_sonderregel_mehr(tmp_path, typ):
    # E5e #1399: `plan/` ist abgeschafft; die frühere Pflicht „unter plan/bauplaene nur mit
    # --uebersicht" ist entfallen, ein Ziel dort bekommt wie jedes andere die Standardform.
    ablage = tmp_path / "plan/bauplaene"
    ablage.mkdir(parents=True)
    ziel = ablage / "BAUPLAN_Test.md"
    (tmp_path / "BAUPLAN_Main.md").write_text(haupt_text(), encoding="utf-8")
    args = ["--kernziele", "Z1"] if typ == "wellenbauplan" else []
    result = _cli("skelett", "--doc-typ", typ, "--ziel", str(ziel),
                  "--hauptplan", str(tmp_path / "BAUPLAN_Main.md"), *args)
    assert result.returncode == 0, result.stdout + result.stderr
    # W7-E6: kein Ablage-Sonderfall; ohne Ticket gibt es nun einen sichtbaren Platzhalter.
    if typ in ("hauptplan", "bauplan"):
        assert "Ticket-Link nicht ermittelbar" in result.stdout
        assert ziel.read_text(encoding="utf-8").splitlines()[0] == (
            "> ⬆ **Übersicht:** [Ticket #<n>](<Ticket-URL>)")
    else:
        assert "--uebersicht" not in result.stdout
    assert ziel.exists()


@pytest.mark.parametrize("wert", ["", "   ", "fehlt.md", ".", "bad\nlink.md", "bad#link.md", "bad(link).md"])
@pytest.mark.parametrize("ablage", ["plan/bauplaene", _REL_VORHABEN + "/bauplaene"])
def test_skelett_ungeeignete_explizite_uebersicht_kein_fallback(tmp_path, wert, ablage):
    parent = tmp_path / ablage
    parent.mkdir(parents=True)
    ziel = parent / "BAUPLAN_Test.md"
    result = _cli("skelett", "--doc-typ", "bauplan", "--ziel", str(ziel),
                  "--uebersicht", wert, cwd=tmp_path)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "--uebersicht" in result.stdout
    assert not ziel.exists()


def test_skelett_vorhaben_standard_cli_unveraendert(tmp_path):
    parent = tmp_path / (_REL_VORHABEN + "/bauplaene")
    parent.mkdir(parents=True)
    uebersicht = parent.parent / "RENOVATION_PLAN.md"
    uebersicht.write_text("# Vorhaben\n", encoding="utf-8")
    ziel = parent / "BAUPLAN_Reno.md"
    result = _cli("skelett", "--doc-typ", "bauplan", "--ziel", str(ziel))
    assert result.returncode == 0, result.stdout + result.stderr
    assert ziel.read_text(encoding="utf-8").splitlines()[0] == (
        "> ⬆ **Übersicht:** [Ticket #<n>](<Ticket-URL>)")
    assert "Ticket-Link nicht ermittelbar" in result.stdout


def test_write_skelett_uebersicht_optionaler_parameter(tmp_path):
    parent = tmp_path / (_REL_VORHABEN + "/bauplaene")
    parent.mkdir(parents=True)
    uebersicht = tmp_path / "Projektuebersicht.md"
    uebersicht.write_text("# Übersicht\n", encoding="utf-8")
    ziel = parent / "BAUPLAN_Test.md"
    assert gv.write_skelett("bauplan", str(ziel), str(ROOT))[0] == 0
    assert "[Ticket #<n>](<Ticket-URL>)" in ziel.read_text(encoding="utf-8")
    ziel.unlink()
    assert gv.write_skelett("bauplan", str(ziel), str(ROOT), uebersicht=str(uebersicht))[0] == 0
    assert "[Übersicht](../../../Projektuebersicht.md)" in ziel.read_text(encoding="utf-8")


def test_skelett_help_uebersicht_quelle_und_konsequenz():
    result = _cli("skelett", "--help")
    assert result.returncode == 0
    helptext = " ".join(result.stdout.split())
    for wort in ("--uebersicht", "Aufrufer", "CWD", "Zieldatei", "Hauptplan bzw. Ticket",
                 "Exit 2 vor Write"):
        assert wort in helptext


def test_w7_hauptplan_ticket_link_und_kopf_gleiche_nummer(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    assert gv.main(["--repo-root", str(tmp_path), "skelett", "--doc-typ", "hauptplan",
                    "--ticket", "1500", "--name", "probe", "--marken-json", "[]"]) == 0
    ziel = tmp_path / (_REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_probe.md")
    text = ziel.read_text(encoding="utf-8")
    assert text.splitlines()[0] == (
        "> ⬆ **Übersicht:** [Ticket #1500](https://github.com/Hans-Henschel/kalter-stern/issues/1500)")
    assert gv.ticket_nummern(text) == [1500]


def test_w7_wellenplan_verlinkt_existierenden_hauptplan_relativ(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    haupt = tmp_path / (_REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_probe.md")
    assert gv.write_skelett("hauptplan", str(haupt), str(ROOT), ticket=1500,
                            ordner_anlegen=True)[0] == 0
    haupt.write_text(haupt_text(), encoding="utf-8")
    assert gv.main(["--repo-root", str(tmp_path), "skelett", "--doc-typ", "wellenbauplan",
                    "--ticket", "1501", "--name", "probew", "--hauptplan", str(haupt),
                    "--kernziele", "Z1", "--marken-json", "[]"]) == 0
    ziel = tmp_path / (_REL_VORHABEN + "/bau-system/1501-probew/BAUPLAN_probew.md")
    zeile = ziel.read_text(encoding="utf-8").splitlines()[0]
    assert zeile == "> ⬆ **Übersicht:** [Hauptplan](../1500-probe/BAUPLAN_probe.md)"
    link = re.search(r"\]\((.+)\)", zeile).group(1)
    assert (ziel.parent / link).resolve() == haupt.resolve()
    assert (ziel.parent / link).is_file()
    assert pc.check_a(str(ziel), zeile) == []


def test_w7_explizite_uebersicht_hat_vorrang_vor_ticket_und_hauptplan(tmp_path):
    uebersicht = tmp_path / "Projektuebersicht.md"
    uebersicht.write_text("# Übersicht\n", encoding="utf-8")
    ziel = tmp_path / "BAUPLAN_Welle.md"
    (tmp_path / "BAUPLAN_Main.md").write_text(haupt_text(), encoding="utf-8")
    assert gv.write_skelett("wellenbauplan", str(ziel), str(ROOT), kernziele="Z1",
                            hauptplan=str(tmp_path / "BAUPLAN_Main.md"),
                            ticket=1501, uebersicht=str(uebersicht))[0] == 0
    assert ziel.read_text(encoding="utf-8").splitlines()[0] == (
        "> ⬆ **Übersicht:** [Übersicht](Projektuebersicht.md)")


def test_marker_semantik_zielabnahme_und_unterpunkte():
    text = ("| Welle | notwendigkeit | Status |\n|---|---|---|\n"
            "| W1 | muss | ✅ |\n| W2 | muss | ⭕ |\n| ↳ H1 | muss | ✅ |\n"
            "**Ziel-Abnahme:** offen\n")
    b = h.c24_bewerte(text)
    assert (b["zustand"], b["muss_gesamt"], b["muss_gruen"], b["haken"]) == ("kern-offen", 2, 1, 1)
    # (Status-Zellen-Prüfung von Check K entfiel mit W-ABBAU-6.)


def _kopf250_doc(extra=""):
    return ("> ⬆ **Übersicht:** [Plan](../RENOVATION_PLAN.md)\n\n# BAUPLAN — Test\n\n"
            f"**Stand:** 2026-10-05 · **Bearbeiter:** ticket-1397{extra}\n\n"
            "## Hans-Übersicht\n\n| Welle | notwendigkeit | Status |\n|---|---|---|\n"
            "| Test (W1) | muss | 📋 |\n\n"
            "**Legende:** ✅ 🔜 📋 ⏸ 🔶 ⭕\n\n## Vision-Anker\n")


def test_kopf250_nur_hinweis_nicht_tor():
    # Alt (8e484c424): der alte Doku-Check (check_k) -> K-hinweis; heute papier_check.check_k
    # (Zweig „Kopfzeile zu lang", > 250 sichtbare Zeichen) und im Wächter R13 (art=hinweis).
    pfad = str(ROOT / _ort_wurzeln.REL_VORHABEN / "bau-system" / "1500-t" / "BAUPLAN_TEST_K250.md")
    text = _kopf250_doc(extra=" · **Memo:** " + "x" * 260)
    b = pc.check_k(pfad, text, repo_root=str(ROOT))
    assert b and all(x["check"] == "K-hinweis" for x in b)
    assert any("250" in x["detail"] for x in b)
    # Wächter: derselbe Lauf ergibt R13 als Hinweis, nie als haltenden Form-Befund.
    wb = w._k_befunde(text, pfad)
    assert [x["regel"] for x in wb] == ["R13"] and all(x["art"] == "hinweis" for x in wb)
    # Kontrolle: Kopf unter 250 Zeichen meldet nichts.
    assert pc.check_k(pfad, _kopf250_doc(), repo_root=str(ROOT)) == []
    # Bau-Hygiene nutzt denselben bestehenden Laengen-Zweig.
    assert any(typ == "Zu-lang" for typ, _ in h.check_stand_1line(text, max_visible=250))


def test_formanzeige_traegt_wellen_ausnahme_aus_gleicher_quelle():
    punkte = {kennung: text for kennung, text, _ in gv.DOC_FORM_PUNKTE["bauplan"]}
    assert all(wort in punkte["ziel_karte"] for wort in ("Wellen-Bauplan", "Verweis", "Kernziel-IDs", "Versuchsobjekt"))
    assert "entfällt" in punkte["zuordnung_kernziel"]
    assert "1-3 Änderungssätze" in punkte["vision_anker"]


def _quelle_alt(text):
    # #1978 R1: nur der Quellen-Dateiname im Zeiger zieht von `dokument_architektur.md` auf die neuen
    # Regel-Dateien (N16/N17); der Abschnitt hinter dem Namen bleibt gleich.
    for neu in ("regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md",
                "regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md"):
        text = text.replace(neu, "dokument_architektur.md")
    return text


# Feste Beispiel-Bausteine: ein Wellenplan in Vollform neben einem gueltigen
# Hauptplan. Bis 2026-10-06 las dieser Test das LEBENDE Papier
# `BAUPLAN_SYS-DOCWACHT-01_Bauplan-Form.md` und schnitt daraus den Hauptplan.
# Seit BF-8 traegt das Papier nur noch den Kurz-Verweis statt der vollen
# Ziel-/Vision-Form -> der Schnitt-Hauptplan war ungueltig (Audit 173c30b54d87:
# mit main-Quellbytes gruen, mit HEAD rot). Der Test prueft jetzt ein festes,
# eigenes Beispiel statt eines lebenden Dokuments (Hans-Go 2026-10-06, Welle
# W-DOCWACHT-BAUPLANFORM-EIGENHAUS-1; Testname angepasst, weil "echter" nicht
# mehr stimmt).
_BF3_HANS = "## Hans-Übersicht\n\nWas die Welle tut: Test.\n\n"
_BF3_ZIEL_KARTE = ("## Ziel-Karte\n\n| Feld | Inhalt |\n|---|---|\n"
                   "| **Wer tut danach was anders** | Hans liest eine Zahl ab |\n"
                   "| **Woran gemessen (eine Messgröße)** | stiller Wegfall |\n"
                   "| **Ausgangswert** | 4 |\n| **Prüftermin** | 2026-12-15 |\n"
                   "| **Versuchsobjekt** | keins |\n"
                   "| **Kernziele** | Z1 unten |\n\n- **Z1 — Test:** „Test.\"\n\n")
_BF3_ZUORDNUNG = ("## Zuordnung Kernziel → Welle\n\n| Kernziel | Welle(n) | Wie |\n"
                  "|---|---|---|\n| **Z1** Test | W1 | trägt |\n\n")
_BF3_ANKER = ("## Vision-Anker\n\nIn einem Satz: Test.\n\n1. Schritt eins\n"
              "2. Schritt zwei\n\n**Visuelle Karte:**\n```\nA → B → C\n```\n")
_BF3_VOLLFORM = _BF3_HANS + _BF3_ZIEL_KARTE + _BF3_ZUORDNUNG + _BF3_ANKER


def test_bf3_wellenplan_vollform_neben_gueltigem_hauptplan_5g(tmp_path):
    # Der Claim-Konsument welle_claim_preflight.check_vision_anker entfiel mit
    # W-ABBAU-4D (#1004); es bleiben Weichen und Waechter.
    p = tmp_path / (_REL_VORHABEN + "/bauplaene") / "BAUPLAN_SYS-DOCWACHT-01_Bauplan-Form.md"
    p.parent.mkdir(parents=True)
    haupt = p.parent / "BAUPLAN_SYS-DOCWACHT-01.md"
    haupt.write_text("# BAUPLAN — Hauptplan\n\n" + _BF3_VOLLFORM, encoding="utf-8")
    # Volle lokale Ziel-Karte/Zuordnung/Vision im Wellenplan neben dem gueltigen
    # Hauptplan — die Vollform ist neben der Kurzform erlaubt.
    text = ("# BAUPLAN — Welle\n\n**Stand:** 2026-10-06 · **Bearbeiter:** ticket-9001 · "
            "**Hauptplan:** [DOCWACHT](BAUPLAN_SYS-DOCWACHT-01.md)\n\n" + _BF3_VOLLFORM)
    p.write_text(text, encoding="utf-8")
    assert gv.wellen_hauptplan(text, str(p))[0] == str(haupt.resolve())
    assert gv.zielfaden_defekte("bauplan", text, pfad=str(p)) == []
    assert h.vision_anker_status(text, pfad=str(p)) == []
    # Kein Konsument hat die Beispiel-Datei angefasst (ersetzt die fruehere
    # Quelle-unveraendert-Zusage — das lebende Papier wird nicht mehr gelesen).
    assert p.read_text(encoding="utf-8") == text
