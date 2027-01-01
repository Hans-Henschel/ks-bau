"""E1: echte Eskalations-/Knotenentscheidungen, nur externe Laeufe ersetzt.

Abhaengigkeiten: eskalation, Graph, gate_vorflug und plan_fingerprint;
Bestandstests bleiben unveraendert. Keine Modell-, Netz- oder Git-Laeufe.
"""
import pytest

from tests import test_graph_beispiel_kette as bk
from tests import test_wfix2_beispiele as wk

es = wk.es
gp = bk.gp
_ECHTER_AUFTRAG = gp._auftrag_mit_diff


def _audit_state(**over):
    # E2 Runde 4: Freigabe erfordert einen Herkunftsbeleg am NO-GO-Log.
    werte = dict(bau_meldung_art="leer", e2_maengel=["Einwand im Wortlaut"],
                 e2_report_fp="bericht-neu", eskalation_log=[{
                     "quelle": "pruefung", "situation": "PRUEF_NO_GO",
                     "e2_report_fp": "bericht-neu", "ziel": "bauen", "abbruch": False}])
    werte.update(over)
    return wk._state(**werte)


@pytest.mark.parametrize("wiederholung", [False, True])
def test_leerer_nachbau_reicht_offenen_einwand_an_pruefer(tmp_path, monkeypatch, wiederholung):
    st = _audit_state()
    ent = es.entscheide(st, None, "test")
    assert ent.ziel == "ende" and not ent.abbruch
    st["eskalation_log"].append({"quelle": "test", "situation": ent.situation.value})
    if wiederholung:
        st["eskalation_log"].append({"quelle": "pruefung", "situation": "PRUEF_INFRA"})
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Pruefauftrag", encoding="utf-8")
    st.update(prompt_file=str(prompt), workspace_root=str(tmp_path),
              e2_maengel=["alter Einwand", "Wortlaut\nmit zweiter Zeile"],
              bau_meldung="Bauer sagt: nichts geaendert.")
    texte = []

    def lauf(cmd, **kwargs):
        if cmd[0] == "git":
            return bk._Fertig(0, b"abc123\n" if any(x in cmd for x in ("merge-base", "rev-parse")) else b"", b"")
        if "--prompt-file" in cmd:
            from pathlib import Path
            texte.append(Path(cmd[cmd.index("--prompt-file") + 1]).read_text(encoding="utf-8"))
        return bk._Fertig(0, '{"findings": []}')

    monkeypatch.setattr(gp.subprocess, "run", lauf)
    monkeypatch.setattr(gp, "_auftrag_mit_diff", _ECHTER_AUFTRAG)
    gp.pruefen_node(st)
    assert "Offener Einwand aus der Vorrunde" in texte[0]
    assert st["e2_maengel"][-1] in texte[0] and st["bau_meldung"] in texte[0]
    assert "Der Bauer hat daraufhin nichts geändert. Urteile ausdrücklich, ob dieser Einwand erledigt ist; ist er es nicht, ist das ein NO-GO." in texte[0]
    st = _audit_state()
    st["e2_maengel"] = []
    ent = es.entscheide(st, None, "test")
    assert ent.situation.value == "BAU_MELDUNG" and ent.abbruch


