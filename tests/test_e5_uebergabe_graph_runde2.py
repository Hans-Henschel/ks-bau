"""Runde 2 (#2224 E5): Tests zu den Audit-Einwaenden 1, 2, 4, 5, 6.
`tests/test_e5_uebergabe_graph.py` bleibt unveraendert; Hilfen kommen von dort."""
from pathlib import Path

from test_e5_uebergabe_graph import (  # noqa: F401
    LAUF, LOG, MARKE_FUELLSTAND, MARKE_URTEIL, PRUEF_KOPF, WURZEL, finding, gp, lies, ug,
    werkstatt, zustand, ts, _marken_maengel, _uebergabe_text, rolle,
)


import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert test_e5_uebergabe_graph (faehrt `landen --nur-pruefen` in "
                         "der Git-Welt mit lokalem Bare-origin); Ordner, Zweig und Commit-Verlauf "
                         "gibt es nur in einem echten git",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)


@pytest.fixture(autouse=True)
def _ordner_passt_zu_ticket(monkeypatch):
    """Vorgabe in diesen Tests: Der Ordner gehoert zu Ticket 2224 (Runde 5 prueft das Gegenteil eigens)."""
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda w: ("2224", ""))


def test_einwand_1_abbruch_node_ohne_ticket_kennung_schreibt_nichts(tmp_path, monkeypatch):
    """Schreib-Sperre: `welle_id "W-X"` ohne `workspace_root` laesst `Uebergabe.md` unberuehrt."""
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda s: str(ordner))
    st = zustand([finding("aaaa11112222", "0")], welle_id="W-X")
    gp._uebergabe_schreiben(st)
    assert not (ordner / "Uebergabe.md").exists()


def test_einwand_1_ticket_kennung_schreibt(tmp_path, monkeypatch):
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda s: str(ordner))
    monkeypatch.setattr(gp, "_fremd_reihe", lambda s, w: False)
    gp._uebergabe_schreiben(zustand([finding("aaaa11112222", "0")], workspace_root=str(ordner),
                                    uebergabe_lauf=True))
    assert MARKE_URTEIL in lies(ordner)


def test_runde4_ohne_lauf_kennzeichen_schreibt_nichts(tmp_path, monkeypatch):
    """Zustand wie `main` ohne `--uebergabe-schreiben` (Feld ausdruecklich False), auch mit
    `ticket-2224`: nichts geschrieben (Runde 8 ersetzt das fruehere Lauf-Kennzeichen)."""
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda s: str(ordner))
    for welle in ("W-X", "ticket-2224"):
        st = zustand([finding("aaaa11112222", "0")], welle_id=welle, uebergabe_lauf=False)
        gp._uebergabe_schreiben(st)
        assert not (ordner / "Uebergabe.md").exists()


def test_runde4_normaler_start_ohne_workspace_root_schreibt(tmp_path, monkeypatch):
    """Zustand wie im normalen Start: Wurzel nur Rueckfall, aber Lauf-Kennzeichen gesetzt."""
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "REPO_ROOT", ordner)
    monkeypatch.setattr(gp, "_fremd_reihe", lambda s, w: False)
    st = zustand([finding("aaaa11112222", "0")], welle_id="ticket-2224", uebergabe_lauf=True)
    st.pop("workspace_root", None)
    gp._uebergabe_schreiben(st)
    assert MARKE_URTEIL in lies(ordner)


def test_runde4_teil_ende_und_hinweis_ende_schreiben():
    quelle = Path(gp.__file__).read_text(encoding="utf-8")
    assert quelle.count("_uebergabe_schreiben(final_state") >= 2


def test_runde4_graph_keine_no_go_zeile_gekennzeichnet_und_lesbar(tmp_path):
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand([]), ordner, lauf_id=LAUF, log_pfad=LOG)
    assert "keine no-go<!-- graph -->" in lies(ordner)
    import re
    text = re.sub(r"<!--.*?-->", "", lies(ordner), flags=re.DOTALL)
    zeilen = [z for z in text.split("## NO-GO-Vermerke", 1)[1].split("\n## ", 1)[0].splitlines()
              if z.strip()]
    assert ts._nogovermerke_lesen(zeilen) == ([], [])


