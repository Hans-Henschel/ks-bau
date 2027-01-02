"""W-KSBAU-6 B'8 (P-B'8-6, Teil 1): Stellen, die die neue Ordnerform `<Ort>/ks-bau/<nr>` falsch einordnen.

Testgrenze: faengt falsche Einordnung der neuen Ordnerform und zu weit reichende Abbrueche; faengt nicht
die echte Orca-App, andere Rechner und alte Programm-Fassungen. Alles in tmp_path.
V5-Abweichung: kein `-n auto`-Probelauf, der Bauauftrag laesst nur die benannten Dateien seriell zu.
"""
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import code_bild as cb
import herzschlag as hz
import sitzungs_verbrauch as sv
import ticket_sitzung as ts
import uebergabe_ziel as uz
import worker_start as ws
import worker_vorschlaege as wv
from scripts import orca_ticket as sot
from tests import test_orca_ticket_wegwerf_b3 as b3
from tests import test_fern_code_klon_6080 as tf
from tests import test_sitzungs_verbrauch as tsv
from tests import test_umzug_verbraucher as um
from tests.test_umzug_zwei_orte import sperren

fern, sender, ort, ordner = tf.fern, tsv.sender, um.ort, um.ordner       # Fixtures und Helfer der Nachbarn
FernNaht, GrenzeErreicht, lauf, terminal = tf.FernNaht, tf.GrenzeErreicht, tf.lauf, tf.terminal
spur, zeile = tsv.spur, tsv.zeile

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Sammel-Lauf und Verbrauchs-Schreiben laufen ueber die echten Ablaeufe",
    zustaendig="W-KSBAU-6",
)


def nennt(text, pfad):
    return Path(pfad).as_posix() in re.sub(r"\\+", "/", str(text))


def test_fern_code_klon_prueft_neuen_ort(fern):
    neu = "D:/test/ks-bau/6080"

    def welt(*eintraege):
        naht = FernNaht()
        naht.eintraege = list(eintraege)
        return naht

    def sperrt(naht, *teile):
        try:
            with pytest.raises(sot.Abbruch) as fehler:
                lauf(naht)
        except GrenzeErreicht:
            pytest.fail("Sperre fehlt: %r" % [e["path"] for e in naht.eintraege])
        for teil in ("Herkunft", *teile):
            assert teil in str(fehler.value)
        assert not any(c[:2] == ("terminal", "create") for c in naht.calls)

    sperrt(welt(dict(FernNaht.ordner("bau", neu), branch="refs/heads/main")), "Zweig", neu)
    sperrt(welt(dict(FernNaht.ordner("bau", neu), hostId="fremd")), "Host-Beleg")
    sperrt(welt(FernNaht.ordner("bau", neu), FernNaht.ordner("alt", "E:/test/ks-bau/6080")), "beiden Repos")
    sperrt(welt(FernNaht.ordner("bau", "D:/test/alt.worktrees/6080"), FernNaht.ordner("bau", neu)),
           "D:/test/alt.worktrees/6080", neu)

    for pfad, erwartet in ((neu, "bau"), (neu, "alt")):          # Herkunft des neuen Ordners entscheidet
        for befehl in ("ende", "ruhen", "neustart"):
            naht = welt(FernNaht.ordner(erwartet, pfad))
            with pytest.raises(GrenzeErreicht):
                lauf(naht, befehl)
            # V7 (#6533): Herkunft entscheidet nur noch fuer neustart; ende und ruhen nehmen immer ks-bau.
            assert "path:D:/test/" + (erwartet if befehl == "neustart" else "bau") in terminal(naht)
    # Werkstueck (Dach auf `.fremd`) und Papier zaehlen nie, auch nicht mit fremdem Zweig.
    for pfad in ("D:/test/Bau_System.fremd/ks-bau/6080", "D:/test/kalter-stern/6080"):
        naht = welt(dict(FernNaht.ordner("alt", pfad), branch="refs/heads/main"))
        with pytest.raises(GrenzeErreicht):
            lauf(naht)
        assert "path:D:/test/bau" in terminal(naht)


