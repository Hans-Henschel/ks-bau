"""#5341: Neustart-Erbe mit echtem Graph, Checkpoint und Pruefauftrag.

Die abgenommene #3473-Testwelt wird importiert, nicht kopiert.
V5-Abweichung: lokale Auswahl und serielle Ausfuehrung sind im Auftrag
vorgegeben; eine parallele Lastprobe bleibt dem Landungsweg vorbehalten.
"""
import json
from pathlib import Path

import graph_telemetrie as gt
import pytest
import test_graph_pflege01_g11_g13_beispiele as beispiele
from test_graph_pflege01_g11_g13_beispiele import (
    _erbe_zeile,
    _ist_null,
    _Prozess,
    gp,
)

# Dieselbe Fixture (und damit GraphWelt), ohne lokalen Nachbau.
welt = beispiele.welt

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="echter Graph mit SQLite-Checkpoint ueber mehrere Laeufe",
    zustaendig="Ticket #5341",
)

# Vor der autouse-Attrappe aus conftest sichern: #5341 prueft den echten Auftrag.
_AUFTRAG_MIT_DIFF_5341 = gp._auftrag_mit_diff


@pytest.fixture
def bericht_patch(_e3_auftrag_mit_diff_hermetisch):
    # Eigener Patch-Kontext endet VOR der autouse-Attrappe: kein Fake-Leck
    # durch gegensaetzliche Teardown-Reihenfolge zweier MonkeyPatch-Instanzen.
    with pytest.MonkeyPatch.context() as patch:
        yield patch


def _welt_5341(w, monkeypatch, *, bau=None, audit_go_ab=None):
    """Nur subprocess.run ersetzen; auch der Pruefauftrag bleibt hier echt."""
    monkeypatch.setattr(gp, "_auftrag_mit_diff", _AUFTRAG_MIT_DIFF_5341)

    def prozess(cmd, *args, **kwargs):
        teile = [str(c) for c in cmd]
        if teile[0] == "git" and "--show-toplevel" in teile:
            # #5815: Unterlagen nehmen jetzt denselben Git-Wurzelpfad wie build.py.
            root = teile[teile.index("-C") + 1] + "\n"
            return _Prozess(0, root if kwargs.get("text") else root.encode("utf-8"), "")
        if teile[0] == "git" and ("merge-base" in teile or "rev-parse" in teile):
            # #5815: Git ohne text=True liefert Bytes statt dekodiertem Text.
            return _Prozess(0, "fixture-head\n", "") if kwargs.get("text") else _Prozess(0, b"fixture-head\n", b"")
        if str(gp.GEGENCHECK_SCRIPT) in teile:
            prompt = Path(teile[teile.index("--prompt-file") + 1])
            w.ereignisse.append(("pruefauftrag", prompt.read_text(encoding="utf-8")))
        ergebnis = w._prozess(cmd, *args, **kwargs)
        if teile[0] == "git" and not kwargs.get("text"):
            return _Prozess(ergebnis.returncode, ergebnis.stdout.encode("utf-8"),
                            ergebnis.stderr.encode("utf-8"))
        if str(gp.BUILD_SCRIPT) in teile and bau is not None:
            return bau(len(w.baue()))
        if (str(gp.GEGENCHECK_SCRIPT) in teile and audit_go_ab is not None
                and w.audit_nr >= audit_go_ab):
            report = json.loads(ergebnis.stdout)
            report["exit_verdict"] = "GO"
            report["findings"][0].update(verdict="GO", blockers=[], raw_output="Audit ist GO")
            return _Prozess(0, json.dumps(report))
        return ergebnis

    monkeypatch.setattr(gp.subprocess, "run", prozess)


def test_5341_bericht_kommt_bei_neustart_ab_pruefung_im_pruefauftrag_an(welt, bericht_patch):
    # Anders als Beispiel 9: nicht nur Mangel-Nullstand, sondern Bericht beim Pruefer.
    w = welt()
    bericht = "ERFOLGREICHER-BAU-BERICHT"
    _welt_5341(w, bericht_patch, bau=lambda n: _Prozess(0, bericht))
    w.lauf1()
    w.faden_setzen({"test_commit_sha": "getesteter-vorlauf"})
    w.plan("Anderer Plan: Bericht gehoert zum Code, nicht zum Plan.\n")
    for runde in range(2):
        _erg, eintritt, err, ab = w.lauf2(von="pruefung")
        geerbt = eintritt.get("bau_bericht", "")
        assert bericht in geerbt
        # Ohne neue Tests bleibt der letzte belegte Test-Commit erhalten.
        commit = "getesteter-vorlauf"
        assert geerbt.splitlines()[0] == (
            "[BERICHT] Aus dem Vorlauf uebernommen; getesteter Commit: " + commit)
        assert geerbt.count("[BERICHT]") == 1
        auftrag = next(e[1] for e in w.ereignisse[ab:] if e[0] == "pruefauftrag")
        assert geerbt in auftrag and "PRUEFBLOCKADE: Bau-Bericht fehlt" not in auftrag
        assert len([z for z in err.splitlines() if z.startswith("[BERICHT]")]) == 1
        assert "Einstieg pruefung erbt nicht" in _erbe_zeile(err)
    # Jeder Einstieg und fehlender Commit; der Bericht fehlt dagegen wirklich optional.
    for station in ("bau", "test", "gegencheck", None):
        w.faden_setzen({"bau_bericht": bericht, "test_commit_sha": None})
        _erg, eintritt, _err, _ab = w.lauf2(von=station, stopp=True)
        assert eintritt["bau_bericht"].splitlines()[0].endswith("Commit: unbekannt")
        assert bericht in eintritt["bau_bericht"]
    w.faden_setzen({"bau_bericht": " \n"})
    _erg, eintritt, _err, _ab = w.lauf2(von="bau", stopp=True)
    assert "bau_bericht" not in eintritt