def test_runde4_router_zeile_keine_no_go_bleibt_nogo_wird_angehaengt(tmp_path):
    ordner = werkstatt(tmp_path)
    (ordner / "Uebergabe.md").write_text("## NO-GO-Vermerke\nkeine no-go\n", encoding="utf-8")
    ug().schreibe_uebergabe(zustand([finding("cccc11112222", "1")]), ordner,
                            lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    assert "keine no-go\n" in text
    assert "cccc11112222 1 " + MARKE_URTEIL in text


def test_runde4_offener_fuellstand_wird_durch_wert_ersetzt(tmp_path):
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand([]), ordner, lauf_id=LAUF, log_pfad=LOG)
    assert MARKE_FUELLSTAND in lies(ordner)
    ug().schreibe_uebergabe(zustand([], fuellstand="41 % · get_usage"), ordner,
                            lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    assert MARKE_FUELLSTAND not in text
    assert "- Wert: 41 %" in text and "- Quelle: get_usage" in text


def test_runde4_router_fuellstand_bleibt(tmp_path):
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand([]), ordner, lauf_id=LAUF, log_pfad=LOG)
    t = lies(ordner).replace("- Wert: " + MARKE_FUELLSTAND, "- Wert: 12 %")
    (ordner / "Uebergabe.md").write_text(t, encoding="utf-8")
    ug().schreibe_uebergabe(zustand([], fuellstand="41 % · x"), ordner, lauf_id=LAUF, log_pfad=LOG)
    assert "- Wert: 12 %" in lies(ordner) and "41 %" not in lies(ordner)


def test_runde3_halt_vor_audit_schreibt_ohne_keine_no_go(tmp_path, monkeypatch):
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "_fremd_reihe", lambda s, w: False)
    st = zustand([], workspace_root=str(ordner), uebergabe_lauf=True)
    st.pop("pruefen_report", None)
    gp._uebergabe_schreiben(st, audit_gelaufen=False)
    text = lies(ordner)
    assert "keine no-go" not in text
    assert "Füllstand: offen" in text


def test_runde3_fuellstand_beim_fortsetzen_im_quelltext_uebernommen():
    quelle = Path(gp.__file__).read_text(encoding="utf-8")
    assert 'profil_feld["fuellstand"] = state_in["fuellstand"]' in quelle