def toter_verweis(pfad, ziele):
    ziel = ordner(ziele, "weg-" + str(len(list(ziele.glob("*"))) if ziele.exists() else 0))
    pfad.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(ziel), str(pfad))
    else:
        pfad.symlink_to(ziel, target_is_directory=True)
    ziel.rmdir()
    assert os.path.lexists(pfad) and not pfad.exists()
    return pfad


def test_toter_verweis_ist_kein_fehlender_ordner(ort, monkeypatch, tmp_path):
    tot = toter_verweis(ort / "ks-bau" / "7", tmp_path / "ziele")
    monkeypatch.setattr(hz, "_bin_naht", lambda *a: ["gh"])
    monkeypatch.setattr(hz, "_orca_weg", lambda: ["orca"])
    monkeypatch.setattr(uz, "_offen", lambda *a: True)

    with pytest.raises(hz.HerzschlagFehler) as fehler:
        hz._sitzung_fuer("7")
    assert nennt(fehler.value, tot), fehler.value

    zustand, grund = uz.pruefe("7", aufruf_s=30, gesamt_s=30)
    assert zustand == "unbekannt" and nennt(grund, tot), (zustand, grund)

    args = SimpleNamespace(datei=None, sitzung="s1", ticket=7)
    with pytest.raises(cb.UsageFehler) as fehler:
        cb.transkript_datei(args)
    assert nennt(fehler.value, tot), fehler.value

    # Sammel-Suche der Planer: nur die Nummer des toten Verweises faellt aus, auch mit lesbarem Zweitordner.
    for pfad in (ort / "Bau_System.worktrees" / "7", ort / "ks-bau" / "8"):
        (ordner(pfad) / "Auftrag.md").write_text("## Rolle\nPlaner: Probe\n", encoding="utf-8")
    agenten = [{"hostId": "local", "worktreeId": "r::" + str(ort / "ks-bau" / "8")}]
    monkeypatch.setattr(hz, "_lauf", lambda *a, **k: SimpleNamespace(stdout="[]"))
    monkeypatch.setattr(hz, "_agenten_aus_json", lambda daten: agenten)
    monkeypatch.setattr(hz, "_sitzung_waehlen", lambda a, alt_chats=(): "sid" if a else None)
    lokal, fehlerliste = hz._planer_sitzungen()
    assert list(lokal) == ["8"] and list(fehlerliste) == ["7"] and nennt(fehlerliste["7"], tot)

    # Eine gewoehnliche Datei bleibt kein Ordner.
    datei = ort / "ks-bau" / "9"
    datei.write_text("x", encoding="utf-8")
    ordner(ort, "Bau_System.worktrees", "9")
    assert hz._ordner_steht(datei) is False
    assert cb.transkript_datei(SimpleNamespace(datei=None, sitzung="s1", ticket=9)).name == "s1.jsonl"


