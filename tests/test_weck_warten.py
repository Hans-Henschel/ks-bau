"""Warteliste am Herzschlag (#6007, W-WECK-2).

Faengt Zustandswechsel aus nachgebauten gh-Antworten, einmaliges Wecken, Frist und Fehlerwege;
`gh` und `orca` sind an der Naht `herzschlag._lauf` ersetzt. Faengt nicht das echte
Mergify-Verhalten oder echtes Wecken.
"""
import datetime
import json
import subprocess
from types import SimpleNamespace

import pytest

import herzschlag as hz
import herzschlag_dauer as hd

REPO = "owner/name"
START = datetime.datetime(2026, 12, 29, 12, tzinfo=datetime.timezone.utc)


def pr(state="OPEN", label=False, number=123, kopf="ticket/55-bau"):
    return {"number": number, "state": state, "headRefName": kopf,
            "labels": [{"name": "dequeued"}] if label else []}


class Welt:
    def __init__(self, tmp_path, monkeypatch):
        import weck_warten
        self.ww = weck_warten
        self.mp = monkeypatch
        self.ablage = tmp_path / "ablage_zustand"
        root = tmp_path / "worktrees"
        (root / "867").mkdir(parents=True)
        monkeypatch.setenv("KS_WORKTREES_ROOT", str(root))
        monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)
        monkeypatch.setenv("KS_ABLAGE_ORDNER", str(self.ablage))
        monkeypatch.setenv("KS_ORCA_BIN", "orca-test")
        monkeypatch.setenv("KS_GH_BIN", "gh-test")
        self.jetzt = START
        monkeypatch.setattr(weck_warten, "_jetzt", lambda: self.jetzt)
        monkeypatch.setattr(weck_warten, "_faellig", {})
        monkeypatch.setattr(weck_warten, "_lesen_ab", 0.0)
        monkeypatch.setattr(weck_warten, "_gesendet", set())
        monkeypatch.setattr(hz, "_lauf", self.lauf)
        self.gh = pr()
        self.gh_offen = None  # None: die offenen PRs aus `gh`
        self.gh_fehler = False
        self.sitzung = True
        self.sendefehler = False
        self.agentfehler = False
        self.sends = []
        self.gh_aufrufe = []
        assert hd.sperre_setzen(False)
        self.stempeln()

    def stempeln(self, alter_s=0):
        import ablage_zustand
        zeit = (self.jetzt - datetime.timedelta(seconds=alter_s)).isoformat()
        assert ablage_zustand.aendere(hd.STEMPEL_NAME, lambda alt: {"zeit": zeit, "pid": 1})

    def lauf(self, befehl, sekunden, was):
        if befehl[0] == "gh-test":
            assert sekunden == hz.GH_SEKUNDEN
            self.gh_aufrufe.append(befehl[1:])
            if self.gh_fehler:
                raise hz.HerzschlagFehler("gh kaputt")
            antwort = self.gh
            if befehl[1:3] == ["pr", "list"] and "--search" not in befehl:
                if self.gh_offen is not None:
                    antwort = self.gh_offen
                elif isinstance(antwort, list):
                    antwort = [p for p in antwort if p.get("state") == "OPEN"]
            return subprocess.CompletedProcess(befehl, 0, json.dumps(antwort), "")
        if befehl[1:3] == ["agent", "list"]:
            if self.agentfehler:
                raise hz.HerzschlagFehler("orca haengt")
            agents = [{"orcaSessionId": "ses-867"}] if self.sitzung else []
            return subprocess.CompletedProcess(befehl, 0, json.dumps({"result": {"agents": agents}}), "")
        if self.sendefehler:
            exc = hz.HerzschlagFehler("Versand kaputt")
            exc.sendegrund = "Versand kaputt"
            raise exc
        self.sends.append(dict(zip(befehl[3::2], befehl[4::2])))
        return subprocess.CompletedProcess(befehl, 0, "", "")

    def eintragen(self, art="pr", nr=123, *mehr):
        return self.ww.main(["eintragen", "867", "--auf", art, "--repo", REPO, "--nr", str(nr), *mehr])

    def takt(self):
        self.ww._faellig.clear()  # die 300-s-Pause ist im Test vorbei
        self.ww.takt(gesperrt=lambda: hd.ist_gesperrt(melder=lambda _: None))

    def eintrag(self):
        [wert] = json.loads((self.ablage / "weck_warteliste.json").read_text(
            encoding="utf-8"))["eintraege"].values()
        return wert


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Welt(tmp_path, monkeypatch)