def test_einwand_2_platz_als_text_und_fehlender_platz(tmp_path):
    """`pruef_platz` kommt als Text "1" aus gegencheck an; fehlt er, gilt der Slot im Bericht."""
    ordner = werkstatt(tmp_path)
    f_text = finding("aaaa11112222", "1")
    f_fehlt = finding("bbbb11112222", None)
    f_fehlt.pop("pruef_platz")
    # Slot 0 = erster Eintrag (f_fehlt), Slot 1 = f_text
    ug().schreibe_uebergabe(zustand([f_fehlt, f_text]), ordner, lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    assert "aaaa11112222 1 " + MARKE_URTEIL in text
    assert "bbbb11112222 0 " + MARKE_URTEIL in text
    assert "fehlt:platz" not in text


def test_einwand_4_keine_no_go_weicht_dem_nogo_router_zeilen_bleiben(tmp_path):
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand([]), ordner, lauf_id=LAUF, log_pfad=LOG)
    assert "keine no-go" in lies(ordner)
    ug().schreibe_uebergabe(zustand([finding("aaaa11112222", "0")]), ordner,
                            lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    assert "keine no-go" not in text
    assert "aaaa11112222 0 " + MARKE_URTEIL in text
    # Router-Zeile `keine NO-GO` (andere Schreibweise) bleibt Byte fuer Byte
    ordner2 = werkstatt(tmp_path / "zwei")
    (ordner2 / "Uebergabe.md").write_text("## NO-GO-Vermerke\nkeine NO-GO\n", encoding="utf-8")
    ug().schreibe_uebergabe(zustand([finding("cccc11112222", "1")]), ordner2,
                            lauf_id=LAUF, log_pfad=LOG)
    assert "keine NO-GO\n" in lies(ordner2)


def test_einwand_5_zweite_tabelle_im_selben_abschnitt_zaehlt_nicht(tmp_path):
    plan = ("## Prüfungen\n\n" + PRUEF_KOPF + "\n"
            "| audit | l | m | stimmte | p |\n\n"
            "| Frage | Antwort |\n|---|---|\n"
            "| x | y | Z " + MARKE_FUELLSTAND + " |\n")
    maengel = _marken_maengel(tmp_path, plaene={"plan/BAUPLAN_X.md": plan})
    assert maengel == []
    plan3 = plan.replace("| audit | l | m | stimmte | p |", "| audit | l | m %s |" % MARKE_FUELLSTAND)
    assert len(_marken_maengel(tmp_path, plaene={"plan/BAUPLAN_Y.md": plan3})) == 1


def test_einwand_6_nogo_ohne_begruendung_wird_nicht_offen_geschrieben(tmp_path, capsys):
    ordner = werkstatt(tmp_path)
    leer = finding("dddd11112222", "0", raw="", blockers=[], einwaende=[])
    ug().schreibe_uebergabe(zustand([leer]), ordner, lauf_id=LAUF, log_pfad=LOG)
    assert MARKE_URTEIL not in lies(ordner)
    assert "ohne Begruendung" in capsys.readouterr().err
    assert ug().nogos_fortschreiben([], {"findings": [leer]}) == []


# --- Runde 5 ------------------------------------------------------------------------------

def test_runde5_ordner_gehoert_zur_nummer(tmp_path, monkeypatch, capsys):
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda s: str(ordner))
    monkeypatch.setattr(gp, "_fremd_reihe", lambda s, w: False)
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda w: ("2224", ""))
    st = zustand([finding("aaaa11112222", "0")], welle_id="ticket-4711", uebergabe_lauf=True)
    gp._uebergabe_schreiben(st)
    assert not (ordner / "Uebergabe.md").exists()
    assert "gehoert nicht" in capsys.readouterr().err
    # nicht feststellbar: ebenfalls nichts
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda w: (None, "kein Zweig"))
    gp._uebergabe_schreiben(dict(st, welle_id="ticket-2224"))
    assert not (ordner / "Uebergabe.md").exists()
    # passende Nummer: geschrieben
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda w: ("2224", ""))
    gp._uebergabe_schreiben(dict(st, welle_id="ticket-2224"))
    assert MARKE_URTEIL in lies(ordner)


def test_runde5_statischer_halt_schreibt_im_quelltext():
    quelle = Path(gp.__file__).read_text(encoding="utf-8")
    teil = quelle.split('final_state["statisch_halt_vor"]', 1)[1][:600]
    assert "_uebergabe_schreiben(final_state" in teil


def test_runde5_keine_doppelzeile_bei_fehlender_id(tmp_path):
    ordner = werkstatt(tmp_path)
    f = finding(None, "0")
    for _ in range(2):
        ug().schreibe_uebergabe(zustand([f]), ordner, lauf_id=LAUF, log_pfad=LOG)
    assert lies(ordner).count(MARKE_URTEIL) == 1


def test_runde5_keine_no_go_nur_nach_audit(tmp_path, monkeypatch):
    assert gp._audit_lief(zustand([])) is True            # leerer Bericht, aber gesetzt
    st = zustand([])
    st.pop("pruefen_report")
    assert gp._audit_lief(st) is False
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda s: str(ordner))
    monkeypatch.setattr(gp, "_fremd_reihe", lambda s, w: False)
    gp._uebergabe_schreiben(dict(st, uebergabe_lauf=True))   # Abbruch ohne Audit
    assert "keine no-go" not in lies(ordner)


