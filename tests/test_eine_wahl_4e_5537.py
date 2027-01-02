"""4e: echte Startwege bis zur ersetzten Prozess-/Orca-Grenze.
V5: maximal vier unabhaengige Dateien parallel laut Auftrag statt xdist.
"""
import json
from types import SimpleNamespace

import pytest
import eskalation as es
import gegencheck as gc
import kontingent_stand as ks
import model_registry as mr
import modellkarte as mk
import review_lage as rl
import worker_automationen as wa

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-6"
OPUS = "claude-opus-5-6"


@pytest.fixture
def welt(monkeypatch, tmp_path):
    karte = {("claude", m): dict(freigabe={"routing"}, basismodell=m, rang=r,
             einsatz=None, abgestellt=False) for m, r in ((HAIKU, 0), (SONNET, 1), (OPUS, 2))}
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(mr, "alle_kandidaten", lambda: [dict(cli=c, model=m) for c, m in karte])
    monkeypatch.setattr(mr, "hersteller", lambda m: ("anthropic", "Test"))
    monkeypatch.setattr(gc, "familie", lambda m: "anthropic")
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda c: None)
    monkeypatch.setattr(wa, "werkzeug_ort_text", lambda *a: tmp_path.as_posix())
    monkeypatch.setattr(wa, "wecker_hauptordner", lambda: tmp_path.as_posix())
    plan = dict(zeitzone="Europe/Berlin", routinen=[dict(routine="probe", bot="probe-bot",
                cron="0 8 * * *", befehl="python probe.py")])
    return plan, karte


@pytest.mark.parametrize("befehl", [wa.zeigen, wa.erzeugen, wa.anlegen])
@pytest.mark.parametrize("altes_modell", [None, "ignorierter-Routinenwert"])
def test_zeigen_unabhaengig_vom_kontostand(welt, monkeypatch, befehl, altes_modell):
    plan, _ = welt
    # 6a: worker/normal ohne Menge entscheidet nach klein/Name, nicht Hand-Rang.
    # Der Soll/Ist-Vertrag bleibt streng; kein Kontostand darf gelesen werden.
    if altes_modell is not None:
        plan["routinen"][0]["modell"] = altes_modell
    soll = wa.soll_wecker(plan, plan["routinen"][0], "claude", HAIKU)
    ist = dict(name=soll["name"], rrule=soll["cron"], timezone=soll["zeitzone"], prompt=soll["prompt"],
               enabled=False, precheck=dict(command=soll["precheck"]), missedRunGraceMinutes=soll["nachhol"],
               bot=dict(botId="bot-1", runsIn="new", agentSetup=dict(agent="claude", launch=dict(model=HAIKU))))
    def orca(argv):
        data = dict(bots=[dict(name="probe-bot", id="bot-1")]) if argv[:2] == ["bot", "list"] else dict(automations=[] if befehl == wa.anlegen else [ist])
        return 0, json.dumps(dict(ok=True, result=data)), ""
    monkeypatch.setattr(ks, "lies", lambda **kw: pytest.fail("dauerhafte Wahl liest keinen Kontostand"))
    zeilen = []
    assert befehl(plan, "probe-bot", orca=orca, ausgabe=zeilen.append) == 0
    assert any("Wahl worker: claude/" + HAIKU in z for z in zeilen)
    assert not any("ABWEICHUNG" in z for z in zeilen)
    if befehl != wa.zeigen:
        assert any("--model " + HAIKU in z for z in zeilen)