def test_unlesbarer_ticket_pfad_betrifft_nur_dieses_ticket(ort, tmp_path, monkeypatch, capsys):
    from tests.test_ticket_sitzung import LageGh, _tk
    welt = b3.Welt(tmp_path, monkeypatch)
    b3._liste(monkeypatch, welt, tmp_path)
    b3._gate(monkeypatch, True)
    kaputt, frei = welt.ticket(611), welt.ticket(612)
    gesperrt = ort / "ks-bau" / "611"

    with monkeypatch.context() as mp:
        sperren(mp, [gesperrt])
        assert sot.main(["ende", "--alle-pruefen"], naht=welt) == 0
        aus = capsys.readouterr().out
        assert "--tickets 612" in aus and nennt(aus, gesperrt), aus
        rc, teil, _ = b3.lauf_json(welt, capsys)
        assert rc == 0 and nennt(b3.eintraege(teil, "uebersprungen")["611"]["detail"], gesperrt), teil
        assert sot.main(["ende", "--ticket", "611", "--pruefen"], naht=welt) == 1     # Einzel-Lauf bricht ab
        assert nennt(capsys.readouterr().err, gesperrt)
        rc, teil, _ = b3.lauf_json(welt, capsys, "--ausfuehren")
        assert rc == 0 and kaputt.is_dir() and not frei.exists(), teil
        assert set(b3.eintraege(teil, "geraeumt")) == {"612"}

    with monkeypatch.context() as mp:                        # ungueltige Orts-Einstellung: ganzer Lauf endet
        mp.setenv("KS_SYSTEM_ORT", "relativ/ort")
        assert sot.main(["ende", "--alle-pruefen"], naht=welt) != 0
        capsys.readouterr()

    dach = ordner(ort, "Bau_System.worktrees")
    for nr in ("11", "12"):
        ordner(dach, nr)
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(dach))
    monkeypatch.setenv("KS_ANGEBOTE_GEGENPROBE_LOG", str(tmp_path / "gegenprobe.log"))
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "merk"))
    monkeypatch.setattr(ts, "_gh", LageGh(tickets={
        "100": _tk(100, kinder=[(11, "CLOSED"), (12, "CLOSED")]),
        "11": _tk(11, state="CLOSED"), "12": _tk(12, state="CLOSED")}))
    with monkeypatch.context() as mp:
        sperren(mp, [ort / "ks-bau" / "11"])
        assert ts.main(["lage", "100", "--angebote"]) == 0
        r = capsys.readouterr()
    assert "#12" in r.out and "#11" not in r.out, r.out
    assert nennt(r.err, ort / "ks-bau" / "11"), r.err


def test_routine_startet_nicht_aus_neuem_ticket_ordner(ort, monkeypatch):
    monkeypatch.delenv("KS_SYSTEM_ORT")                      # am Namen erkannt, unabhaengig von der Umgebung

    def anlegen(*teile):
        pfad = ordner(ort, *teile)
        ordner(pfad, ".git")
        ordner(pfad, "docs", "worker")
        return pfad

    for teile in (("ks-bau", "8"), ("kalter-stern", "8"), ("ks-bau", "8", "scripts"),
                  ("kalter-stern", "12", "docs")):
        pfad = anlegen(*teile)
        for pruefung in (ws.auftragsort_pruefen, lambda p: ws.startort_pruefen(p, ort / "haupt")):
            with pytest.raises(ws.WorkerFehler, match="Ticket-Ordner"):
                pruefung(pfad)
    for teile in (("ks-bau", "_haupt"), ("kalter-stern", "_haupt", "x"), ("Bau_System.fremd", "ks-bau", "8"),
                  ("Bau_System.fremd", "kalter-stern", "8"), ("ks-bau", "8a"), ("ks-bau-installiert", "8")):
        ws.auftragsort_pruefen(anlegen(*teile))


def test_kopierte_mitschrift_zaehlt_unter_neuem_namen(ort, sender, tmp_path, capsys, monkeypatch):
    alt, neu = ort / "Bau_System.worktrees" / "8", ort / "ks-bau" / "8"
    projects = tmp_path / "projects"
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projects))

    def mitschrift(unter):
        return projects / sv._mitschrift_name(unter)

    # Unter dem neuen Namen kopiert, `cwd` noch alt; dazu eine fremde Herkunft.
    spur(mitschrift(neu) / "s.jsonl", zeile(alt))
    spur(mitschrift(neu) / "s" / "subagents" / "agent-x.jsonl", zeile(alt, "kind"))
    spur(mitschrift(neu) / "f.jsonl", zeile(ort / "ks-bau" / "9", "fremd"))

    def ids(ergebnis):
        return sorted(i for g in ergebnis["gruppen"] for i in g["ids"])

    assert ids(sv.lesen(neu, projects=projects)) == ["kind", "m1"]
    for argv in (["8"], ["8", "--steuer-ordner", str(neu)]):
        assert sv.main(argv) == 0
        assert ids(json.loads(capsys.readouterr().out)) == ["kind", "m1"], argv
    assert sv.schreiben(8, neu, projects=projects)["geschrieben"] == 2
    spur(mitschrift(alt) / "s.jsonl", zeile(neu), zeile(neu, "m2"))          # Gegenrichtung, gleiches Zaehlbuch
    assert ids(sv.lesen(alt, projects=projects)) == ["m1", "m2"]
    assert sv.schreiben(8, alt, projects=projects)["geschrieben"] == 1

    # Eigene Basis ohne zweiten Ort: nur der eigene Ordner.
    probe = tmp_path / "probe" / "8"
    spur(mitschrift(probe) / "s.jsonl", zeile(neu))
    assert ids(sv.lesen(probe, projects=projects)) == []


