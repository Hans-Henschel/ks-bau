# -*- coding: utf-8 -*-
"""#5593: Rollenwechsel bei erreichbarer Fern-Sitzung bis zur CLI-Grenze.

Faengt: Rollen-Inhalt, unveraenderten Rest, lauten Fehler und Fern-Beleg.
Faengt nicht: echtes Orca-Terminal oder zweiten Rechner (Abnahme nach Landung).
V5-Abweichung: Auftrag verlangt drei parallele Laeufe ohne -n statt xdist.
"""
import inspect
import json
import os
from types import SimpleNamespace

import pytest

import test_orca_ticket as bestand
from scripts import orca_ticket as ot
from scripts import ticket_sitzung

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=(
        "Die Datei nutzt die Fixtures aus tests/test_orca_ticket.py und startet "
        "Kindprozesse nur ueber diese Bestands-Fixtures. Die gemeinsame "
        "Auftrags- und Fern-Sitzungs-Welt wird fuer den Rollenablauf benoetigt; "
        "isolierte Rollen-Stubs wuerden diesen Ablauf nicht belegen."
    ),
    zustaendig="SYS-FIXDIENST-01 #5593",
)

auf_welt = bestand.auf_welt
welt_5327 = bestand.welt_5327
fern_neustart_5329 = bestand.fern_neustart_5329


def zielrechner():
    """Rechnername aus der Test-Welt (welt_5327), kein eigener Name in dieser Datei."""
    return next(iter(ot.lade_rechner()))


def neustart_rechner():
    """Rechnername, den die gemeinsame Fern-Attrappe erwartet."""
    return inspect.signature(bestand.Fern5329.__init__).parameters["umgebung"].default


@pytest.fixture
def worker(welt_5327, monkeypatch):
    w = welt_5327
    ordner = w.basis_dir / "2700"
    ordner.mkdir(parents=True)
    w.auftrag_schreiben(ordner, w.issue, "planer")
    datei = ordner / "Auftrag.md"
    with datei.open("a", encoding="utf-8") as f:
        f.write("\nStarter: orca_session_id:alt\nStarter-Ticket: #123\n"
                "Meldeweg: worker\n\n## Werkstueck\nUnveraendert\n\n## Papier\nAuch unveraendert\n")
    w.ziele = [(ordner, "ticket/2700-test")]
    w.laufende = [{"orcaSessionId": "schon-da", "state": "working"}]
    original = w.git
    monkeypatch.setattr(w, "git", lambda *a, **k: SimpleNamespace(stdout=str(w.caller))
                        if a == ("rev-parse", "--show-toplevel") else original(*a, **k))
    w.log.clear()
    return w, datei


def worker_auf(w, rolle=True):
    args = ["auf", "2700", "--ohne-start", "--starter", "orca_session_id:mini"]
    if rolle:
        args += ["--rolle", "manager"]
    return ot.main(args, naht=w)


def erreichbar_beleg(out):
    return json.loads(next(z.removeprefix("KS_AUF_ERREICHBAR ") for z in out.splitlines()
                           if z.startswith("KS_AUF_ERREICHBAR ")))


def keine_worker_wirkung(w):
    assert not [c for c in w.log if c[0] in ("auftrag", "starter", "starter-ticket", "marke", "board")]
    assert not bestand.orca_calls(w, "agent", "launch")
    assert not bestand.orca_calls(w, "chat", "rename")
    assert not bestand.sets_5327(w)
    assert not [c for c in w.calls if c[-1] in ("subIssues", "subIssues,url")]