@pytest.mark.parametrize("werkzeugausfall", [False, True])
def test_alter_einwand_ersetzt_juengsten_nicht(tmp_path, monkeypatch, werkzeugausfall):
    import hashlib
    import json

    alt = {"findings": [{"verdict": "NO-GO", "blockers": ["alter Einwand"]}]}
    neu = {"findings": [{"verdict": "NO-GO", "blockers": []}]}
    fp = lambda report: hashlib.sha256(json.dumps(report, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    st = _audit_state(e2_report_fp=fp(alt), pruefen_report=neu, letzte_quelle="pruefung")
    maengel, angehaengt, marke = gp.e2_maengel_fortschreiben(st)
    assert not angehaengt and marke == fp(alt)
    st.update(e2_maengel=maengel, e2_report_fp=marke)
    st["eskalation_log"][-1]["e2_report_fp"] = fp(neu)
    if werkzeugausfall:
        st["eskalation_log"].append({"quelle": "bau", "situation": "BAU_WERKZEUG_AUSFALL"})
    assert es.entscheide(st, None, "test").situation.value == "BAU_MELDUNG"
    # Ein aktueller Wortlaut darf dagegen weiter und muss auch hinter dem
    # Werkzeug-Ausfall im echten Pruefauftrag erscheinen.
    frisch = {"findings": [{"verdict": "NO-GO", "blockers": ["juengster Einwand"]}]}
    st["pruefen_report"] = frisch
    maengel, angehaengt, marke = gp.e2_maengel_fortschreiben(st)
    assert angehaengt and marke == fp(frisch)
    st.update(e2_maengel=maengel, e2_report_fp=marke)
    st["eskalation_log"][0]["e2_report_fp"] = fp(frisch)
    assert es.entscheide(st, None, "test").situation.value == "NACHBAU_LEER"
    st["eskalation_log"].append({"quelle": "test", "situation": "NACHBAU_LEER"})
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Pruefen", encoding="utf-8")
    st.update(prompt_file=str(prompt), workspace_root=str(tmp_path))
    texte = []

    def lauf(cmd, **kwargs):
        if cmd[0] == "git":
            return bk._Fertig(0, b"abc123\n" if any(x in cmd for x in ("merge-base", "rev-parse")) else b"", b"")
        from pathlib import Path
        texte.append(Path(cmd[cmd.index("--prompt-file") + 1]).read_text(encoding="utf-8"))
        return bk._Fertig(0, '{"findings": []}')

    monkeypatch.setattr(gp.subprocess, "run", lauf)
    monkeypatch.setattr(gp, "_auftrag_mit_diff", _ECHTER_AUFTRAG)
    gp.pruefen_node(st)
    assert "Offener Einwand aus der Vorrunde" in texte[0]
    assert "juengster Einwand" in texte[0]
    assert "Einwand im Wortlaut" not in texte[0]


def test_ersetzen_hinweis_nur_beim_eigenen_block(tmp_path, monkeypatch):
    st, _ = _vorlage(tmp_path, monkeypatch)
    pfad = tmp_path / bk.PLAN_REL
    text = pfad.read_text(encoding="utf-8")
    fremd = text.replace("Demo-Zustand A", "Anderer Zustand")
    pfad.write_text(text + "\n## Fremder Block\n" + fremd + "\n**Abnahme:** offen\n", encoding="utf-8")
    fp = gp._plan_pruefwert(tmp_path, st["plan_docs"])[0]
    st.update(freigegebener_plan_fp=fp, erwarteter_plan_fp=fp)
    out = gp.beispiel_node(st)
    assert out["beispiel_abnahme_offen"]
    assert not out["beispiel_zeilen_ersetzen"]


def test_halt_frage_verlangt_ersetzen_alter_abnahme(tmp_path, monkeypatch):
    st, _ = _vorlage(tmp_path, monkeypatch)
    _text_abnehmen(tmp_path)
    pfad = tmp_path / bk.PLAN_REL
    fp = gp._plan_pruefwert(tmp_path, st["plan_docs"])[0]
    st.update(freigegebener_plan_fp=fp, erwarteter_plan_fp=fp)
    st.update(gp.beispiel_node(st))
    frage = gp._beispiel_halt_frage(st)
    assert "Die vorhandenen Test- und Abnahme-Zeilen des Blocks ersetzen, nicht ergänzen." in frage["frage"]
    text = pfad.read_text(encoding="utf-8")
    pfad.write_text("\n".join(z for z in text.splitlines()
                              if not z.startswith(("**Test:**", "**Abnahme:**"))) + "\n", encoding="utf-8")
    _abnahme(tmp_path, st)
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
    st.update(gp.antwort_halt_node(st))
    assert gp.pruefe_bau_freigabe(st) == (True, "")


def test_leerer_nachbau_nach_audit_nogo_geht_zur_pruefung():
    ent = es.entscheide(_audit_state(), None, "test")
    assert ent.situation.value == "NACHBAU_LEER"
    assert not ent.abbruch and ent.ziel == "ende"


@pytest.mark.parametrize("over", [
    {"test_returncode": 1}, {"bau_meldung_art": "blockiert"},
    {"bau_meldung_art": ""}, {"versuche_inhalt": 0},
    {"test_gate_ok": False}, {"test_returncode": 5},
    # V7: Infra ist ein Sperr-Exit-Code; eine fehlende SHA belegt laut
    # _test_stale() keinen veralteten Lauf. Gate=False prueft echtes Stale.
])
def test_leerer_nachbau_nach_audit_nogo_bleibt_sonst_abbruch(over):
    st = _audit_state()
    st.update(over)
    assert es.entscheide(st, None, "test").abbruch
    # Neue Ablehnung bleibt auch nach leerem Nachbau an der vorhandenen Grenze.
    st = _audit_state(audit_nogo_runden=2, pruefen_returncode=2)
    report = {"findings": [{"verdict": "NO-GO", "blockers": ["belegter Fehler"]}]}
    ent = es.entscheide(st, report, "pruefung")
    assert ent.abbruch
    assert "max_audit_runden" in ent.grund


def _vorlage(tmp_path, monkeypatch, **over):
    (tmp_path / "plan" / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    bk._plan(tmp_path)
    fp = gp._plan_pruefwert(tmp_path, [bk.PLAN_REL])[0]
    st = bk._state(tmp_path, freigegebener_plan_fp=fp,
                   erwarteter_plan_fp=fp, **over)
    stubs = bk.Stubs(tmp_path)
    monkeypatch.setattr(gp.subprocess, "run", stubs)
    return st, stubs


def _abnahme(tmp_path, st, aenderung=""):
    pfad = tmp_path / bk.PLAN_REL
    text = pfad.read_text(encoding="utf-8")
    text += "\n" + "\n".join(st["beispiel_test_zeilen"]) + "\n"
    ziffer = st["beispiel_abnahme_ziffer"]
    if aenderung == "ziffer":
        ziffer = "000000000000"
    text += "**Abnahme:** Hans 2026-11-16 · ok · Prüfziffer " + ziffer + "\n"
    if aenderung == "aussen":
        text = "Zusatz\n" + text
    elif aenderung == "leer_aussen":
        text = "\n" + text
    elif aenderung == "beispiel":
        text = text.replace("Demo-Zustand A", "Demo-Zustand C")
    pfad.write_text(text, encoding="utf-8")


def test_beispiel_kette_laeuft_bei_fehlender_testdatei(tmp_path, monkeypatch, capsys):
    st, stubs = _vorlage(tmp_path, monkeypatch)
    pfad = tmp_path / bk.PLAN_REL
    text = pfad.read_text(encoding="utf-8")
    ziffer = bk.gate_vorflug.beispiel_bloecke(text, str(tmp_path))[0]["abnahme_ziffer"]
    pfad.write_text(text + "**Abnahme:** Hans 2026-11-16 · ok · Prüfziffer "
                    + ziffer + "\n", encoding="utf-8")
    st.update(gp.beispiel_node(st))
    assert stubs.arten == ["schreiber", "pytest", "pruefer"]
    assert st["beispiel_abnahme_offen"]
    assert bk.TEST_REL in capsys.readouterr().err


def _text_abnehmen(tmp_path):
    pfad = tmp_path / bk.PLAN_REL
    text = pfad.read_text(encoding="utf-8")
    ziffer = bk.gate_vorflug.beispiel_bloecke(text, str(tmp_path))[0]["abnahme_ziffer"]
    pfad.write_text(text + "**Abnahme:** Hans 2026-11-16 · ok · Prüfziffer "
                    + ziffer + "\n", encoding="utf-8")


def test_kette_laeuft_auch_wenn_nicht_abgenommener_test_schon_da_ist(tmp_path, monkeypatch, capsys):
    st, stubs = _vorlage(tmp_path, monkeypatch)
    _text_abnehmen(tmp_path)
    ziel = tmp_path / bk.TEST_REL
    ziel.parent.mkdir(parents=True)
    ziel.write_text(bk.GUTER_TEST, encoding="utf-8")
    ergebnis = gp.beispiel_node(st)
    assert stubs.arten == ["schreiber", "pytest", "pruefer"]
    assert ergebnis["beispiel_abnahme_offen"]
    assert bk.TEST_REL in capsys.readouterr().err


def test_nicht_abgenommener_test_neben_abgenommenen_endet_benannt(tmp_path, monkeypatch):
    st, stubs = _vorlage(tmp_path, monkeypatch)
    st.update(gp.beispiel_node(st))
    _abnahme(tmp_path, st)
    stubs.calls.clear()
    neuer_pfad = "tests/test_zusatz.py"
    st["beispiel_tests"] = [neuer_pfad]
    ergebnis = gp.beispiel_node(st)
    grund = ergebnis["beispiel_block_grund"] or ""
    assert neuer_pfad in grund and "neue Abnahme nötig" in grund
    assert stubs.calls == []


def test_bindung_ohne_zeilenumbruch_am_dateiende(tmp_path, monkeypatch):
    st, _ = _vorlage(tmp_path, monkeypatch)
    pfad = tmp_path / bk.PLAN_REL
    pfad.write_text(pfad.read_text(encoding="utf-8").removesuffix("\n"), encoding="utf-8")
    fp = gp._plan_pruefwert(tmp_path, st["plan_docs"])[0]
    st.update(freigegebener_plan_fp=fp, erwarteter_plan_fp=fp)
    st.update(gp.beispiel_node(st))
    _abnahme(tmp_path, st)
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
    st.update(gp.antwort_halt_node(st))
    assert gp.pruefe_bau_freigabe(st) == (True, "")


@pytest.mark.parametrize("phase", ["vorlage", "go"])
def test_plan_aenderung_waehrend_go_bindet_nicht(tmp_path, monkeypatch, phase):
    from pathlib import Path

    st, _ = _vorlage(tmp_path, monkeypatch)
    alt = st["freigegebener_plan_fp"]
    if phase == "go":
        st.update(gp.beispiel_node(st))
        _abnahme(tmp_path, st)
    lesen = Path.read_bytes
    getroffen = []

    def lesen_mit_aenderung(pfad):
        daten = lesen(pfad)
        # Die Fingerprint-Lesungen bleiben echt. Nur das Rest-Lesefenster
        # bekommt deterministisch einen Editor-Speichervorgang nachgestellt.
        if pfad == tmp_path / bk.PLAN_REL and not getroffen:
            getroffen.append(True)
            pfad.write_bytes(b"Zusatz ausserhalb\n" + daten)
        return daten

    monkeypatch.setattr(Path, "read_bytes", lesen_mit_aenderung)
    if phase == "vorlage":
        ergebnis = gp.beispiel_node(st)
        assert ergebnis["beispiel_plan_rest"] is None
    else:
        monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
        st.update(gp.antwort_halt_node(st))
        assert st["freigegebener_plan_fp"] == alt
        assert not gp.pruefe_bau_freigabe(st)[0]
    assert getroffen


def test_gleicher_block_eines_anderen_tickets_stoert_nicht(tmp_path, monkeypatch):
    st, _ = _vorlage(tmp_path, monkeypatch, welle_id="ticket-9010", produktiv=True)
    # V4: Produktiv-Tor separat geprueft; hier keine echten Git-Aufrufe.
    monkeypatch.setattr(gp, "pruefe_invarianten", lambda state: (True, ""))
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda wurzel: ("9010", ""))
    pfad = tmp_path / bk.PLAN_REL
    text = pfad.read_text(encoding="utf-8").replace("# Plan\n\n", "")
    pfad.write_text("**Etappe (#9011)**\n" + text + "\n**Etappe (#9010)**\n" + text,
                    encoding="utf-8")
    fp = gp._plan_pruefwert(tmp_path, st["plan_docs"])[0]
    st.update(freigegebener_plan_fp=fp, erwarteter_plan_fp=fp)
    st.update(gp.beispiel_node(st))
    assert st["beispiel_plan_rest"] is not None
    _abnahme(tmp_path, st)
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
    st.update(gp.antwort_halt_node(st))
    assert gp.pruefe_bau_freigabe(st) == (True, "")


def test_go_ohne_gemerkten_rest_liest_keinen_plan(monkeypatch, capsys):
    state = {"beispiel_abnahme_offen": True}

    def kein_plan_zugriff(state):
        pytest.fail("plan_wurzel darf ohne gemerkten Rest nicht aufgerufen werden")

    monkeypatch.setattr(gp, "plan_wurzel", kein_plan_zugriff)
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
    ergebnis = gp.antwort_halt_node(state)
    assert ergebnis["antwort_halt_grund"] is None
    assert ergebnis["beispiel_abnahme_offen"] is False
    assert gp.route_nach_antwort_halt({**state, **ergebnis}) == "build_node"
    assert "Keine Neu-Bindung: keine gebundene Vorlage gemerkt" in capsys.readouterr().err


def test_abnahme_zeile_nach_beispiel_halt_bindet_neu(tmp_path, monkeypatch):
    st, _ = _vorlage(tmp_path, monkeypatch)
    st.update(gp.beispiel_node(st))
    _abnahme(tmp_path, st)
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
    st.update(gp.antwort_halt_node(st))
    assert gp.pruefe_bau_freigabe(st) == (True, "")
    assert st["erwarteter_plan_fp"] == st["freigegebener_plan_fp"]


@pytest.mark.parametrize("stellung,zeile_sitzung,bindet", [
    ("an", "aus", False),
    ("semi", "aus", False),
    (None, "aus", False),
    ("aus", "aus", True),
    ("semi", "semi", True),
    ("an", None, True),
])
def test_sitzungs_abnahme_bindet_nur_bei_passender_tafel(
        tmp_path, monkeypatch, stellung, zeile_sitzung, bindet):
    st, _ = _vorlage(tmp_path, monkeypatch)
    st.update(gp.beispiel_node(st))
    alt = {feld: st[feld] for feld in (
        "freigegebener_plan_fp", "erwarteter_plan_fp")}
    st["menschlich_bestaetigter_plan_fp"] = alt["freigegebener_plan_fp"]
    alt["menschlich_bestaetigter_plan_fp"] = st["menschlich_bestaetigter_plan_fp"]
    if stellung is None:
        st.pop("halte_beispiele", None)
    else:
        st["halte_beispiele"] = stellung
    _abnahme(tmp_path, st)
    if zeile_sitzung is not None:
        pfad = tmp_path / bk.PLAN_REL
        text = pfad.read_text(encoding="utf-8")
        pfad.write_text(text.replace(
            "Hans 2026-11-16 · ok",
            "Sitzung 2026-11-16 · Halte-Tafel beispiele="
            + zeile_sitzung + " · Zeile 1"), encoding="utf-8")
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
    st.update(gp.antwort_halt_node(st))
    assert gp.pruefe_bau_freigabe(st)[0] is bindet
    if bindet:
        fp = gp._plan_pruefwert(tmp_path, st["plan_docs"])[0]
        assert fp != alt["freigegebener_plan_fp"]
        assert all(st[feld] == fp for feld in alt)
    else:
        assert all(st[feld] == wert for feld, wert in alt.items())


@pytest.mark.parametrize("aenderung", ["aussen", "leer_aussen", "beispiel", "ziffer"])
def test_andere_plan_aenderung_bindet_nicht(tmp_path, monkeypatch, aenderung):
    st, _ = _vorlage(tmp_path, monkeypatch)
    alt = st["freigegebener_plan_fp"]
    st.update(gp.beispiel_node(st))
    _abnahme(tmp_path, st, aenderung)
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
    st.update(gp.antwort_halt_node(st))
    assert st["freigegebener_plan_fp"] == alt
    assert st["erwarteter_plan_fp"] == alt
    assert not gp.pruefe_bau_freigabe(st)[0]