def test_angebote_unlesbares_ziel_und_toter_verweis_nur_dieses_ticket(ort, tmp_path, monkeypatch, capsys):
    from tests.test_ticket_sitzung import LageGh, _tk
    dach = ordner(ort, "Bau_System.worktrees")
    tot = toter_verweis(ort / "ks-bau" / "11", tmp_path / "ziele")
    zu = ordner(ort, "ks-bau", "12")                   # Eintrag lesbar, nur das Ziel (`stat`) nicht
    ordner(dach, "13")
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(dach))
    monkeypatch.setenv("KS_ANGEBOTE_GEGENPROBE_LOG", str(tmp_path / "gegenprobe.log"))
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "merk"))
    nummern = (11, 12, 13)
    tickets = {str(n): _tk(n, state="CLOSED") for n in nummern}
    tickets["100"] = _tk(100, kinder=[(n, "CLOSED") for n in nummern])
    monkeypatch.setattr(ts, "_gh", LageGh(tickets=tickets))

    def stat_scheitert(pfad, *a, echt=os.stat, **k):
        if os.path.normcase(os.path.normpath(str(pfad))) == os.path.normcase(str(zu)):
            raise PermissionError(13, "verweigert", str(pfad))
        return echt(pfad, *a, **k)

    with monkeypatch.context() as mp:
        mp.setattr(os, "stat", stat_scheitert)
        assert ts.main(["lage", "100", "--angebote"]) == 0
        r = capsys.readouterr()
    assert "#13" in r.out and "#11" not in r.out and "#12" not in r.out, r.out
    assert nennt(r.err, tot) and nennt(r.err, zu), r.err


def test_vorschlags_bericht_nennt_ausgefallene_tickets(ort, monkeypatch):
    from tests import test_worker_vorschlaege as tw
    dach = ordner(ort, "Bau_System.worktrees")
    doppelt = [ordner(dach, "102"), ordner(ort, "ks-bau", "102")]
    gesperrt = ort / "ks-bau" / "101"
    tickets, prs = tw.welt()
    echt = ts._lage_baum_gesammelt

    def gleicher_baum(nr, eintraege, **kw):              # dieselben Tickets unter beiden Wurzeln
        echt("100", eintraege, **kw)

    with monkeypatch.context() as mp:
        mp.setattr(wv, "wurzeln_lesen", lambda: [100, 200])
        mp.setattr(ts, "_lage_baum_gesammelt", gleicher_baum)
        sperren(mp, [gesperrt])
        b = tw.lauf(mp, dach, tickets, prs)
    assert not {101, 102} & {v["nr"] for v in b["vorschlaege"]}, b["vorschlaege"]
    assert sorted(w["nr"] for w in b["warnungen"]) == [101, 102], b["warnungen"]
    assert sorted(e["quelle"] for e in b["eingeschraenkt"]) == ["Ticket #101", "Ticket #102"]
    je_quelle = {e["quelle"]: e for e in b["eingeschraenkt"]}
    for nr, pfade in ((101, [gesperrt]), (102, doppelt)):
        eintrag = je_quelle["Ticket #%s" % nr]
        assert eintrag["auswirkung"] and all(nennt(eintrag["grund"], p) for p in pfade), eintrag
    assert "WARNUNG: #101" in wv.klartext(b)