@pytest.mark.parametrize("mit_rolle", [True, False])
def test_worker_setzt_nur_rollenabschnitt(worker, capsys, mit_rolle):
    # Fehler: Worker kehrt vor rolle_setzen um; lokaler Bestands-Test deckt ihn nicht.
    w, datei = worker
    vorher = datei.read_bytes()
    assert worker_auf(w, mit_rolle) == 1
    ausgabe = capsys.readouterr()
    beleg = erreichbar_beleg(ausgabe.out)
    if mit_rolle:
        # Path.write_text im vorhandenen Helfer nutzt das Plattform-Zeilenende;
        # der Bytevergleich bleibt strikt, statt CRLF in Auftrag.md wegzunormalisieren.
        alt = ticket_sitzung._rolle_block("planer", "2700").replace("\n", os.linesep).encode("utf-8")
        neu = ticket_sitzung._rolle_block("manager", "2700").replace("\n", os.linesep).encode("utf-8")
        assert alt in vorher
        assert datei.read_bytes() == vorher.replace(alt, neu, 1)
        assert beleg["rolle"] == "manager"
        assert "Rolle gesetzt, Auftrag.md blieb sonst unverändert" in ausgabe.err
        assert [c for c in w.log if c[0] == "rolle"] == [("rolle", "2700", "manager")]
    else:
        assert datei.read_bytes() == vorher
        assert set(beleg) == {"ordner", "sitzungen"}
        assert not [c for c in w.log if c[0] == "rolle"]
    assert ot.norm(beleg["ordner"]) == ot.norm(datei.parent)
    assert "schon-da" in beleg["sitzungen"]
    keine_worker_wirkung(w)


@pytest.mark.parametrize("fall", ["fehlt", "unvollstaendig", "abbruch", "oserror", "valueerror"])
def test_worker_meldet_rolle_nicht_gesetzt(worker, monkeypatch, capsys, fall):
    # Fehler: erreichbarer Worker meldet trotz unmoeglicher Rollen-Schreibung keinen Fehler-Beleg.
    w, datei = worker
    if fall == "fehlt":
        datei.unlink()  # Eigene nie versionierte Wegwerf-Datei in tmp_path (H5).
    elif fall == "unvollstaendig":
        datei.write_text("# Auftrag\n", encoding="utf-8")
    else:
        fehler = {
            "abbruch": ot.Abbruch("Rollen-Schreiben verweigert"),
            "oserror": OSError("Rollen-Schreiben verweigert"),
            "valueerror": ValueError("Rollen-Schreiben verweigert"),
        }[fall]

        def scheitert(*args):
            raise fehler

        monkeypatch.setattr(w, "rolle_setzen", scheitert)
    vorher = datei.read_bytes() if datei.exists() else None
    assert worker_auf(w) == 1
    ausgabe = capsys.readouterr()
    beleg = erreichbar_beleg(ausgabe.out)
    assert beleg["rolle"] is None
    assert beleg["rolle_fehler"]
    assert "Rolle nicht gesetzt: " + beleg["rolle_fehler"] in ausgabe.err
    if fall in ("abbruch", "oserror", "valueerror"):
        assert "Rollen-Schreiben verweigert" in beleg["rolle_fehler"]
    assert (datei.read_bytes() if datei.exists() else None) == vorher
    keine_worker_wirkung(w)


@pytest.mark.parametrize("ende", ["\n", "\r\n"])
@pytest.mark.parametrize("fall", ["doppelte_rolle", "rolle_am_ende", "fremde_rolle",
                                  "doppelter_schritt", "kein_schritt"])