@pytest.mark.parametrize("art", ["pr", "ticket"])
def test_gelandet_weckt_genau_einmal(welt, art):
    welt.gh = pr() if art == "pr" else [pr()]
    nr = 123 if art == "pr" else 55
    assert welt.eintragen(art, nr) == 0
    welt.takt()
    assert welt.sends == []
    fertig = pr("MERGED")
    welt.gh = fertig if art == "pr" else [pr("CLOSED", number=100), fertig,
                                          pr(number=999, kopf="ticket/555-fremd")]
    welt.takt()
    welt.takt()
    [nachricht] = welt.sends
    assert nachricht["--to"] == "orca_session_id:ses-867"
    assert "gelandet" in nachricht["--subject"]
    assert welt.eintrag()["ausgang"] == "gelandet"
    if art == "ticket":
        felder = ["--limit", "100", "--json", "number,state,labels,headRefName"]
        assert welt.gh_aufrufe[-2:] == [
            ["pr", "list", "--repo", REPO, "--state", "all", "--search", "head:ticket/55-", *felder],
            ["pr", "list", "--repo", REPO, "--state", "open", *felder]]
    # Schon entschieden: nichts eintragen.
    vorher = welt.eintrag()
    assert welt.eintragen(art, nr) == 0
    assert welt.eintrag() == vorher


@pytest.mark.parametrize("art,stand", [
    ("pr", pr("CLOSED")), ("pr", pr(label=True)),
    ("ticket", [pr("MERGED", number=100), pr("CLOSED")]), ("ticket", [pr(label=True)]),
])
def test_geschlossen_oder_neues_label_scheitert(welt, art, stand):
    from welle_merge import MERGIFY_AUSTRITT_LABEL
    assert welt.ww.AUSTRITT_LABEL == MERGIFY_AUSTRITT_LABEL
    welt.gh = pr() if art == "pr" else [pr()]
    assert welt.eintragen(art, 123 if art == "pr" else 55) == 0
    welt.gh = stand
    welt.takt()
    welt.takt()
    assert len(welt.sends) == 1
    assert welt.eintrag()["ausgang"] == "gescheitert"


@pytest.mark.parametrize("art", ["pr", "ticket"])
def test_eintragen_bei_altem_label_verweigert(welt, capsys, art):
    welt.gh = pr(label=True) if art == "pr" else [pr(label=True), pr(number=124)]
    assert welt.eintragen(art, 123 if art == "pr" else 55) == 1
    fehler = capsys.readouterr().err
    assert "#123" in fehler and "#124" not in fehler
    assert "neu eingereiht" in fehler and "Label entfernt" in fehler
    assert not (welt.ablage / "weck_warteliste.json").exists()


@pytest.mark.parametrize("art", ["pr", "ticket"])
def test_erkannter_ausgang_ueberlebt_sendefehler(welt, art):
    def stand(label):
        return pr(label=label) if art == "pr" else [pr(label=label)]

    welt.gh = stand(False)
    assert welt.eintragen(art, 123 if art == "pr" else 55) == 0
    welt.gh = stand(True)
    welt.sendefehler = True
    welt.takt()
    eintrag = welt.eintrag()
    assert (eintrag["ausgang"], eintrag["geweckt"]) == ("gescheitert", None)
    welt.gh, welt.sendefehler = stand(False), False
    welt.gh_aufrufe.clear()
    welt.takt()
    [nachricht] = welt.sends
    assert "gescheitert" in nachricht["--subject"]
    assert welt.gh_aufrufe == []
    assert welt.eintrag()["ausgang"] == "gescheitert" and welt.eintrag()["geweckt"]


def test_offener_pr_ausserhalb_der_suche_zaehlt(welt):
    welt.gh, welt.gh_offen = [], [pr()]
    assert welt.eintragen("ticket", 55) == 0
    # Der Suchindex kennt nur den alten, gemergten PR; der neue offene steht nur in der offenen Liste.
    welt.gh = [pr("MERGED", number=100)]
    welt.gh_offen = [pr(number=200), pr(number=999, label=True, kopf="ticket/555-fremd")]
    welt.takt()
    assert welt.sends == [] and welt.eintrag()["letzter_fehler"] is None
    welt.gh_offen = [pr(number=n, kopf="fremd") for n in range(1, 101)]
    welt.takt()
    assert welt.sends == [] and "unbekannt" in welt.eintrag()["letzter_fehler"]
    welt.gh_offen = [pr(number=200, label=True)]
    welt.takt()
    assert len(welt.sends) == 1
    assert welt.eintrag()["ausgang"] == "gescheitert"


