"""Orca-Liste nach dem Umzug einer Grundkopie: das ausgeblendete alte Projekt fuehrt dieselben Pfade weiter.

Testgrenze: faengt doppelte und uebrig gebliebene Eintraege in der lokalen und in der Liste eines anderen
Rechners und das Wegwerfen ohne Beleg; faengt nicht die echte Orca-App. Orca ist nachgebaut.
"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import ablage_zustand
import herzschlag
import orca_ticket as ot
import ticket_sitzung
import uebergabe_ziel

KENNUNG = {"canonicalKey": "github.com/beispiel/ks"}


def eintrag(repo, pfad, **mehr):
    return {"id": "%s::%s" % (repo, pfad), "repoId": repo, "path": str(pfad), "hostId": "local",
            "branch": "refs/heads/ticket/7-x", **mehr}


class Orca:
    def __init__(self, eintraege, repos, *, fremd=None):
        self.eintraege, self.repos, self.fremd = eintraege, repos, fremd
        self.aufrufe = []
        self.zeiten = []            # (Aufruf, Zeitgrenze)

    def orca(self, *args, **kw):
        self.aufrufe.append(args)
        self.zeiten.append((args[:2], kw.get("zeit")))
        scope = {"omittedHostIds": ["runtime:a"],
                 "omittedHostSelectors": [{"hostId": "runtime:a", "selector": "--environment a"}]}
        if args == ("worktree", "list"):
            return {"worktrees": list(self.eintraege), "truncated": False, "hostScope": scope}
        if args == ("worktree", "list", "--environment", "a"):
            return {"worktrees": list(self.fremd), "truncated": False,
                    "hostScope": {"hostIds": ["local"], "omittedHostIds": []}}
        if args[:2] == ("terminal", "list"):
            return {"terminals": [], "hostScope": scope}
        assert args[:2] == ("repo", "list"), args
        if isinstance(self.repos, Exception):
            raise self.repos
        return {"repos": list(self.repos)}


def alter_eintrag(repo, pfad, **mehr):
    """Gemessene Form des Eintrags unter dem ausgeblendeten Repo: ohne Zweig und Kopf."""
    return eintrag(repo, pfad, **{"branch": "", "head": "", "displayName": "_haupt", **mehr})


class OrcaMitChats(Orca):
    """`path:` trifft bei doppeltem Pfad nur den sichtbaren Eintrag (`neu`), `id:` genau den genannten."""

    def __init__(self, eintraege, repos, chats=(), terminals=(), **mehr):
        super().__init__(eintraege, repos, **mehr)
        self.chats, self.terminals = list(chats), list(terminals)

    def orca(self, *args, **kw):
        if args[:2] not in (("agent", "list"), ("terminal", "list")):
            return super().orca(*args, **kw)
        self.aufrufe.append(args)
        liste, art = (self.chats, "agents") if args[0] == "agent" else (self.terminals, "terminals")
        if "--worktree" in args:
            wahl, _, wert = args[args.index("--worktree") + 1].partition(":")
            treffer = wert if wahl == "id" else "neu::" + wert
            liste = [x for x in liste if x["worktreeId"] == treffer]
        return {art: list(liste), "truncated": False, "hostScope": {"omittedHostIds": []}}


def umgezogen(tmp_path):
    """Neuer Klon da, alter weg und ausgeblendet. Rueckgabe: (Repos, neuer Klon, alter Klon, Baum 7)."""
    da, weg, baum = tmp_path / "neu", tmp_path / "alt", tmp_path / "7"
    (da / ".git").mkdir(parents=True)
    baum.mkdir()
    return [{"id": "neu", "path": str(da)}, {"id": "alt", "path": str(weg), "hiddenAt": 1}], da, weg, baum


def test_eintraege_des_umgezogenen_projekts_zaehlen_nicht(tmp_path):
    repos, da, weg, baum = umgezogen(tmp_path)
    neu = [eintrag("neu", da), eintrag("neu", baum)]
    alle = [*neu, eintrag("alt", weg), eintrag("alt", baum)]

    # Ein gekoppelter Rechner fehlt in der Liste: der lokale Beleg traegt nur ohne die Doppelung.
    naht = Orca(alle, repos)
    assert ot.orca_liste(naht, lokaler_pfad=str(baum))["worktrees"] == neu
    assert ot.eintrag_finden(ot.orca_liste(naht, beleg=True)["worktrees"], str(baum)) == neu[1]

    # Ohne doppelten Pfad und mit allen Ordnern: kein zusaetzlicher Aufruf.
    naht = Orca(neu, repos)
    assert ot.orca_liste(naht, beleg=True)["worktrees"] == neu
    assert naht.aufrufe == [("worktree", "list")]

    # Steht der alte Pfad noch als Klon da, oder ist das Repo sichtbar, oder ist die Repo-Liste
    # unlesbar: unveraendert.
    (weg / ".git").mkdir(parents=True)
    assert ot.orca_liste(Orca(alle, repos), beleg=True)["worktrees"] == alle
    (weg / ".git").rmdir()
    sichtbar = [repos[0], {"id": "alt", "path": str(weg)}]
    assert ot.orca_liste(Orca(alle, sichtbar), beleg=True)["worktrees"] == alle
    for unlesbar in ("kein objekt", ot.OrcaAusfall("antwortet nicht")):
        naht = Orca(alle, unlesbar if isinstance(unlesbar, Exception) else [unlesbar])
        assert ot.orca_liste(naht, beleg=True)["worktrees"] == alle


def test_lage_ueber_rechner_kennt_umgezogenes_projekt(tmp_path):
    haupt, alt_haupt, baum = (str(tmp_path / "f" / n) for n in ("neu", "alt", "7"))
    repos = [{"id": "neu", "path": haupt, "gitRemoteIdentity": KENNUNG},
             {"id": "alt", "path": alt_haupt, "hiddenAt": 1, "gitRemoteIdentity": KENNUNG}]
    neu = [eintrag("neu", haupt), eintrag("neu", baum)]
    nur_alt = eintrag("alt", alt_haupt)
    alle = [*neu, nur_alt, eintrag("alt", baum)]

    gefunden, selektoren, luecken = ot.lage_eintraege(Orca([], repos, fremd=alle), "Luecke")
    # Der Eintrag am alten Grund-Pfad hat kein sichtbares Gegenstueck und bleibt.
    assert gefunden == [*neu, nur_alt] and not luecken
    assert all(selektoren.selektor(e) == ("--environment", "a") for e in gefunden)

    anderes = [repos[0], {**repos[1], "gitRemoteIdentity": {"canonicalKey": "github.com/anderes/repo"}}]
    ohne_kennung = [{k: v for k, v in r.items() if k != "gitRemoteIdentity"} for r in repos]
    sichtbar = [repos[0], {k: v for k, v in repos[1].items() if k != "hiddenAt"}]
    for fall in (anderes, ohne_kennung, sichtbar, ot.OrcaAusfall("antwortet nicht")):
        with pytest.raises(ot.Abbruch):
            ot.lage_eintraege(Orca([], fall, fremd=alle), "Luecke")

    # Dieselbe Regel in der Liste dieses Rechners: dort entscheidet die Platte.
    assert not Path(alt_haupt).exists()
    lokal = Orca(alle, repos, fremd=[])
    gefunden, _, _ = ot.lage_eintraege(lokal, "Luecke")
    assert gefunden == neu


def test_einziger_eintrag_eines_vorhandenen_ordners_bleibt(tmp_path):
    repos, _, _, baum = umgezogen(tmp_path)
    nur_alt = tmp_path / "999"
    nur_alt.mkdir()
    rest = eintrag("alt", nur_alt, branch="refs/heads/ticket/999-x")
    naht = Orca([eintrag("neu", baum), eintrag("alt", baum), rest], repos, fremd=[])

    assert ot.orca_liste(naht, beleg=True)["worktrees"] == [naht.eintraege[0], rest]
    with pytest.raises(ot.Abbruch):                 # der Ordner steht: die Sperre gibt nicht frei
        ot.ordnerlos_pruefen(naht, "999", "ende")


def test_ungleicher_zweig_am_selben_pfad_behaelt_beide(tmp_path):
    repos, _, _, baum = umgezogen(tmp_path)
    neu = eintrag("neu", baum, branch=None)         # etwa mitten im Rebase
    alt = eintrag("alt", baum, branch="refs/heads/ticket/999-x")
    naht = Orca([neu, alt], repos, fremd=[])

    assert ot.orca_liste(naht, beleg=True)["worktrees"] == [neu, alt]
    with pytest.raises(ot.Abbruch):                 # der Ordner steht: die Sperre gibt nicht frei
        ot.ordnerlos_pruefen(naht, "999", "ende")

    # Anderer Rechner (Platte nicht pruefbar): dieselbe Regel.
    fern = Orca([], [{"id": "neu", "path": str(tmp_path / "f" / "neu"), "gitRemoteIdentity": KENNUNG},
                     {"id": "alt", "path": str(tmp_path / "f" / "alt"), "hiddenAt": 1,
                      "gitRemoteIdentity": KENNUNG}], fremd=[neu, alt])
    assert ot.TicketOrdnerSuche(fern).liste("a")["worktrees"] == [neu, alt]


def test_kinder_ids_weggefallener_eintraege_fallen_mit_weg(tmp_path, monkeypatch):
    repos, _, _, baum = umgezogen(tmp_path)
    oben, papier = tmp_path / "code7", str(baum)
    oben.mkdir()
    neu_kind = eintrag("neu", papier, childWorktreeIds=[])
    alt_kind = eintrag("alt", papier, childWorktreeIds=[])
    steuer = eintrag("code", oben, childWorktreeIds=[alt_kind["id"], neu_kind["id"]])
    neu_kind["parentWorktreeId"] = alt_kind["parentWorktreeId"] = steuer["id"]
    naht = Orca([steuer, neu_kind, alt_kind], repos)
    monkeypatch.setattr(ticket_sitzung, "_ablage", lambda: tmp_path / "ablage")
    geprueft = []
    naht.werkstuecke = lambda nr: []
    naht.rolle_von = lambda nr, pfad: geprueft.append(str(pfad)) or "papier"

    # Die Eltern-Kette von `ende` und `ruhen` geht auf: nur der neue Papier-Eintrag ist Kind.
    gefunden = ot.orca_liste(naht, beleg=True)["worktrees"]
    ziel = ot.Ziel(oben, "ticket/7-x")
    assert ot.werkstuecke_finden(naht, ziel, gefunden, "werkstueck") == []
    assert geprueft == [papier]
    assert steuer["childWorktreeIds"] == [alt_kind["id"], neu_kind["id"]]       # Antwort der Naht unberuehrt

    # Die Liste eines anderen Rechners.
    fern = Orca([], [{"id": "neu", "path": str(tmp_path / "f" / "neu"), "gitRemoteIdentity": KENNUNG},
                     {"id": "alt", "path": str(tmp_path / "f" / "alt"), "hiddenAt": 1,
                      "gitRemoteIdentity": KENNUNG}], fremd=[steuer, neu_kind, alt_kind])
    oben_fern = ot.TicketOrdnerSuche(fern).liste("a")["worktrees"][0]
    assert oben_fern["childWorktreeIds"] == [neu_kind["id"]]


def test_alter_eintrag_ohne_ordner_faellt_auch_allein_weg(tmp_path):
    repos, da, _, _ = umgezogen(tmp_path)
    geraeumt = tmp_path / "8"                       # der neue Eintrag ist schon ausgetragen, der Ordner weg
    sichtbar_ohne_ordner = eintrag("neu", tmp_path / "9")
    naht = Orca([eintrag("neu", da), sichtbar_ohne_ordner, eintrag("alt", geraeumt)], repos)

    gefunden = ot.orca_liste(naht, beleg=True)["worktrees"]
    assert ot.eintrag_finden(gefunden, str(geraeumt)) is None
    assert sichtbar_ohne_ordner in gefunden         # Eintraege sichtbarer Repos bleiben


def test_direkte_leser_kennen_umgezogenes_projekt(tmp_path):
    repos, _, _, baum = umgezogen(tmp_path)
    neu = eintrag("neu", baum)
    doppelt = [neu, eintrag("alt", baum)]
    naht = Orca(doppelt, repos)
    agenten = {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": ["runtime:a"]}}

    # Start- und Terminal-Beleg ueber den Pfad: mit Doppelung "nicht nachweislich lokal".
    assert ot.start_agenten(naht, agenten, "Folge", ordner=str(baum)) == []
    assert ot.Naht.terminale_im(naht, str(baum)) == []

    # Die Ordner-Suche, hier und auf einem anderen Rechner.
    haupt, alt_haupt = str(tmp_path / "f" / "neu"), str(tmp_path / "f" / "alt")
    fern = Orca(doppelt, repos, fremd=doppelt)
    suche = ot.TicketOrdnerSuche(fern)
    assert suche.liste(None)["worktrees"] == [neu]
    fern.repos = [{"id": "neu", "path": haupt, "gitRemoteIdentity": KENNUNG},
                  {"id": "alt", "path": alt_haupt, "hiddenAt": 1, "gitRemoteIdentity": KENNUNG}]
    assert suche.liste("a")["worktrees"] == [neu]
    # Der Zusatzaufruf hat dieselbe Zeitgrenze wie seine Liste; hier: keine, dort: die Fremd-Grenze.
    assert [z for a, z in fern.zeiten if a == ("repo", "list")] == [None, ot.MARKEN_FREMD_ZEIT_S]


def test_erlaubte_doppel_loesen_keinen_ausfall_aus(tmp_path, monkeypatch):
    geschrieben = []
    monkeypatch.setattr(ablage_zustand, "lies", lambda name: {})
    monkeypatch.setattr(ablage_zustand, "aendere", lambda *a: geschrieben.append(a))
    bereich = eintrag("r", tmp_path / "arbeit", branch=None)
    erlaubt = [bereich, {**bereich, "id": bereich["id"] + "::workspace:1"}]
    unerlaubt = [bereich, eintrag("s", tmp_path / "arbeit", branch=None)]
    ausfall = ot.OrcaAusfall("repo list antwortet nicht")

    naht = Orca([], ausfall, fremd=erlaubt)
    assert ot.lage_eintraege(ot._MarkenListen(naht), "Luecke")[0] == erlaubt
    assert not [a for a in naht.aufrufe if a[:2] == ("repo", "list")]

    listen = ot._MarkenListen(Orca([], ausfall, fremd=unerlaubt))
    with pytest.raises(ot.Abbruch):                 # das unerlaubte Doppel bricht weiter ab
        ot.lage_eintraege(listen, "Luecke")
    assert not listen.neu_ausgefallen and not geschrieben


def test_alter_eintrag_ohne_zweigangabe_faellt_weg(tmp_path):
    repos, _, _, baum = umgezogen(tmp_path)
    neu = eintrag("neu", baum)
    ohne_feld = {k: v for k, v in alter_eintrag("alt", baum).items() if k != "branch"}
    for alt in (alter_eintrag("alt", baum), ohne_feld):
        naht = Orca([neu, alt], repos)
        assert ot.orca_liste(naht, beleg=True)["worktrees"] == [neu]

        fern = Orca([], [{"id": "neu", "path": str(tmp_path / "f" / "neu"), "gitRemoteIdentity": KENNUNG},
                         {"id": "alt", "path": str(tmp_path / "f" / "alt"), "hiddenAt": 1,
                          "gitRemoteIdentity": KENNUNG}], fremd=[neu, alt])
        assert ot.TicketOrdnerSuche(fern).liste("a")["worktrees"] == [neu]


@pytest.mark.parametrize("selektor", [(), ("--environment", "a")])
def test_chat_am_alten_eintrag_sperrt_das_raeumen(tmp_path, selektor):
    repos, _, _, baum = umgezogen(tmp_path)
    doppelt = [eintrag("neu", baum), alter_eintrag("alt", baum)]
    chat = {"orcaSessionId": "s-alt", "state": "working", "worktreeId": doppelt[1]["id"]}
    terminal = {"handle": "t-alt", "connected": True, "worktreeId": doppelt[1]["id"]}
    naht = OrcaMitChats(doppelt, repos, [chat], [terminal], fremd=doppelt)

    assert ot.Naht.sitzungen_im(naht, baum, selektor) == [chat]
    if not selektor:
        assert ot.Naht.terminale_im(naht, baum) == [terminal]

    # Ohne Doppelung bleibt es bei dem einen `path:`-Aufruf.
    einfach = OrcaMitChats(doppelt[:1], repos, fremd=doppelt[:1])
    assert ot.Naht.sitzungen_im(einfach, baum, selektor) == []
    assert [a for a in einfach.aufrufe if a[0] == "agent"] == [
        ("agent", "list", *selektor, "--worktree", "path:" + str(baum))]

    # Ist die Zusatz-Lesung nicht moeglich, heisst das nie "keine Sitzung".
    class Ohne(OrcaMitChats):
        def orca(self, *args, **kw):
            if args[:2] == ("agent", "list") and "--worktree" not in args:
                raise ot.OrcaAusfall("antwortet nicht")
            return super().orca(*args, **kw)

    with pytest.raises(ot.Abbruch):
        ot.Naht.sitzungen_im(Ohne(doppelt, repos, fremd=doppelt), baum, selektor)


def test_zustellung_findet_chat_am_alten_eintrag(tmp_path, monkeypatch):
    baum = tmp_path / "worktrees" / "7"
    baum.mkdir(parents=True)
    (baum / ".git").write_text("gitdir: anderswo", encoding="utf-8")
    chat = {"orcaSessionId": "s-alt", "state": "working", "hostId": "local",
            "worktreeId": "alt::" + str(baum)}
    fremd = {**chat, "orcaSessionId": "s-fremd", "worktreeId": "alt::" + str(tmp_path / "8")}

    def lauf(befehl, *a):
        liste = [] if "--worktree" in befehl else [fremd, chat]
        return SimpleNamespace(stdout=json.dumps({"result": {"agents": liste}}))

    monkeypatch.setattr(herzschlag, "_orca_weg", lambda: ["orca"])
    monkeypatch.setattr(herzschlag, "_ticket_daecher", lambda stempel=None: [tmp_path / "worktrees"])
    monkeypatch.setattr(herzschlag, "_lauf", lauf)
    assert herzschlag._sitzung_fuer("7") == ("s-alt", None)

    monkeypatch.setattr(uebergabe_ziel, "_lauf", lambda befehl, *a: lauf(befehl).stdout)
    assert uebergabe_ziel._sitzung(herzschlag, ["orca"], baum, 4) is True