def test_rolle_setzen_bricht_bei_mehrdeutiger_stelle_ab(worker, monkeypatch, capsys, ende, fall):
    # Fehler: Ziel-Text wird als Steuerabschnitt ersetzt, Worker belegt trotzdem Erfolg.
    w, datei = worker
    # Echte Naht-Huelle: das Bestands-Fixture ruft sonst Legacy ohne SystemExit-Uebersetzung.
    monkeypatch.setattr(w, "rolle_setzen", lambda *a: ot.Naht.rolle_setzen(w, *a))
    text = datei.read_bytes().decode("utf-8").replace("\r\n", "\n")
    if fall == "doppelte_rolle":
        text = text.replace("## Ziel\n", "## Ziel\n## Rolle\nPlaner: Ticket-Text\n", 1)
    elif fall == "rolle_am_ende":
        text += "\n## Rolle"
    elif fall == "fremde_rolle":
        text = text.replace(ticket_sitzung._rolle_block("planer", "2700"),
                            "## Rolle\nNur fremder Ticket-Text\n\n", 1)
    else:
        text = text.replace(ticket_sitzung._rolle_block("planer", "2700"), "", 1)
        if fall == "doppelter_schritt":
            text = text.replace("## Ziel\n", "## Ziel\n## Erster Schritt\nTicket-Text\n", 1)
        else:
            text = text.replace("## Erster Schritt\n", "## Anderer Abschnitt\n")
    vorher = text.replace("\n", ende).encode("utf-8")
    datei.write_bytes(vorher)
    with pytest.raises(SystemExit) as exc:
        ticket_sitzung._rolle_setzen(datei.parent, "2700", "manager")
    assert "ABBRUCH:" in str(exc.value) and str(datei) in str(exc.value)
    assert datei.read_bytes() == vorher
    assert worker_auf(w) == 1
    ausgabe = capsys.readouterr()
    beleg = erreichbar_beleg(ausgabe.out)
    assert beleg["rolle"] is None
    if fall == "kein_schritt":
        # Die vorhandene Vollstaendigkeitspruefung greift im Worker vor dem Rollen-Schreiber.
        assert beleg["rolle_fehler"] == "Auftrag.md ist unvollständig"
    else:
        assert "ABBRUCH:" in beleg["rolle_fehler"] and str(datei) in beleg["rolle_fehler"]
    assert "Rolle nicht gesetzt" in ausgabe.err
    assert datei.read_bytes() == vorher
    # Die echte Vollstaendigkeitspruefung legt im Fixture .git an; keine Rollen-Tauschdatei erlauben.
    assert {p for p in datei.parent.iterdir() if p.name != ".git"} == {datei}
    keine_worker_wirkung(w)


@pytest.mark.parametrize("ende", [b"\n", b"\r\n"])
@pytest.mark.parametrize("letzter_abschnitt", [True, False])
def test_rolle_setzen_laesst_steuerzeilen_und_fremde_tmp_stehen(
        tmp_path, ende, letzter_abschnitt):
    # Fehler: Abschnittstausch verschluckt Steuerzeilen; fester tmp-Name zerstoert Fremddaten.
    datei = tmp_path / "Auftrag.md"
    fremd = tmp_path / "Auftrag.md.tmp"
    fremd.write_bytes(b"Fremder unfertiger Auftrag\x00\xff")
    fremd_vorher = fremd.read_bytes()
    alt = ticket_sitzung._rolle_block("planer", "2700").split("\n")[1].encode("utf-8")
    neu = ticket_sitzung._rolle_block("manager", "2700").split("\n")[1].encode("utf-8")
    davor = b"# Auftrag\n## Ziel\r\nUnveraendert\n## Rolle" + ende
    danach = (ende + b"Weitere Zeile im Rollen-Abschnitt\r\n\n"
              b"Starter: orca_session_id:bleibt\nStarter-Ticket: #123\r\n"
              b"Alt-Chat: orca_session_id:alt\nMeldeweg: kommentar")
    if not letzter_abschnitt:
        danach += ende + b"## Erster Schritt\nBleibt auch"
    vorher = davor + alt + danach
    datei.write_bytes(vorher)
    rechte = datei.stat().st_mode
    ticket_sitzung._rolle_setzen(tmp_path, "2700", "manager")
    assert datei.read_bytes() == davor + neu + danach
    assert fremd.read_bytes() == fremd_vorher
    assert datei.stat().st_mode == rechte
    assert set(tmp_path.iterdir()) == {datei, fremd}