def test_frist_weckt(welt):
    assert welt.eintragen("pr", 123, "--frist-stunden", "2") == 0
    welt.jetzt = START + datetime.timedelta(hours=1, minutes=59)
    welt.takt()
    assert welt.sends == []
    welt.gh_fehler = True
    welt.jetzt = START + datetime.timedelta(hours=2)
    welt.takt()
    welt.takt()
    assert len(welt.sends) == 1
    assert welt.eintrag()["ausgang"] == "frist"


@pytest.mark.parametrize("antwort", [
    [pr("MERGED", number=n) for n in range(1, 101)], {"keine": "liste"},
    [{"number": 1, "state": "MERGED"}], [],
])
def test_unvollstaendige_pr_liste_meldet_nie_gelandet(welt, antwort):
    welt.gh = [pr()]
    assert welt.eintragen("ticket", 55) == 0
    welt.gh = antwort
    welt.takt()
    assert welt.sends == []
    eintrag = welt.eintrag()
    assert eintrag["geweckt"] is None
    assert bool(eintrag["letzter_fehler"]) is (antwort != [])


@pytest.mark.parametrize("fall", ["keine_sitzung", "sendefehler"])
def test_ohne_sitzung_bleibt_offen(welt, fall):
    assert welt.eintragen() == 0
    welt.gh = pr("MERGED")
    welt.sitzung = fall != "keine_sitzung"
    welt.sendefehler = fall == "sendefehler"
    welt.takt()
    assert welt.sends == []
    assert welt.eintrag()["geweckt"] is None and welt.eintrag()["letzter_fehler"]
    welt.sitzung, welt.sendefehler = True, False
    welt.takt()
    assert len(welt.sends) == 1
    assert welt.eintrag()["geweckt"] and welt.eintrag()["letzter_fehler"] is None


def test_fehler_und_stillstand_halten_den_lauf_nicht_an(welt):
    class Ende(Exception):
        pass

    takte = []

    class Abfrager:
        letzter_kommentar_id = None

        def takt(self):
            takte.append(1)
            welt.ww._faellig.clear()
            welt.ww._lesen_ab = 0.0
            if len(takte) > 2:
                raise Ende

    assert welt.eintragen() == 0
    welt.gh = pr("MERGED")
    welt.mp.setattr(hd, "_stand_lesen", lambda: "stand")
    welt.mp.delenv(hd.STAND_ENV, raising=False)
    uhr = [0.0]

    def schlaf(sekunden):
        uhr[0] += sekunden

    assert hd.sperre_setzen(True)
    welt.gh_aufrufe.clear()
    with pytest.raises(Ende):
        hd.lauf_takte(Abfrager(), uhr=lambda: uhr[0], schlaf=schlaf)
    assert welt.gh_aufrufe == [] and welt.sends == []

    assert hd.sperre_setzen(False)
    (welt.ablage / "weck_warteliste.json").write_text("{kaputt", encoding="utf-8")
    takte.clear()
    with pytest.raises(Ende):
        hd.lauf_takte(Abfrager(), uhr=lambda: uhr[0], schlaf=schlaf)
    assert len(takte) == 3
    protokoll = (welt.ablage / hd.PROTOKOLL_NAME).read_text(encoding="utf-8")
    assert "dauer_warteliste_fehler" in protokoll
    assert (welt.ablage / "weck_warteliste.json").read_text(encoding="utf-8") == "{kaputt"


@pytest.mark.parametrize("fall", ["sperre", "stempel_fehlt", "stempel_defekt", "stempel_alt"])
def test_eintragen_verweigert_bei_sperre_oder_totem_lauf(welt, capsys, fall):
    stempel = welt.ablage / hd.STEMPEL_NAME
    if fall == "sperre":
        assert hd.sperre_setzen(True)
    elif fall == "stempel_fehlt":
        stempel.unlink()
    elif fall == "stempel_defekt":
        stempel.write_text("{kaputt", encoding="utf-8")
    else:
        welt.stempeln(alter_s=61)
    assert welt.eintragen() == 1
    assert not (welt.ablage / "weck_warteliste.json").exists()
    assert ("gesperrt" if fall == "sperre" else "Dauerlauf") in capsys.readouterr().err


def test_geschlossener_pr_neben_offenem_bleibt_offen(welt):
    welt.gh = [pr(number=100), pr("CLOSED")]
    assert welt.eintragen("ticket", 55) == 0
    welt.takt()
    assert welt.sends == []
    assert welt.eintrag()["geweckt"] is None and welt.eintrag()["ausgang"] is None