@pytest.mark.parametrize("rc", [0, 1])
def test_5815_herkunft_nennt_nur_getestete_commits(welt, bericht_patch, rc):
    # Fund 4/5: der Nachbar prueft nur einen ausdruecklich neu gesetzten Test-SHA,
    # nicht den ungetesteten Bau-Stand oder den Verlust beim Audit-Neustart.
    w = welt()
    _welt_5341(w, bericht_patch, bau=lambda n: _Prozess(0, "ERSTER-BERICHT"))
    w.lauf1()
    w.faden_setzen({"test_commit_sha": "commit-A"})
    _welt_5341(w, bericht_patch, bau=lambda n: _Prozess(rc, "ZWEITER-BERICHT"))
    erg, eintritt, _err, _ab = w.lauf2(von="bau")
    herkunft = "[BERICHT] Aus dem Vorlauf uebernommen; getesteter Commit: "
    assert eintritt["bau_bericht"].splitlines()[0] == herkunft + "commit-A"
    assert erg["bau_bericht"].splitlines()[0] == herkunft + "commit-A"
    # TEST-Wellen erheben keinen Bau-HEAD; kein Test-Commit darf ihn ersetzen.
    assert "Stand unbekannt" in erg["bau_bericht"]
    # Audit-only setzt selbst keinen Test-SHA; der bekannte muss bleiben.
    w.faden_setzen({"test_commit_sha": None})
    _erg, eintritt, _err, _ab = w.lauf2(von="pruefung", stopp=True)
    assert eintritt["bau_bericht"].splitlines()[0] == herkunft + "commit-A"
    assert eintritt["bau_bericht"].count(herkunft) == 1
    assert "ERSTER-BERICHT" in eintritt["bau_bericht"]
    assert "ZWEITER-BERICHT" in eintritt["bau_bericht"]
    w.faden_setzen({"test_commit_sha": "commit-B"})
    _erg, eintritt, _err, _ab = w.lauf2(von="pruefung", stopp=True)
    assert eintritt["bau_bericht"].splitlines()[0] == herkunft + "commit-B"
    assert eintritt["bau_bericht"].count(herkunft) == 1


def test_5815_zweiter_neustart_nennt_den_juengsten_commit(welt, bericht_patch):
    # Nachbar test_5341_bericht_kommt_bei_neustart_ab_pruefung_im_pruefauftrag_an
    # startet zweimal, aendert aber den getesteten Commit dazwischen nicht.
    w = welt()
    _welt_5341(w, bericht_patch, bau=lambda n: _Prozess(0, "ERSTER-BERICHT"))
    w.lauf1()
    w.faden_setzen({"test_commit_sha": "commit-A"})
    _welt_5341(w, bericht_patch, bau=lambda n: _Prozess(0, "ZWEITER-BERICHT"))
    w.lauf2(von="bau")
    w.faden_setzen({"test_commit_sha": "commit-B"})
    _erg, eintritt, _err, _ab = w.lauf2(von="pruefung", stopp=True)
    bericht = eintritt["bau_bericht"]
    assert bericht.count("[BERICHT] Aus dem Vorlauf uebernommen;") == 1
    assert bericht.splitlines()[0].endswith("getesteter Commit: commit-B")
    assert "ERSTER-BERICHT" in bericht and "ZWEITER-BERICHT" in bericht


@pytest.mark.parametrize("rc,ausgabe", [(0, ""), (3, "nichts zu aendern"),
                                        (1, "Fehlerbericht"), (0, "NEUER-BERICHT")])