@pytest.mark.parametrize("fall", ["schreiben", "tauschen", "lesebeleg"])
def test_rolle_setzen_schreibfehler_laesst_datei_ganz(tmp_path, monkeypatch, fall):
    # Fehler: direktes Ueberschreiben zerstoert Auftrag.md bei partiellem Schreibfehler.
    datei = tmp_path / "Auftrag.md"
    vorher = ("# Auftrag\n## Ziel\nBleibt\n" + ticket_sitzung._rolle_block("planer", "2700")
              + "## Erster Schritt\nBleibt auch\n").encode("utf-8")
    datei.write_bytes(vorher)
    if fall == "schreiben":
        original = type(datei).write_bytes

        def kaputt(pfad, inhalt):
            original(pfad, inhalt[:7])
            raise OSError("Schreibfehler nach Teilinhalt")

        monkeypatch.setattr(type(datei), "write_bytes", kaputt)
    elif fall == "tauschen":
        def kaputt(*args):
            raise OSError("Tausch verweigert")

        monkeypatch.setattr(ticket_sitzung.os, "replace", kaputt)
    else:
        gelesen = []

        # #5593 R5: Beleg vor jedem Schreiben statt nach Tausch; bei Fehler bleibt das Original ganz.
        def falscher_beleg(text):
            gelesen.append((text.encode("utf-8"), datei.read_bytes()))
            assert set(tmp_path.iterdir()) == {datei}  # Noch keine Tauschdatei angelegt.
            return "planer"

        monkeypatch.setattr(ticket_sitzung, "rolle_aus_auftragstext", falscher_beleg)
    with pytest.raises(SystemExit if fall == "lesebeleg" else OSError) as exc:
        ticket_sitzung._rolle_setzen(tmp_path, "2700", "manager")
    if fall == "lesebeleg":
        assert "ABBRUCH:" in str(exc.value) and str(datei) in str(exc.value)
        erwartet = vorher.replace(ticket_sitzung._rolle_block("planer", "2700").encode("utf-8"),
                                  ticket_sitzung._rolle_block("manager", "2700").encode("utf-8"), 1)
        assert gelesen == [(erwartet, vorher)]
    else:
        assert ("Schreibfehler" if fall == "schreiben" else "Tausch verweigert") in str(exc.value)
    assert datei.read_bytes() == vorher
    assert set(tmp_path.iterdir()) == {datei}


@pytest.mark.parametrize("fall", ["kurz", "dauerhaft", "anderer_oserror"])
def test_rolle_setzen_wiederholt_tausch_bei_offenem_leser(tmp_path, monkeypatch, fall):
    # Fehler: kurz offener Leser verhindert den Wechsel; dauerhafte Sperre darf nicht haengen.
    # Windows: echter offener Dateigriff; auf anderen Systemen nur die OS-Sperre simulieren.
    datei = tmp_path / "Auftrag.md"
    alt = ticket_sitzung._rolle_block("planer", "2700").encode("utf-8")
    neu = ticket_sitzung._rolle_block("manager", "2700").encode("utf-8")
    vorher = b"# Auftrag\n## Ziel\nBleibt\n" + alt + b"## Erster Schritt\nBleibt auch\n"
    datei.write_bytes(vorher)
    original = ticket_sitzung.os.replace
    pause = ticket_sitzung.startkoordination._ERSETZ_PAUSE_S
    kappe = ticket_sitzung.startkoordination._ERSETZ_KAPPE_S
    jetzt = [0.0]
    pausen, fehler, versuche = [], [], []
    leser = datei.open("rb")

    def tauschen(quelle, ziel):
        versuche.append((quelle, ziel))
        # Test-Reissleine: eine fehlende Kappe wird rot statt den Test endlos zu halten.
        assert len(versuche) <= 4, "Dauerhaft offener Leser: Wiederholung ohne Kappe"
        assert datei.read_bytes() == vorher
        try:
            if fall == "anderer_oserror":
                raise OSError("Kein Sperrfehler")
            if os.name != "nt" and not leser.closed:
                raise PermissionError("Leser haelt Auftrag.md offen")
            return original(quelle, ziel)
        except OSError as exc:
            fehler.append(exc)
            raise

    def schlafen(sekunden):
        pausen.append(sekunden)
        assert 0 < sekunden <= pause
        if fall == "kurz":
            leser.close()
            jetzt[0] += sekunden
        else:
            # Simulierter Scheduler-Sprung: Kappe pruefen ohne Sekunden real zu warten.
            jetzt[0] += kappe / 2

    monkeypatch.setattr(ticket_sitzung.os, "replace", tauschen)
    monkeypatch.setattr(ticket_sitzung, "time", SimpleNamespace(
        monotonic=lambda: jetzt[0], sleep=schlafen))
    try:
        if fall == "kurz":
            ticket_sitzung._rolle_setzen(tmp_path, "2700", "manager")
            assert datei.read_bytes() == vorher.replace(alt, neu, 1)
            assert len(versuche) == 2 and len(fehler) == 1
            assert pausen == [pause]
        else:
            with pytest.raises(OSError) as exc:
                ticket_sitzung._rolle_setzen(tmp_path, "2700", "manager")
            assert exc.value is fehler[0]  # Urspruenglichen Fehler weiterreichen.
            assert datei.read_bytes() == vorher
            if fall == "dauerhaft":
                assert isinstance(exc.value, PermissionError)
                assert len(versuche) > 1 and pausen and jetzt[0] >= kappe
            else:
                assert len(versuche) == 1 and pausen == []
    finally:
        leser.close()
    assert set(tmp_path.iterdir()) == {datei}