def test_wecker_nie_groesser_als_sonnet(welt, monkeypatch):
    plan, karte = welt
    echt, gefragt = es.waehle, []
    def wahl(rolle, **kw):
        gefragt.append((rolle, kw))
        return echt(rolle, **kw)
    monkeypatch.setattr(es, "waehle", wahl)
    zeilen = []
    assert wa.erzeugen(plan, "probe-bot", ausgabe=zeilen.append) == 0
    assert len(gefragt) == 1 and gefragt[0][0] == "worker" and gefragt[0][1]["dauerhaft"] is True
    assert SONNET in str(zeilen) and OPUS not in str(zeilen)
    assert any(z.startswith("# Wahl worker:") for z in zeilen)
    # Auch ein fehlerhaftes Wahl-Ergebnis darf die Nachpruefung nicht umgehen.
    monkeypatch.setattr(es, "waehle", lambda *a, **kw: SimpleNamespace(cli="claude", model=OPUS,
                        startname=OPUS, grund="Test"))
    with pytest.raises(wa.WorkerFehler, match="hoechstens Sonnet"):
        wa.erzeugen(plan, "probe-bot", ausgabe=zeilen.append)
    monkeypatch.setattr(es, "waehle", echt)
    for m in (HAIKU, SONNET):
        del karte[("claude", m)]
    with pytest.raises(wa.WorkerFehler):
        wa.erzeugen(plan, "probe-bot", ausgabe=zeilen.append)


def test_review_bot_modell_gleich_der_wahl(monkeypatch, tmp_path):
    karte = mk.kategorie_quelle()
    wahl = es.waehle("pruefer", dauerhaft=True, erlaubte_programme=("claude",),
                     kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in karte])
    assert wahl.model is not None, wahl.grund
    soul = tmp_path / "bot" / rl.SOUL_NAME
    soul.parent.mkdir()
    soul.write_text("Rolle", encoding="utf-8")
    monkeypatch.setattr(rl, "_konto_gewaehlt", True)
    urteil = dict(urteil="freigegeben", grund=None, begruendung="Ja", rueckgaengig="Zurueck")
    aufrufe = []
    monkeypatch.setattr(rl.shutil, "which", lambda p: "claude-test")
    def lauf(argv, **kw):
        aufrufe.append(argv)
        return SimpleNamespace(returncode=0, stdout=json.dumps(dict(structured_output=urteil)).encode(), stderr=b"")
    monkeypatch.setattr(rl.subprocess, "run", lauf)
    assert rl.modell_urteil(tmp_path, "Prompt") == urteil
    argv = aufrufe[0]
    assert "--model" in argv
    assert argv[argv.index("--model") + 1] == wahl.startname
    assert (tmp_path / "stempel" / "tor.log").read_text(encoding="utf-8").count(rl.WAHL_GRUND) == 1
    assert rl.WAHL_GRUND == mk.wahl_grund("pruefer", "claude", wahl.startname,
        "claude:anthropic", None, freigabe="Review-Bot", platz=1, gesamt=1, ausgeschlossen=())


def test_zeitplan_ohne_modell_lesbar(tmp_path, welt):
    wache = dict(wache="probe", bot="probe-bot", cron="0 8 * * *", auftrag="Lies.")
    daten = dict(chats={"system": {"ticket": None}, "newsfeed": {"ticket": None}},
                 zeitzone="Europe/Berlin", toleranz_min=120, erneuern="0 8 * * 1", routinen=[], wachen=[wache])
    pfad = tmp_path / "zeitplan.json"
    for runs_in in ("new", "chat", "fest"):
        wache["runs_in"] = runs_in
        if runs_in == "fest":
            wache["chat_name"] = "Probe"
        pfad.write_text(json.dumps(daten), encoding="utf-8")
        plan = wa.plan_lesen(pfad)
        assert plan["wachen"][0] == wache
        zeilen = []
        def orca(argv):
            assert argv[:2] == ["bot", "chats"]
            return 0, json.dumps(dict(ok=True, result=dict(chats=[
                dict(id="chat-1", title="Probe", closed=False)]))), ""
        assert wa.erzeugen(plan, "probe-bot", orca=orca, ausgabe=zeilen.append) == 0
        assert zeilen[0].startswith("# Wahl worker:")
        if runs_in == "new":
            assert SONNET in str(zeilen)
        else:
            assert "Modell des Bots" in zeilen[0]


