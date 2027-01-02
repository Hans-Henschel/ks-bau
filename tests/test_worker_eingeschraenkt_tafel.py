"""W11-Fix S5: Handeintrag, Fehler-Vorrang und vollstaendige Anzeige."""
import json

import pytest
import worker_ablage as wa
import worker_tafel as wt
import test_worker_tafel as t
from test_worker_tafel import JETZT, datei

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Importiert die Beispiel-Datei der Welle und damit test_worker_pr_tag.py, das das Skript als Kindprozess mit gefaelschtem gh startet; die Tafel-Tests selbst sind leicht.",
    zustaendig="Ticket #2587 (W11-Fix)",
)


@pytest.fixture
def plan():
    return t.plan.__wrapped__()


@pytest.mark.parametrize("dateiweg", [False, True])
@pytest.mark.parametrize("wert", ["kaputt", "{}", '[{"quelle":"x"}]', 'null'])
def test_handeintrag_validierung_mit_fehlerablage(tmp_path, dateiweg, wert, capsys):
    argv = ["lauf-eintragen", "pr-tag", "--exit", "0"]
    if dateiweg:
        pfad = tmp_path / "eingeschraenkt.json"
        pfad.write_text(wert, encoding="utf-8")
        argv += ["--eingeschraenkt-datei", str(pfad)]
    else:
        argv += ["--eingeschraenkt", wert]
    # S2 laesst None zu: JSON null entspricht einer leeren Liste.
    rc = wt.main(argv, jetzt=JETZT)
    letzter = wa.lage_lesen()["laeufe"][0]
    assert rc == (0 if wert == "null" else 1)
    assert letzter["art"] == ("bericht" if wert == "null" else "fehler")
    assert letzter["exit_code"] == rc and letzter["eingeschraenkt"] == "[]"
    if rc:
        assert "ungültige Einschränkung" in capsys.readouterr().out


def test_fehler_hat_vorrang_auch_vor_kaputter_datei(tmp_path, capsys):
    pfad = tmp_path / "kaputt.json"
    pfad.write_text("kein JSON", encoding="utf-8")
    assert wt.main(["lauf-eintragen", "pr-tag", "--exit", "7",
                    "--eingeschraenkt-datei", str(pfad)], jetzt=JETZT) == 0
    letzter = wa.lage_lesen()["laeufe"][0]
    assert letzter["art"] == "fehler" and letzter["exit_code"] == 7
    assert letzter["eingeschraenkt"] == "[]"
    assert "Einschränkung verworfen" in capsys.readouterr().out


def test_anzeige_ohne_kuerzung_gruppenfilter_und_heilung(plan, tmp_path, capsys):
    eintraege = [{"quelle": "Quelle\n  eins", "grund": "Grund\t eins", "auswirkung": "lang " * 300},
                {"quelle": "zwei", "grund": "Grund zwei", "auswirkung": "fehlt"}]
    argv = ["lauf-eintragen", "pr-tag", "--exit", "0", "--eingeschraenkt", json.dumps(eintraege)]
    assert wt.main(argv, jetzt=JETZT) == 0
    capsys.readouterr()
    assert wt.main(["lage", "--gruppe", "system"], zeitplan=datei(tmp_path, plan), jetzt=JETZT) == 0
    text = capsys.readouterr().out
    assert "HANDLUNGSBEDARF\npr-tag · EINGESCHRÄNKT · Quelle eins: Grund eins (" + ("lang " * 300).strip() + ")" in text
    assert "pr-tag · letzter Lauf 2026-11-16 08:00 · eingeschränkt · Exit 0" in text
    assert text.count(" · EINGESCHRÄNKT · ") == 2 and "Kein Handlungsbedarf" not in text
    assert "EINGESCHRÄNKT" not in wt.lage(plan, gruppe="newsfeed", jetzt=JETZT)
    assert wt.main(["lauf-eintragen", "pr-tag", "--exit", "0",
                    "--eingeschraenkt-datei", str(tmp_path / "fehlt.json")], jetzt=JETZT) == 0
    assert "Kein Handlungsbedarf, nichts ausgeblieben." in wt.lage(plan, jetzt=JETZT)


def test_handeintrag_exit0_laesst_offene_faelle_offen(tmp_path):
    wa.lauf_schreiben("pr-tag", "bericht", "Text", [{"kennung": "k"}], True)
    assert wt.main(["lauf-eintragen", "pr-tag", "--exit", "0"], jetzt=JETZT) == 0
    assert [f["routine"] for f in wa.lage_lesen()["faelle"]] == ["pr-tag"]


def test_lage_zeigt_genau_eine_schliess_hinweiszeile_nur_bei_offenen_faellen(plan, tmp_path):
    assert "fall-erledigt" not in wt.lage(plan, jetzt=JETZT)
    wa.lauf_schreiben("pr-tag", "bericht", "Text", [{"kennung": "k"}, {"kennung": "l"}], True)
    text = wt.lage(plan, jetzt=JETZT)
    zeilen = [z for z in text.splitlines() if "fall-erledigt" in z]
    assert len(zeilen) == 1 and zeilen[0].startswith("Fall bearbeitet? Schließen mit ")
    assert "--kennung K" in zeilen[0] and "--nr N --grund G [--detail D]" in zeilen[0]
    ende_block = text.splitlines().index(zeilen[0])
    assert text.splitlines()[ende_block - 1].startswith("pr-tag · ")   # am Ende des Handlungsbedarf-Blocks


def test_fall_erledigt_schliesst_ueber_cli(tmp_path, capsys):
    wa.lauf_schreiben("pr-tag", "bericht", "Text",
                      [{"kennung": "k"}, {"nr": 5, "grund": "g", "detail": "d"}], True)
    assert wt.main(["fall-erledigt", "pr-tag", "--kennung", "k"], jetzt=JETZT) == 0
    assert "Fall erledigt" in capsys.readouterr().out
    assert wt.main(["fall-erledigt", "pr-tag", "--nr", "5", "--grund", "g", "--detail", "d"], jetzt=JETZT) == 0
    assert wa.lage_lesen()["faelle"] == []


@pytest.mark.parametrize("argv", [
    ["--kennung", "gibt-es-nicht"],
    ["--kennung", "k", "--nr", "5"],
    ["--nr", "5"],
    [],
])
def test_fall_erledigt_falsche_angabe_ist_laut(tmp_path, capsys, argv):
    wa.lauf_schreiben("pr-tag", "bericht", "Text", [{"kennung": "k"}], True)
    assert wt.main(["fall-erledigt", "pr-tag", *argv], jetzt=JETZT) == 1
    assert "FEHLER" in capsys.readouterr().out
    assert len(wa.lage_lesen()["faelle"]) == 1