def test_runde5_geruestzeile_nicht_doppelt_gefuellt(tmp_path):
    ordner = werkstatt(tmp_path)
    (ordner / "Uebergabe.md").write_text(
        "## Modelle je Rolle\n- Bau:\n- Bau: router/modell\n", encoding="utf-8")
    ug().schreibe_uebergabe(zustand([]), ordner, lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    gefuellt = [z for z in text.splitlines() if z.startswith("- Bau:") and z[6:].strip()]
    assert gefuellt == ["- Bau: router/modell"]


def test_runde5_zweite_tabelle_ohne_leerzeile_beendet_pruefzeilen_tabelle(tmp_path):
    plan = ("## Pr\u00fcfungen\n\n" + PRUEF_KOPF + "\n|---|---|---|---|---|\n"
            "| audit | l | m | stimmte | p |\n"
            "| Frage | Antwort |\n|---|---|\n"
            "| x | y | Z " + MARKE_FUELLSTAND + " |\n")
    assert _marken_maengel(tmp_path, plaene={"plan/BAUPLAN_Z.md": plan}) == []


# --- Runde 6 ------------------------------------------------------------------------------

def test_runde6_audit_modelle_aller_runden(tmp_path):
    """Runde 6 Punkt 1: die Pruefer-Modelle jeder Audit-Runde stehen in "Modelle je Rolle" -
    auch die der GO-Runden frueherer Runden (additiv gesammelt), nicht nur die des letzten Berichts."""
    ordner = werkstatt(tmp_path)
    st = zustand([finding("eeee11112222", "0", verdict="GO", cli="pi", model="runde2")],
                 audit_modelle=[{"cli": "claude", "model": "runde1"},
                                {"cli": "codex", "model": "runde1"}],
                 audit_nogos=[finding("aaaa11112222", "1", cli="claude", model="runde1nogo")])
    ug().schreibe_uebergabe(st, ordner, lauf_id=LAUF, log_pfad=LOG)
    (zeile,) = rolle(lies(ordner), "Audit")
    assert zeile == ("- Audit: claude/runde1 · codex/runde1 · pi/runde2 · "
                     "claude/runde1nogo")


def test_runde6_pruefen_node_sammelt_modelle_additiv():
    """Runde 6 Punkt 1: `pruefen_node` uebernimmt die Modelle der Runde additiv in `audit_modelle`."""
    quelle = Path(gp.__file__).read_text(encoding="utf-8")
    assert '"audit_modelle": _uebergabe_graph.modelle_fortschreiben(' in quelle
    runde1 = {"findings": [{"cli": "claude", "model": "a", "verdict": "GO"},
                           {"cli": "codex", "model": "b"}]}
    runde2 = {"findings": [{"cli": "pi", "model": "c", "verdict": "NO-GO"}]}
    stand = ug().modelle_fortschreiben([], runde1)
    stand = ug().modelle_fortschreiben(stand, runde2)
    assert stand == [{"cli": "claude", "model": "a"}, {"cli": "codex", "model": "b"},
                     {"cli": "pi", "model": "c"}]


def test_runde6_nur_die_volle_fuellstand_marke_blockt(tmp_path):
    """Runde 6 Punkt 3: geblockt wird nur die volle Marke `Fuellstand: offen (Router misst am
    Stopp)`; `Fuellstand: offenbar nicht messbar` ist keine offene Marke."""
    assert _marken_maengel(
        tmp_path, _uebergabe_text(a8="- Wert: Füllstand: offenbar nicht messbar\n- Quelle: x")) == []
    voll = _uebergabe_text(a8="- Wert: %s\n- Quelle: fehlt: x" % MARKE_FUELLSTAND)
    assert len(_marken_maengel(tmp_path, voll)) == 1


def test_runde6_doppelschutz_ganze_zeile_ohne_router_urteilsteil(tmp_path):
    """Runde 6 Punkt 4: zwei verschiedene NO-GOs ohne Pruefungs-ID und ohne Platz kollidieren
    nicht; Schluessel ist der ganze Zeilentext ohne `Router-Urteil: offen`."""
    ordner = werkstatt(tmp_path)
    a = finding(None, None, cli="claude", model="m1", raw="Erster Befund")
    b = finding(None, None, cli="codex", model="m2", raw="Zweiter Befund")
    for f in (a, b):
        ug().schreibe_uebergabe(zustand([], audit_nogos=[f]), ordner, lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    assert "Erster Befund" in text and "Zweiter Befund" in text
    ug().schreibe_uebergabe(zustand([], audit_nogos=[b]), ordner, lauf_id=LAUF, log_pfad=LOG)
    assert lies(ordner).count("Zweiter Befund") == 1      # identische Zeile nie zweimal


def test_runde6_bytegenau_ohne_abschliessendes_zeilenende(tmp_path):
    """Nachbesserung Pruefung Runde 1 (pi/gpt-6-luna): eine vorhandene Uebergabe, die ohne
    Zeilenende endet, wird Byte fuer Byte als Anfang erhalten; das `\n` kommt nur als Anhang."""
    ordner = werkstatt(tmp_path)
    vorher = b"## Was und warum\nRouter-Text ohne Zeilenende"
    (ordner / "Uebergabe.md").write_bytes(vorher)
    ug().schreibe_uebergabe(zustand([finding("aaaa11112222", "0")]), ordner, lauf_id=LAUF, log_pfad=LOG)
    roh = (ordner / "Uebergabe.md").read_bytes()
    assert roh.startswith(vorher)
    assert "aaaa11112222 0 " + MARKE_URTEIL in roh.decode("utf-8")
    # Anhang in den letzten Abschnitt, wenn der letzte Abschnitt ohne Zeilenende endet.
    ordner2 = werkstatt(tmp_path / "zwei")
    vorher2 = b"## NO-GO-Vermerke\nkeine no-go"
    (ordner2 / "Uebergabe.md").write_bytes(vorher2)
    ug().schreibe_uebergabe(zustand([finding("bbbb33334444", "1")]), ordner2, lauf_id=LAUF, log_pfad=LOG)
    roh2 = (ordner2 / "Uebergabe.md").read_bytes()
    assert roh2.startswith(vorher2)
    assert "bbbb33334444 1 " + MARKE_URTEIL in roh2.decode("utf-8")


def test_nachbesserung_fremd_reihe_echter_pfad(tmp_path, monkeypatch, capsys):
    """Hinweis Pruefung Runde 1: der echte `_fremd_reihe`-Pfad (ohne Monkeypatch von
    `_fremd_reihe`) blockt ueber `ticket_sitzung._ticket_projekt`; kein Fremd-Projekt schreibt."""
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda s: str(ordner))
    st = zustand([finding("aaaa11112222", "0")], workspace_root=str(ordner), uebergabe_lauf=True)
    monkeypatch.setattr(ts, "_ticket_projekt", lambda nr: "fremd-projekt")
    gp._uebergabe_schreiben(st)
    assert not (ordner / "Uebergabe.md").exists()
    assert "Fremd-Reihe" in capsys.readouterr().err
    monkeypatch.setattr(ts, "_ticket_projekt", lambda nr: None)
    gp._uebergabe_schreiben(st)
    assert MARKE_URTEIL in lies(ordner)
    assert "eingetragen" in capsys.readouterr().err


# --- Runde 7 ------------------------------------------------------------------------------

def test_runde7_doppelschutz_mit_id_unabhaengig_von_lauf_und_log(tmp_path):
    """Runde 7 Punkt 1: dasselbe Finding mit anderer Lauf-ID/Log-Pfad -> genau eine Zeile; auch
    eine vom Router beurteilte Zeile mit demselben (ID, Platz) verhindert das Anhaengen."""
    ordner = werkstatt(tmp_path)
    st = zustand([finding("aaaa11112222", "0")])
    ug().schreibe_uebergabe(st, ordner, lauf_id="LAUF-1", log_pfad="log-1.txt")
    ug().schreibe_uebergabe(st, ordner, lauf_id="LAUF-2", log_pfad="log-2.txt")
    assert lies(ordner).count("aaaa11112222 0 " + MARKE_URTEIL) == 1
    ordner2 = werkstatt(tmp_path / "beurteilt")
    (ordner2 / "Uebergabe.md").write_text(
        "## NO-GO-Vermerke\naaaa11112222 0 stimmte Grund\n", encoding="utf-8")
    ug().schreibe_uebergabe(st, ordner2, lauf_id="LAUF-3", log_pfad="log-3.txt")
    assert MARKE_URTEIL not in lies(ordner2)


def test_runde7_doppelschutz_ohne_id_ohne_lauf_und_log(tmp_path):
    ordner = werkstatt(tmp_path)
    f = finding(None, None, cli="claude", model="m1", raw="Befund ohne ID")
    ug().schreibe_uebergabe(zustand([], audit_nogos=[f]), ordner, lauf_id="L1", log_pfad="a.txt")
    ug().schreibe_uebergabe(zustand([], audit_nogos=[f]), ordner, lauf_id="L2", log_pfad="b.txt")
    assert lies(ordner).count("Befund ohne ID") == 1


def test_runde7_graph_rollenzeile_wird_fortgeschrieben_routerzeile_nicht(tmp_path):
    ordner = werkstatt(tmp_path)
    a = dict(cli="claude", model="a")
    b = dict(cli="codex", model="b")
    ug().schreibe_uebergabe(zustand([], audit_modelle=[a]), ordner, lauf_id=LAUF, log_pfad=LOG)
    ug().schreibe_uebergabe(zustand([], audit_modelle=[a, b]), ordner, lauf_id=LAUF, log_pfad=LOG)
    (zeile,) = rolle(lies(ordner), "Audit")
    assert "claude/a" in zeile and "codex/b" in zeile
    ordner2 = werkstatt(tmp_path / "router")
    (ordner2 / "Uebergabe.md").write_text("## Modelle je Rolle\n- Audit: x\n", encoding="utf-8")
    ug().schreibe_uebergabe(zustand([], audit_modelle=[a]), ordner2, lauf_id=LAUF, log_pfad=LOG)
    assert "- Audit: x\n" in (ordner2 / "Uebergabe.md").read_text(encoding="utf-8")
    assert rolle(lies(ordner2), "Audit") == ["- Audit: x"]


def test_runde7_gekennzeichnete_zeilen_gelten_als_gefuellt(tmp_path):
    """`_abschnitte_zerlegen` (Grundlage von `_uebergabe_lesen`) liest die Graph-Zeile als gefuellt."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand([], audit_modelle=[dict(cli="claude", model="a")]),
                            ordner, lauf_id=LAUF, log_pfad=LOG)
    abschnitte = ts._abschnitte_zerlegen((ordner / "Uebergabe.md").read_text(encoding="utf-8"))
    assert any("claude/a" in z for z in abschnitte["Modelle je Rolle"])


# ==============================================================================================
# Runde 8: nur der Starter schaltet das Schreiben ein; Fuellstand wird fortgeschrieben
# ==============================================================================================

def test_runde8_main_ohne_angabe_schreibt_nichts_in_repo_root(tmp_path, monkeypatch):
    """Router-Messung nachgebaut: Ordner-Nummer gepatcht (wie in test_graph_stufe1_e4_invarianten),
    Wurzel = Rueckfall REPO_ROOT (nach tmp_path umgeleitet), Zustand wie `main` ohne die Angabe."""
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "REPO_ROOT", ordner)
    monkeypatch.setattr(gp, "_fremd_reihe", lambda s, w: False)
    st = zustand([finding("aaaa11112222", "0")], uebergabe_lauf=False)
    gp._uebergabe_schreiben(st)
    gp._uebergabe_schreiben(dict(st, landung=True))
    assert not (ordner / "Uebergabe.md").exists()


def test_runde8_mit_angabe_schreibt(tmp_path, monkeypatch):
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "REPO_ROOT", ordner)
    monkeypatch.setattr(gp, "_fremd_reihe", lambda s, w: False)
    gp._uebergabe_schreiben(zustand([finding("aaaa11112222", "0")], uebergabe_lauf=True))
    assert MARKE_URTEIL in lies(ordner)


def test_runde8_abschluss_node_ohne_angabe_schreibt_nichts(tmp_path, monkeypatch):
    """Auch der Landungs-Weg (frueher `landung=True`) umgeht die Sperre nicht mehr."""
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "_abschluss_bereit", lambda s: True)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda s: str(ordner))
    monkeypatch.setattr(gp, "_lauf_log_griff", lambda: None)
    monkeypatch.setattr(gp, "_lauf_zusatz_drucken", lambda **k: None)
    monkeypatch.setattr(gp.subprocess, "run",
                        lambda c, **k: type("R", (), dict(returncode=0, stdout="", stderr=""))())
    gp.abschluss_node(zustand([finding("aaaa11112222", "0")], uebergabe_lauf=False))
    assert not (ordner / "Uebergabe.md").exists()


def test_runde8_main_ohne_und_mit_angabe_router_messung(tmp_path, monkeypatch):
    """Router-Messung wie in `test_graph_stufe1_e4_invarianten.py` nachgebaut: `main` mit
    gepatchter Ordner-Nummer (4711), Wurzel = Rueckfall REPO_ROOT (nach tmp_path umgeleitet).
    Ohne `--uebergabe-schreiben` schreibt der Zustand aus `main` nichts, mit der Angabe schreibt er."""
    ordner = werkstatt(tmp_path)
    monkeypatch.setattr(gp, "REPO_ROOT", ordner)
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda w: ("4711", ""))
    monkeypatch.setattr(gp, "_fremd_reihe", lambda s, w: False)

    class _Weiter(Exception):
        pass

    gesehen = {}

    def fake_run(state_in, **kw):
        gesehen.update(state_in)
        raise _Weiter()

    monkeypatch.setattr(gp, "run", fake_run)
    task = tmp_path / "task.md"
    task.write_text("bau das", encoding="utf-8")
    basis = [
        "--welle-id", "ticket-4711", "--set-id", "ticket-4711",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", str(task), "--build-out-dir", "out",
        "--test-path", "tests/x_test.py", "--native", "claude",
        "--prompt-file", "p.md", "--produktiv",
        "--konzept-doc", "keins", "--hauptplan-doc", "plan.md",
    ]
    with pytest.raises(_Weiter):
        gp.main(basis)
    assert gesehen["uebergabe_lauf"] is False
    gp._uebergabe_schreiben(gesehen)
    assert not (ordner / "Uebergabe.md").exists()

    with pytest.raises(_Weiter):
        gp.main(basis + ["--uebergabe-schreiben"])
    assert gesehen["uebergabe_lauf"] is True
    gp._uebergabe_schreiben(gesehen)
    assert (ordner / "Uebergabe.md").exists()


def test_runde8_fuellstand_wird_fortgeschrieben(tmp_path):
    """41 % · A, dann 55 % · B: der Graph ersetzt seine eigene gekennzeichnete Zeile."""
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand([], fuellstand="41 % · A"), ordner, lauf_id=LAUF, log_pfad=LOG)
    ug().schreibe_uebergabe(zustand([], fuellstand="55 % · B"), ordner, lauf_id=LAUF, log_pfad=LOG)
    text = lies(ordner)
    assert "- Wert: 55 %" in text and "- Quelle: B" in text
    assert "41 %" not in text and "- Quelle: A" not in text


def test_runde8_router_fuellstand_ohne_kennzeichen_bleibt(tmp_path):
    ordner = werkstatt(tmp_path)
    ug().schreibe_uebergabe(zustand([]), ordner, lauf_id=LAUF, log_pfad=LOG)
    t = lies(ordner).replace("- Wert: " + MARKE_FUELLSTAND, "- Wert: 12 %")
    (ordner / "Uebergabe.md").write_text(t, encoding="utf-8")
    ug().schreibe_uebergabe(zustand([], fuellstand="55 % · B"), ordner, lauf_id=LAUF, log_pfad=LOG)
    assert "- Wert: 12 %" in lies(ordner) and "55 %" not in lies(ordner)