@pytest.mark.parametrize("zeitpunkt", ["vor_erster_tausch", "zwischen_versuchen"])
def test_rolle_setzen_verwirft_keine_chat_aenderung(tmp_path, monkeypatch, zeitpunkt):
    # Fehler: der Rollenwechsel tauscht nach einem Chat-Speichern veraltete Bytes ein.
    datei = tmp_path / "Auftrag.md"
    vorher = (b"# Auftrag\n## Ziel\nBleibt\n"
              + ticket_sitzung._rolle_block("planer", "2700").encode("utf-8")
              + b"## Erster Schritt\nBleibt auch\n")
    chat = vorher + b"\nChat: neuer Stand\r\n"
    datei.write_bytes(vorher)
    schreiben = type(datei).write_bytes
    ersetzen = ticket_sitzung.os.replace
    versuche, pausen = [], []

    def tauschdatei_schreiben(pfad, inhalt):
        ergebnis = schreiben(pfad, inhalt)
        if zeitpunkt == "vor_erster_tausch" and pfad != datei:
            schreiben(datei, chat)
        return ergebnis

    def tauschen(quelle, ziel):
        versuche.append((quelle, ziel))
        if zeitpunkt == "zwischen_versuchen" and len(versuche) == 1:
            raise PermissionError("Chat liest noch")
        return ersetzen(quelle, ziel)

    def schlafen(sekunden):
        pausen.append(sekunden)
        schreiben(datei, chat)

    monkeypatch.setattr(type(datei), "write_bytes", tauschdatei_schreiben)
    monkeypatch.setattr(ticket_sitzung.os, "replace", tauschen)
    monkeypatch.setattr(ticket_sitzung, "time", SimpleNamespace(
        monotonic=lambda: 0.0, sleep=schlafen))
    with pytest.raises(SystemExit) as exc:
        ticket_sitzung._rolle_setzen(tmp_path, "2700", "manager")
    meldung = str(exc.value)
    assert meldung.startswith("ABBRUCH:") and str(datei) in meldung
    assert "während des Rollenwechsels geändert" in meldung
    assert "wiederholen" in meldung
    assert datei.read_bytes() == chat
    assert len(versuche) == (0 if zeitpunkt == "vor_erster_tausch" else 1)
    assert bool(pausen) == (zeitpunkt == "zwischen_versuchen")
    assert set(tmp_path.iterdir()) == {datei}