def test_5341_nachlauf_ohne_dateien_verdraengt_bericht_nicht(welt, bericht_patch, rc, ausgabe):
    # Anders als Beispiel 24: der echte build_node darf einen Bericht nicht verlieren.
    w = welt()
    alt = "VOLLSTAENDIGER-BAU-BERICHT"
    _welt_5341(w, bericht_patch, bau=lambda n: _Prozess(0, alt))
    w.lauf1()
    _welt_5341(w, bericht_patch, bau=lambda n: _Prozess(rc, ausgabe))
    erg, _eintritt, _err, _ab = w.lauf2(von="bau")
    bericht = erg["bau_bericht"]
    if rc == 0 and ausgabe:
        # #5815: auch erfolgreicher Nachlauf erhaelt den Vorlauf (A1).
        assert alt in bericht
        assert bericht.index(alt) < bericht.index(ausgabe)
        assert bericht.endswith(ausgabe + "\n")
        # TEST-Wellen ohne vorhandenen Bau-Stand nennen ihn unbekannt.
        assert "## Bau-Runde 2 (Exit 0; Stand unbekannt)" in bericht
    else:
        assert alt in bericht
        if ausgabe:
            assert bericht.index(alt) < bericht.index(f"## Bau-Nachlauf (Exit {rc})")
            # #5815 / Fund 3: der Graph wiederholt den Fehl-Nachlauf dreimal;
            # Text nur einmal, jeder neue Kopf verweist auf die Textrunde.
            assert bericht.count(ausgabe) == 1
            # TEST-Wellen erheben keinen eigenen Bau-HEAD.
            assert f"## Bau-Nachlauf (Exit {rc}) · Runde 6 · Stand unbekannt" in bericht
            assert bericht.endswith("Ausgabe wortgleich mit Runde 4")
        else:
            # #5815 / Fund 3: auch leere Nachlaeufe bleiben mit Stand sichtbar.
            # TEST-Wellen erheben keinen eigenen Bau-HEAD.
            assert "## Bau-Runde 2 (Exit 0; Stand unbekannt)" in bericht
            assert bericht.endswith("keine Ausgabe")


@pytest.mark.parametrize("antwort", ["go", "halt_verwerfen", "bindet"])
def test_5341_go_am_audit_halt_vererbt_keinen_mangel(welt, bericht_patch, antwort):
    # Anders als Beispiel 6: Entscheidung verhindert Erbe, nicht die Rundenzaehlung.
    w = welt()
    _welt_5341(w, bericht_patch)
    st = w.zustand()
    halt = gp.run(st, steuer_profil="test")
    assert halt.get("__interrupt__")
    if antwort == "halt_verwerfen":
        _erg, eintritt, err, ab = w.lauf2(von="bau", halt_verwerfen=True)
        assert gt.nachbesserungs_runden(eintritt) == 1
        assert "BLOCKER-R1" in w.baue(ab)[0][2]
        assert "entschieden" not in _erbe_zeile(err)
        return
    halt = gp.run(st, fortsetzen="bindet", steuer_profil="test")
    assert halt.get("__interrupt__")
    assert gt.nachbesserungs_runden(halt) == 1
    if antwort == "bindet":
        _erg, eintritt, err, ab = w.lauf2(von="bau", halt_verwerfen=True)
        assert gt.nachbesserungs_runden(eintritt) == 2
        for n in (1, 2):
            assert f"BLOCKER-R{n}" in w.baue(ab)[0][2]
        assert "entschieden" not in _erbe_zeile(err)
        return
    ende = gp.run(st, fortsetzen="go", steuer_profil="test")
    assert not ende.get("__interrupt__")
    assert gt.nachbesserungs_runden(ende) == 1
    _erg, eintritt, err, ab = w.lauf2(von="bau")
    _ist_null(eintritt)
    assert "BLOCKER-R" not in w.baue(ab)[0][2]
    assert "entschieden" in _erbe_zeile(err)


def test_5341_audit_go_vererbt_keinen_mangel(welt, bericht_patch):
    # Anders als Beispiel 26: GO nach geerbtem NO-GO behaelt die echten Runden,
    # aber weder Maengel noch geerbter Wortlaut gelangen in Lauf 3.
    w = welt()
    _welt_5341(w, bericht_patch)
    offen = w.lauf1()
    assert gt.nachbesserungs_runden(offen) == 2
    _welt_5341(w, bericht_patch, audit_go_ab=4)
    ende, eintritt, _err, _ab = w.lauf2(von="bau")
    assert gt.nachbesserungs_runden(eintritt) == 3
    assert ende["pruefen_verdict"] == "GO"
    assert gt.nachbesserungs_runden(ende) == 3
    _erg, eintritt, err, ab = w.lauf2(von="bau")
    _ist_null(eintritt)
    assert "BLOCKER-R" not in w.baue(ab)[0][2]
    assert "Audit ist GO" not in w.baue(ab)[0][2]
    assert "entschieden" in _erbe_zeile(err)