def test_planer_zusatz_fremder_ordnerfehler_trifft_nur_seine_nummer(ort, tmp_path, monkeypatch):
    ordner(ort, "Bau_System.worktrees")
    toter_verweis(ort / "ks-bau" / "7", tmp_path / "ziele")
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
    zeilen = []
    monkeypatch.setattr(hz, "_planer_ergebnis",
                        lambda basis, ergebnis, grund, nachliefern=False, trocken=False:
                        zeilen.append((ergebnis, nachliefern)))

    def zusatz(planer, kommentar_id):
        monkeypatch.setattr(hz, "_planer_issue", lambda t: ("Planer: #%s" % planer, [], 0))
        hz._planer_zusatz(ticket="200", kommentar_id=kommentar_id, url="u", erstellt="2026-12-28T11:55:00Z",
                          autor="hans", text="Sachtext")
        return zeilen[-1]

    assert zusatz("100", "1") == ("planer_nicht_hier", False)
    assert zusatz("7", "2") == ("fehler", True)


def test_planer_ordnerfehler_hinterlaesst_keine_reservierung(ort, tmp_path, monkeypatch):
    ordner(ort, "Bau_System.worktrees")
    toter_verweis(ort / "ks-bau" / "7", tmp_path / "ziele")
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
    zeilen, gelesen = [], []
    monkeypatch.setattr(hz, "_planer_ergebnis",
                        lambda basis, ergebnis, grund, nachliefern=False, trocken=False:
                        zeilen.append((ergebnis, nachliefern)))
    monkeypatch.setattr(hz, "_planer_issue", lambda t: gelesen.append(t) or ("Planer: #7", [], 0))

    for lauf_nr in (1, 2):                              # der wiederholte Lauf ueberspringt die Nachricht nicht
        hz._planer_zusatz(ticket="200", kommentar_id="2", url="u", erstellt="2026-12-28T11:55:00Z",
                          autor="hans", text="Sachtext")
        assert zeilen[-1] == ("fehler", True), zeilen
        assert hz._planer_schon_reserviert("2") is False
        assert len(gelesen) == lauf_nr


def test_angebote_merken_nichts_bei_ausfall(ort, tmp_path, monkeypatch, capsys):
    from tests.test_ticket_sitzung import LageGh, _tk
    dach = ordner(ort, "Bau_System.worktrees")
    for nr in ("11", "12"):
        ordner(dach, nr)
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(dach))
    monkeypatch.setenv("KS_ANGEBOTE_GEGENPROBE_LOG", str(tmp_path / "gegenprobe.log"))
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "merk"))
    monkeypatch.setattr(ts, "_gh", LageGh(tickets={
        "100": _tk(100, kinder=[(11, "CLOSED"), (12, "CLOSED")]),
        "11": _tk(11, state="CLOSED"), "12": _tk(12, state="CLOSED")}))

    def angebote():
        assert ts.main(["lage", "100", "--angebote"]) == 0
        return capsys.readouterr().out

    voll = angebote()
    assert "#11" in voll and "#12" in voll, voll
    merk = ts._angebote_merk_pfad("100")
    stand = merk.read_text(encoding="utf-8")
    with monkeypatch.context() as mp:
        sperren(mp, [ort / "ks-bau" / "11"])
        teil = angebote()
    assert "#12" in teil and "#11" not in teil, teil
    assert merk.read_text(encoding="utf-8") == stand    # die unvollstaendige Liste wird nicht gemerkt
    assert angebote() == ""                             # derselbe volle Stand erscheint nicht erneut als neu