@pytest.mark.parametrize("fall", ["kurz", "dauerhaft", "anderer_oserror"])
def test_rolle_setzen_wiederholt_lesesperre_vor_tausch(tmp_path, monkeypatch, fall):
    # Fehler: die frische Vergleichslesung umgeht Pause/Kappe oder tauscht trotz Lesefehler.
    datei = tmp_path / "Auftrag.md"
    alt = ticket_sitzung._rolle_block("planer", "2700").encode("utf-8")
    neu = ticket_sitzung._rolle_block("manager", "2700").encode("utf-8")
    vorher = b"# Auftrag\n" + alt + b"## Erster Schritt\nBleibt\n"
    datei.write_bytes(vorher)
    lesen = type(datei).read_bytes
    ersetzen = ticket_sitzung.os.replace
    jetzt, lesungen, pausen, versuche = [0.0], [], [], []
    fehler = OSError("Lesefehler") if fall == "anderer_oserror" else PermissionError("Lesesperre")
    kappe = ticket_sitzung.startkoordination._ERSETZ_KAPPE_S
    pause = ticket_sitzung.startkoordination._ERSETZ_PAUSE_S

    def lesen_mit_sperre(pfad):
        if pfad == datei:
            lesungen.append(pfad)
            assert len(lesungen) <= 4, "Lesesperre ohne Kappe"
            if len(lesungen) > 1 and (fall != "kurz" or len(lesungen) == 2):
                raise fehler
        return lesen(pfad)

    def schlafen(sekunden):
        pausen.append(sekunden)
        jetzt[0] += sekunden if fall == "kurz" else kappe / 2

    def tauschen(quelle, ziel):
        versuche.append((quelle, ziel))
        return ersetzen(quelle, ziel)

    monkeypatch.setattr(type(datei), "read_bytes", lesen_mit_sperre)
    monkeypatch.setattr(ticket_sitzung.os, "replace", tauschen)
    monkeypatch.setattr(ticket_sitzung, "time", SimpleNamespace(
        monotonic=lambda: jetzt[0], sleep=schlafen))
    if fall == "kurz":
        ticket_sitzung._rolle_setzen(tmp_path, "2700", "manager")
        assert lesen(datei) == vorher.replace(alt, neu, 1)
        assert len(lesungen) == 3 and len(versuche) == 1
        assert pausen == [pause]
    else:
        with pytest.raises(OSError) as exc:
            ticket_sitzung._rolle_setzen(tmp_path, "2700", "manager")
        assert exc.value is fehler
        assert lesen(datei) == vorher and versuche == []
        if fall == "dauerhaft":
            assert len(lesungen) > 2 and jetzt[0] >= kappe
            assert pausen and all(0 < p <= pause for p in pausen)
        else:
            assert len(lesungen) == 2 and pausen == []
    assert set(tmp_path.iterdir()) == {datei}


@pytest.mark.parametrize("ende", ["\n", "\r\n"])
@pytest.mark.parametrize("befehl", ["", "gh issue view 2701 --comments",
                                    "gh issue view 27000 --comments"])
def test_rolle_setzen_verlangt_eigenen_ticket_befehl(worker, monkeypatch, capsys, ende, befehl):
    # Fehler: alleinige Ziel-Ueberschrift mit bekanntem Anfang wird als echte Rolle ersetzt.
    w, datei = worker
    monkeypatch.setattr(w, "rolle_setzen", lambda *a: ot.Naht.rolle_setzen(w, *a))
    text = datei.read_bytes().decode("utf-8").replace("\r\n", "\n")
    text = text.replace(ticket_sitzung._rolle_block("planer", "2700"), "", 1)
    text = text.replace("## Ziel\n", "## Ziel\n## Rolle\nPlaner: Ticket-Text " + befehl + "\n", 1)
    vorher = text.replace("\n", ende).encode("utf-8")
    datei.write_bytes(vorher)
    with pytest.raises(SystemExit, match="fremder Abschnitt"):
        ticket_sitzung._rolle_setzen(datei.parent, "2700", "manager")
    assert datei.read_bytes() == vorher
    assert worker_auf(w) == 1
    ausgabe = capsys.readouterr()
    beleg = erreichbar_beleg(ausgabe.out)
    assert beleg["rolle"] is None
    assert "fremder Abschnitt" in beleg["rolle_fehler"]
    assert "Rolle nicht gesetzt" in ausgabe.err
    assert datei.read_bytes() == vorher
    assert {p for p in datei.parent.iterdir() if p.name != ".git"} == {datei}
    keine_worker_wirkung(w)


def fern_beleg(w, monkeypatch, **felder):
    original = w.orca
    beleg = {"ordner": w.remote_klon + ".worktrees/2700",
             "sitzungen": "Sitzung fern-alt ist erreichbar (working)", **felder}

    def orca(*args, **kw):
        if args[:2] == ("terminal", "read"):
            w.log.append(("orca", *args))
            return {"terminal": {"tail": ["KS_AUF_ERREICHBAR " + json.dumps(beleg),
                                          "KS_AUF_ENDE 1"], "nextCursor": 1, "status": "exited"}}
        return original(*args, **kw)

    monkeypatch.setattr(w, "orca", orca)
    return beleg