def test_wache_new_nur_mit_freigabe(welt, monkeypatch):
    plan, karte = welt
    wache = dict(wache="probe", bot="probe-bot", cron="0 8 * * *", auftrag="Lies.", modell=SONNET)
    karte[("claude", SONNET)]["freigabe"] = {"pruefung"}
    with pytest.raises(wa.WorkerFehler, match="routing"):
        wa.soll_wecker(plan, wache, "claude", HAIKU)
    # Festes Modell: keine allgemeine Wahl, auch wenn die Registry ausfaellt.
    monkeypatch.setattr(wa, "modell_waehlen", lambda *a, **kw: pytest.fail("keine allgemeine Wahl"))
    plan["routinen"][0]["runs_in"] = "chat"
    plan["wachen"] = [wache]
    def orca(argv):
        data = dict(bots=[dict(name="probe-bot", id="bot-1")]) if argv[:2] == ["bot", "list"] else dict(automations=[])
        return 0, json.dumps(dict(ok=True, result=data)), ""
    zeilen = []
    assert wa.zeigen(plan, "probe-bot", orca=orca, ausgabe=zeilen.append) != 0
    assert any("probe · ABWEICHUNG" in z and "routing" in z for z in zeilen)
    assert any("Modell des Bots" in z for z in zeilen), "andere Eintraege bleiben sichtbar"
    # Inaktive unfreigegebene Wache: Info statt Abweichung, auch mit Bestand.
    wache.update(aktiv=False, wache="inaktive-probe")
    for vorhanden in ([], [dict(name=wa.NAMENS_VORSATZ + "inaktive-probe", enabled=False)]):
        def orca_inaktiv(argv):
            if argv[:2] == ["bot", "list"]:
                return orca(argv)
            return 0, json.dumps(dict(ok=True, result=dict(automations=vorhanden))), ""
        zeilen = []
        assert wa.zeigen(plan, "probe-bot", orca=orca_inaktiv, ausgabe=zeilen.append) == 0
        assert any("probe · Info" in z and "routing" in z for z in zeilen)
        assert any("nicht geplant (aktiv: false)" in z for z in zeilen)
        assert any("Wecker vorhanden" in z for z in zeilen) == bool(vorhanden)
        assert not any("ABWEICHUNG" in z for z in zeilen)
    del wache["aktiv"]
    wache["wache"] = "probe"
    for befehl in (wa.erzeugen, wa.anlegen):
        with pytest.raises(wa.WorkerFehler, match="routing"):
            befehl(plan, "probe-bot", orca=orca, ausgabe=lambda z: None)
    karte[("claude", SONNET)]["freigabe"] = {"routing"}
    for befehl in (wa.erzeugen, wa.anlegen):
        assert befehl(plan, "probe-bot", orca=orca, ausgabe=lambda z: None) == 0
    # Feste Modelle umgehen die allgemeine Wahl, nicht deren benannten Kartenfehler.
    for fehler in (mk.ModellkarteError("Karte kaputt"), OSError("Karte kaputt"),
                   UnicodeError("Karte kaputt")):
        with monkeypatch.context() as mp:
            def unlesbar():
                raise fehler
            mp.setattr(mk, "kategorie_quelle", unlesbar)
            for befehl in (wa.erzeugen, wa.anlegen):
                with pytest.raises(wa.WorkerFehler, match="Modellkarte unlesbar.*Karte kaputt"):
                    befehl(plan, "probe-bot", orca=orca, ausgabe=lambda z: None)
            zeilen = []
            assert wa.zeigen(plan, "probe-bot", orca=orca, ausgabe=zeilen.append) != 0
            assert any("ABWEICHUNG" in z and "Modellkarte unlesbar" in z for z in zeilen)
            assert any("Modell des Bots" in z for z in zeilen)
    # In festen Chats wird selbst ein beliebiger alter Modellwert nicht ausgewertet.
    for runs_in in ("chat", "fest"):
        wache.update(runs_in=runs_in, modell={"alt": "wird ignoriert"})
        wache["chat_name"] = "Probe"
        s = wa.soll_wecker(plan, wache, "claude", HAIKU,
                           chats=[dict(id="chat-1", title="Probe", closed=False)])
        assert s["modell"] is None and "Modell des Bots" in s["wahl_grund"]