def test_fern_code_klon_uebergeht_verwaiste_anmeldung(fern):
    alt, neu = "D:/test/alt.worktrees/6080", "D:/test/ks-bau/6080"

    def welt(*eintraege):
        naht = FernNaht()
        naht.eintraege = list(eintraege)
        return naht

    def verwaist(repo, pfad):
        return dict(FernNaht.ordner(repo, pfad), prunable=True)

    # Verwaiste Anmeldung neben dem lebenden Eintrag der anderen Form: zaehlt nicht, auch nicht als Herkunft.
    for naht, erwartet in ((welt(verwaist("alt", alt), FernNaht.ordner("bau", neu)), "bau"),
                           (welt(FernNaht.ordner("bau", alt), verwaist("alt", neu)), "bau")):
        with pytest.raises(GrenzeErreicht):
            lauf(naht)
        assert "path:D:/test/" + erwartet in terminal(naht)
    # Als einziger Eintrag bleibt sie Herkunfts-Beleg.
    for pfad in (alt, neu):
        for befehl in ("ende", "ruhen", "neustart"):
            naht = welt(verwaist("alt", pfad))
            with pytest.raises(GrenzeErreicht):
                lauf(naht, befehl)
            # V7 (#6533): Herkunfts-Beleg kalter-stern gilt fuer neustart; ende und ruhen nehmen ks-bau.
            assert "path:D:/test/" + ("alt" if befehl == "neustart" else "bau") in terminal(naht)


def test_angebote_dauerhafter_ausfall_wiederholt_nichts(ort, tmp_path, monkeypatch, capsys):
    """Gefangener Fehler: ein dauerhaft doppelter Ordner laesst die Angebote bei jedem Weckruf neu erscheinen."""
    from tests.test_ticket_sitzung import LageGh, _tk
    dach = ordner(ort, "Bau_System.worktrees")
    for nr in ("11", "12", "13"):
        ordner(dach, nr)
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(dach))
    monkeypatch.setenv("KS_ANGEBOTE_GEGENPROBE_LOG", str(tmp_path / "gegenprobe.log"))
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "merk"))
    tickets = {str(n): _tk(n, state="CLOSED") for n in (11, 12, 13)}
    tickets["100"] = _tk(100, kinder=[(n, "CLOSED") for n in (11, 12, 13)])
    monkeypatch.setattr(ts, "_gh", LageGh(tickets=tickets))

    def angebote():
        assert ts.main(["lage", "100", "--angebote"]) == 0
        return capsys.readouterr().out

    assert "#11" in angebote()
    ordner(ort, "ks-bau", "11")                                   # an beiden Orten: dauerhaft
    erste = angebote()
    assert "#12" in erste and "#11" not in erste, erste
    assert angebote() == ""
    toter_verweis(ort / "ks-bau" / "13", tmp_path / "ziele")      # ein weiterer dauerhafter Ausfall ist neu
    zweite = angebote()
    assert "#12" in zweite and "#13" not in zweite, zweite
    assert angebote() == ""


def test_fern_code_klon_zwei_verwaiste_anmeldungen(fern):
    """Gefangener Fehler: zwei verwaiste Anmeldungen (alte und neue Form) sperren den Fern-Start."""
    alt, neu = "D:/test/alt.worktrees/6080", "D:/test/ks-bau/6080"

    def welt(repo_alt, repo_neu):
        naht = FernNaht()
        naht.eintraege = [dict(FernNaht.ordner(repo_alt, alt), prunable=True),
                          dict(FernNaht.ordner(repo_neu, neu), prunable=True)]
        return naht

    for repo in ("bau", "alt"):
        for befehl in ("ende", "ruhen", "neustart"):
            naht = welt(repo, repo)
            with pytest.raises(GrenzeErreicht):
                lauf(naht, befehl)
            # V7 (#6533): Herkunft entscheidet nur noch fuer neustart; ende und ruhen nehmen immer ks-bau.
            assert "path:D:/test/" + (repo if befehl == "neustart" else "bau") in terminal(naht)
    naht = welt("alt", "bau")                                     # die Herkunfts-Sperre entscheidet weiter
    with pytest.raises(sot.Abbruch):
        lauf(naht)
    assert not any(c[:2] == ("terminal", "create") for c in naht.calls)