def test_koordinator_meldet_rolle_gesetzt(welt_5327, monkeypatch, capsys):
    # Fehler: Erfolg nennt die Rolle nicht, obwohl ein passender Ziel-Beleg vorliegt.
    w = welt_5327
    beleg = fern_beleg(w, monkeypatch, rolle="manager")
    bestand.kinder_5327(w, 5188)
    w.eintrag(5188)
    assert ot.main(["auf", "2700", "--rolle", "manager", "--rechner", zielrechner()], naht=w) == 0
    ausgabe = capsys.readouterr()
    assert "Rolle manager gesetzt, Auftrag.md blieb sonst unverändert" in ausgabe.out
    assert "Nachricht" in ausgabe.out and "wieder" in ausgabe.out
    assert "offene Chat" in ausgabe.out
    assert "nichts gestartet" in ausgabe.out and beleg["sitzungen"] in ausgabe.out
    assert bestand.sets_5327(w)
    assert len(bestand.orca_calls(w, "terminal", "close")) == 1
    close = next(i for i, c in enumerate(w.log) if c[:3] == ("orca", "terminal", "close"))
    kind = next(i for i, c in enumerate(w.log) if c[:3] == ("orca", "worktree", "set"))
    assert close < kind
    assert not bestand.orca_calls(w, "agent", "launch")
    assert not bestand.orca_calls(w, "chat", "rename")


def test_worker_git_fehler_behaelt_beleg(worker, monkeypatch, capsys):
    # Nur die Git-Grenze scheitert; echte Auftragspruefung und echte Naht-Huelle.
    w, datei = worker
    vorher = datei.read_bytes()
    aufrufe = []

    def git_fehler(*args, **kwargs):
        aufrufe.append((args, kwargs))
        raise SystemExit("git rev-parse --git-path info/exclude fehlgeschlagen: Ziel-Git kaputt")

    monkeypatch.setattr(w.legacy, "git", git_fehler)
    monkeypatch.setattr(w, "auftrag_offen", lambda *a: ot.Naht.auftrag_offen(w, *a))
    assert worker_auf(w) == 1
    ausgabe = capsys.readouterr()
    beleg = erreichbar_beleg(ausgabe.out)
    assert beleg["rolle"] is None
    assert "Ziel-Git kaputt" in beleg["rolle_fehler"]
    assert "Rolle nicht gesetzt" in ausgabe.err
    assert "schon-da" in beleg["sitzungen"]
    assert ot.norm(beleg["ordner"]) == ot.norm(datei.parent)
    assert aufrufe == [(("rev-parse", "--git-path", "info/exclude"), {"cwd": str(datei.parent)})]
    assert datei.read_bytes() == vorher
    assert not [c for c in w.log if c[0] == "rolle"]
    keine_worker_wirkung(w)


@pytest.mark.parametrize("mit_rolle", [True, False])
def test_neustart_fern_laesst_rolle_bei_erreichbarer_sitzung(
        fern_neustart_5329, monkeypatch, capsys, mit_rolle):
    # Echte CLI -> Fern-Python -> Neustart -> Vorbereitung -> Ruecknahme.
    # Eine zweite Sitzung wird erst nach Umbenennen sichtbar (Rennen am Ziel).
    caller, target, fern, gestartet = fern_neustart_5329
    target.auftrag_schreiben(target.ordner, target.issue, "planer")
    datei = target.ordner / "Auftrag.md"
    vorher = datei.read_bytes()
    original = target.sitzungen_im

    def sitzungen(ordner):
        eintraege = original(ordner)
        if ot.alt_chats_lesen(ordner):
            eintraege.append(bestand.chat_eintrag("inzwischen-da", "working"))
        return eintraege

    monkeypatch.setattr(target, "sitzungen_im", sitzungen)
    zusatz = ["--rolle", "manager"] if mit_rolle else []
    assert ot.main(["neustart", "2700", "--rechner", neustart_rechner(), *zusatz], naht=caller) == 1
    ausgabe = capsys.readouterr()
    assert "inzwischen-da" in ausgabe.err and "nichts gestartet" in ausgabe.err
    assert "Rolle gesetzt" not in ausgabe.err and "Rolle nicht gesetzt" not in ausgabe.err
    beleg = erreichbar_beleg("\n".join(fern.output))
    assert set(beleg) == {"ordner", "sitzungen"}
    assert "inzwischen-da" in beleg["sitzungen"]
    assert datei.read_bytes() == vorher
    assert ot.alt_chats_lesen(target.ordner) == set()
    assert target.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert not gestartet and not bestand.orca_calls(target, "agent", "launch")
    assert not bestand.orca_calls(target, "worktree", "set")
    assert len(bestand.orca_calls(target, "chat", "rename")) == 2
    assert [a[:2] for a in fern.calls].count(("terminal", "close")) == 1