@pytest.mark.parametrize("fall", ["keine_sitzung", "sendefehler"])
def test_unzustellbar_endet_nach_frist(welt, capsys, fall):
    assert welt.eintragen("pr", 123, "--frist-stunden", "1") == 0
    welt.sitzung = fall != "keine_sitzung"
    welt.sendefehler = fall == "sendefehler"
    welt.jetzt = START + datetime.timedelta(hours=1)
    welt.takt()
    welt.jetzt = START + datetime.timedelta(hours=24, minutes=59)
    welt.takt()
    assert welt.eintrag()["ausgang"] == "frist"  # erkannt und gemerkt, noch nicht zugestellt
    welt.jetzt = START + datetime.timedelta(hours=25)
    welt.takt()
    eintrag = welt.eintrag()
    assert (eintrag["ausgang"], eintrag["geweckt"]) == ("unzustellbar", None)
    assert eintrag["letzter_fehler"]
    welt.sitzung, welt.sendefehler = True, False
    welt.gh_aufrufe.clear()
    welt.takt()
    assert welt.gh_aufrufe == [] and welt.sends == []
    capsys.readouterr()
    assert welt.ww.main(["zeigen"]) == 0
    assert "unzustellbar" in capsys.readouterr().out
    assert hz.main(["lage"]) == 0
    assert "Warteliste unzustellbar: 867|pr:owner/name#123" in capsys.readouterr().out


def test_wartelisten_weckruf_zeigt_liste(welt):
    import weck_weiche
    assert weck_weiche.ablegen("867", "7", quelle_ticket="867", link="https://example.test/7",
                               erstellt="2026-12-29T11:00:00Z", vorschau="Abgelegt-7", grund="regel",
                               modell_grund=None)
    liste = welt.ablage / "weck_ablage_867.json"

    def gelesen():
        return json.loads(liste.read_text(encoding="utf-8"))["eintraege"]["7"]["gelesen"]

    assert welt.eintragen() == 0
    welt.gh = pr("MERGED")
    welt.sendefehler = True
    welt.takt()
    assert gelesen() is None
    welt.sendefehler = False
    welt.takt()
    [nachricht] = welt.sends
    assert "Abgelegt-7" in nachricht["--body"]
    assert gelesen()


def test_ausnahme_beim_wecken_wird_vermerkt(welt):
    assert welt.eintragen("pr", 123, "--frist-stunden", "1") == 0
    welt.agentfehler = True
    welt.jetzt = START + datetime.timedelta(hours=1)
    welt.takt()
    eintrag = welt.eintrag()
    assert (eintrag["ausgang"], eintrag["geweckt"]) == ("frist", None)
    assert "orca haengt" in eintrag["letzter_fehler"]
    welt.jetzt = START + datetime.timedelta(hours=25)
    welt.takt()
    assert welt.eintrag()["ausgang"] == "unzustellbar"


def test_hoechstens_ein_eintrag_je_takt(welt):
    uhr = [1000.0]
    welt.mp.setattr(welt.ww, "time", SimpleNamespace(monotonic=lambda: uhr[0]))
    assert welt.eintragen("pr", 123) == 0
    assert welt.eintragen("pr", 124) == 0
    welt.gh_aufrufe.clear()

    def takt_nach(sekunden):
        uhr[0] += sekunden
        welt.ww.takt(gesperrt=lambda: False)
        return [aufruf[2] for aufruf in welt.gh_aufrufe]

    assert takt_nach(0) == ["123"]
    assert takt_nach(30) == ["123", "124"]
    assert takt_nach(30) == ["123", "124"]
    assert takt_nach(239) == ["123", "124"]  # 299 s nach dem ersten: noch nicht faellig
    assert takt_nach(1) == ["123", "124", "123"]
    assert takt_nach(30) == ["123", "124", "123", "124"]


def test_unzustellbar_zaehlt_ab_erkennen(welt):
    """Rechner-Pause weit ueber die Frist hinaus: der erste Sendefehler ist nicht endgueltig."""
    assert welt.eintragen("pr", 123, "--frist-stunden", "1") == 0
    welt.sendefehler = True
    for stunden, erwartet in ((100, "frist"), (123, "frist"), (124, "unzustellbar")):
        welt.jetzt = START + datetime.timedelta(hours=stunden)
        welt.takt()
        assert welt.eintrag()["ausgang"] == erwartet