def test_vorschlag_nach_ausfall_nicht_erneut_neu(ort, tmp_path, monkeypatch):
    """Gefangener Fehler: faellt ein Ticket einen Lauf lang aus, erscheint sein Vorschlag danach erneut als neu."""
    from tests import test_worker_urteile as tu
    from tests import test_worker_vorschlaege as tw
    import worker_ablage as wa
    dach = ordner(ort, "Bau_System.worktrees")
    tickets, prs = tw.welt()
    repo = tu.ort.__wrapped__(tmp_path / "starter")
    monkeypatch.setattr(wv, "wurzeln_lesen", lambda: [100])

    def bericht(vorher):
        daten = tw.lauf(monkeypatch, dach, tickets, prs)
        fake = tu.Fake(repo, daten["vorschlaege"], kommentare=[{"body": vorher}] if vorher else [])
        fake.festes_skript = lambda *a, **k: daten
        rc, ausgabe = tu.lauf(repo, fake)
        assert rc == 0, ausgabe
        return daten, fake, tu.kommentare_von(fake)[-1]

    _, _, erster = bericht(None)
    assert "- #101 " in erster

    def fall_101():
        return [f for f in wa.faelle_lesen("vorschlaege") if json.loads(f["schluessel"])[0].startswith("101:")]

    erledigt, = fall_101()
    wa.fall_erledigt("vorschlaege", {"kennung": json.loads(erledigt["schluessel"])[0]})
    doppelt = ordner(ort, "ks-bau", "101")
    ordner(dach, "101")
    daten, _, zweiter = bericht(erster)
    assert daten["ausgefallen"] == [101] and "- #101 " not in zweiter, zweiter
    assert [f["offen"] for f in fall_101()] == [0]                # der Ausfall oeffnet keinen erledigten Fall
    os.rmdir(doppelt)
    os.rmdir(dach / "101")
    daten, fake, dritter = bericht(zweiter)
    assert 101 in {v["nr"] for v in daten["vorschlaege"]}
    assert "- #101 " not in dritter and fake.fragen == [], dritter

    # Ein Wahrheitswert ist keine Ticket-Nummer (True zaehlte sonst als #1).
    fake = tu.Fake(repo, daten["vorschlaege"], kommentare=[{"body": dritter}])
    fake.festes_skript = lambda *a, **k: dict(daten, ausgefallen=[True])
    rc, ausgabe = tu.lauf(repo, fake)
    assert rc != 0, (rc, ausgabe)


def test_mitschrift_ort_hinter_verweis_und_fremde_variable(ort, sender, tmp_path, capsys, monkeypatch):
    """Gefangener Fehler: ein Ort hinter einem Verweis oder eine unbeteiligte ungueltige Orts-Variable laesst
    den Verbrauch weg."""
    verweis = tmp_path / "verweis"
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(ort), str(verweis))
    else:
        verweis.symlink_to(ort, target_is_directory=True)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(verweis))
    projects = tmp_path / "projects"
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projects))
    neu = ordner(ort, "ks-bau", "8")                              # aufgeloeste Schreibweise
    unter = projects / sv._mitschrift_name(neu)
    spur(unter / "a.jsonl", zeile(verweis / "Bau_System.worktrees" / "8", "ueber-verweis"))
    spur(unter / "b.jsonl", zeile(ort / "Bau_System.worktrees" / "8", "aufgeloest"))
    spur(unter / "f.jsonl", zeile(ort / "ks-bau" / "9", "fremd"))

    def ids(ergebnis):
        return sorted(i for g in ergebnis["gruppen"] for i in g["ids"])

    assert ids(sv.lesen(neu, projects=projects)) == ["aufgeloest", "ueber-verweis"]
    monkeypatch.setenv("KS_FREMD_ABLAGE", "relativ/ablage")       # fuer den Code-Ordner ohne Bedeutung
    assert ids(sv.lesen(neu, projects=projects)) == ["aufgeloest", "ueber-verweis"]
    spur(projects / sv._mitschrift_name(verweis / "ks-bau" / "8") / "c.jsonl", zeile(neu, "ohne-ordner-angabe"))
    assert sv.main(["8"]) == 0
    assert "ohne-ordner-angabe" in ids(json.loads(capsys.readouterr().out))