@pytest.mark.parametrize("zeilenenden", ["lf", "crlf", "gemischt"])
@pytest.mark.parametrize("vorhanden", [True, False])
def test_rolle_setzen_behaelt_zeilenenden(tmp_path, zeilenenden, vorhanden):
    # Byte-Oracle statt read_text: auch gemischte Enden ausserhalb der Rolle bleiben stehen.
    ende = b"\n" if zeilenenden == "lf" else b"\r\n"
    anderes = b"\n" if zeilenenden == "gemischt" else ende
    davor = b"# Auftrag" + anderes + b"\xc3\x84 bleibt" + ende + ende
    erster_ende = anderes if vorhanden else ende
    danach = b"## Erster Schritt" + erster_ende + b"Tu dies" + anderes + b"## Papier" + ende + b"Bleibt"
    alt = ticket_sitzung._rolle_block("planer", "2700").encode("utf-8").replace(b"\n", ende)
    neu = ticket_sitzung._rolle_block("manager", "2700").encode("utf-8").replace(b"\n", ende)
    datei = tmp_path / "Auftrag.md"
    datei.write_bytes(davor + (alt if vorhanden else b"") + danach)
    ticket_sitzung._rolle_setzen(tmp_path, "2700", "manager")
    assert datei.read_bytes() == davor + neu + danach


@pytest.mark.parametrize("felder, grund", [
    ({}, "git pull --ff-only"),
    ({"rolle": None, "rolle_fehler": "Auftrag.md fehlt"}, "Auftrag.md fehlt"),
    ({"rolle": ""}, "Rollen-Beleg"),
    ({"rolle": "planer"}, "planer"),
    ({"rolle": 1}, "unlesbar"),
    ({"rolle": False}, "unlesbar"),
    ({"rolle": []}, "unlesbar"),
    ({"rolle": {}}, "unlesbar"),
    ({"rolle": "manager", "rolle_fehler": None}, "unlesbar"),
    ({"rolle": "manager", "rolle_fehler": 1}, "unlesbar"),
    ({"rolle": "manager", "rolle_fehler": []}, "unlesbar"),
])
def test_koordinator_bricht_ohne_rollenbeleg_ab(welt_5327, monkeypatch, capsys, felder, grund):
    # Fehler: fehlender/leerer/falscher Rollen-Beleg (alter Klon) endet bisher mit Exit 0.
    w = welt_5327
    beleg = fern_beleg(w, monkeypatch, **felder)
    w.repo_fehler = True
    bestand.kinder_5327(w, 5188)
    w.eintrag(5188)
    assert ot.main(["auf", "2700", "--rolle", "manager", "--rechner", zielrechner()], naht=w) == 1
    ausgabe = capsys.readouterr()
    assert grund in ausgabe.err
    # #5444 V-3a-2: Fernstart fragt die lokale Repo-Id nicht mehr ab.
    assert "Lokale Repo-Id nicht lesbar" not in ausgabe.err
    if grund != "unlesbar":
        for teil in ("#2700", "manager", beleg["ordner"], beleg["sitzungen"], "nichts gestartet",
                     "WARNUNG:"):
            assert teil in ausgabe.err
        if "rolle" not in felder:
            assert "veraltet" in ausgabe.err and "Klon" in ausgabe.err
    assert "Rolle manager gesetzt" not in ausgabe.out
    assert not bestand.sets_5327(w)
    assert not [c for c in w.calls if c[-1] in ("subIssues", "subIssues,url")]
    assert len(bestand.orca_calls(w, "terminal", "close")) == 1
    assert not bestand.orca_calls(w, "agent", "launch")
    assert not bestand.orca_calls(w, "chat", "rename")
