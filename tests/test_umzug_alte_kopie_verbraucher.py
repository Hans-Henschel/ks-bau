"""Bot-Texte, Wecker und Windows-Aufgaben folgen umgezogenen Grundkopien (W-KSBAU-6 P-B'8-6 Teil 2, Punkt 4).

Testgrenze: faengt Pfade in Rechten, Texten, Weckern und Aufgaben-Definitionen; faengt nicht, ob Claude eine
Rechte-Zeile auf dem echten Rechner annimmt und ob Windows die Aufgabe startet. Alles in tmp_path.
"""
import json
import re
from pathlib import Path

import pytest

from tests import test_aufgaben_umstellen as ta
from tests import test_cockpit_umstellen as tc
from tests import test_umzug_zwei_orte as zwei
from tests.test_worker_wecker_umstellen import Orca, wecker

import ablage_zustand  # noqa: E402
import aufgaben_umstellen as au  # noqa: E402
import herzschlag_umstellen as hu  # noqa: E402
import worker_automationen as wau  # noqa: E402
import wurzeln as w  # noqa: E402
from scripts import worker_werte as ww  # noqa: E402

welt, ordner = zwei.welt, zwei.ordner

REPO = Path(__file__).resolve().parents[1]
VORLAGEN = ["docs/worker/bots/%s.%s" % (bot, art) for bot in ("ks-chef", "ks-spaeher", "ks-waechter")
            for art in ("settings.json", "SOUL.md")]
VORLAGEN += ["docs/worker/%s.md" % n for n in ("morgen-briefing", "neuerungen-prompt", "spiele-ernte")]
ORT_TEXT = "Z:/Kunst_Ort"
ALT = ("Bau_System", "Bau_System.fremd/ks-bau/_haupt")
NEU = ("kalter-stern/_haupt", "ks-bau/_haupt")


def klon(*teile):
    pfad = ordner(*teile)
    ordner(pfad, ".git")
    return pfad


def rechner_werte(**eigene):
    """Kunstwerte fuer alle Namen ohne Vorgabe, nur die zwei Grundkopie-Namen bleiben zu berechnen."""
    namen = json.loads((REPO / "config/worker_werte.json").read_bytes())["werte"]
    werte = {n: ("//z/Kunst_Ort" if n.endswith("_RECHTE") else ORT_TEXT if n == "BOT_ORT_BASH" else "Kunst-" + n)
             for n, e in namen.items()
             if e["vorgabe"] is None and n not in ("BOT_HAUPT_ORDNER", "BOT_KOPIE_ORDNER")}
    datei = Path(ablage_zustand.pfad("worker_werte_rechner.json"))
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps({"version": 1, "werte": dict(werte, **eigene)}), encoding="utf-8")


def fertig(rel, text=None):
    quelle = REPO / rel
    return ww.einsetzen(quelle.read_text(encoding="utf-8") if text is None else text, quelle)


def regelzahl(rel):
    rechte = json.loads(fertig(rel))["permissions"]
    return {k: len(v) for k, v in rechte.items() if isinstance(v, list)}


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_bot_texte_folgen_dem_ort_der_grundkopien(welt):
    rechner_werte()
    klon(welt.ort, ALT[0]), klon(welt.ort, ALT[1])
    vorher = {rel: regelzahl(rel) for rel in VORLAGEN if rel.endswith(".json")}
    for teil in ALT:
        (welt.ort / teil / ".git").rmdir()
    klon(welt.ort, NEU[0]), klon(welt.ort, NEU[1])
    texte = {rel: fertig(rel) for rel in VORLAGEN}
    for rel, text in texte.items():
        assert "%s/Bau_System/" % ORT_TEXT not in text and "Bau_System.fremd/ks-bau" not in text, rel
        for ende in (" ", "`", "\\\""):
            assert "%s/Bau_System%s" % (ORT_TEXT, ende) not in text, rel
    assert "//z/Kunst_Ort/kalter-stern/_haupt/**" in texte["docs/worker/bots/ks-spaeher.settings.json"]
    waechter = texte["docs/worker/bots/ks-waechter.settings.json"]
    for teil in NEU:
        assert "%s/%s/scripts/worker_start.py" % (ORT_TEXT, teil) in waechter
    assert {rel: regelzahl(rel) for rel in vorher} == vorher
    # Ein Eintrag in der Rechner-Datei bricht ab. KS_FREMD_ABLAGE verschiebt den Wert nicht mehr (frueher Abbruch
    # ausserhalb des System-Orts); das prueft test_ort_kommt_nur_aus_der_ortsvariable.
    rechner_werte(BOT_KOPIE_ORDNER="eigen/kopie")
    with pytest.raises(ww.WorkerFehler):
        fertig("docs/worker/bots/ks-waechter.settings.json")


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_ohne_umzug_bleiben_bot_texte_gleich(welt):
    rechner_werte()
    klon(welt.ort, ALT[0]), klon(welt.ort, ALT[1])
    assert ww.einsetzen("@@{BOT_HAUPT_ORDNER}|@@{BOT_KOPIE_ORDNER}", "probe.md") == "|".join(ALT)
    for rel in VORLAGEN:
        roh = (REPO / rel).read_text(encoding="utf-8")
        woertlich = roh.replace("@@{BOT_HAUPT_ORDNER}", ALT[0]).replace("@@{BOT_KOPIE_ORDNER}", ALT[1])
        assert fertig(rel) == fertig(rel, woertlich), rel
        # Hinter dem Ordner steht ein Trenner: ein verschlucktes Leerzeichen macht die Rechte-Zeile wertlos.
        assert not re.search(r"@@\{BOT_(?:HAUPT|KOPIE)_ORDNER\}(?![/ `\\])", roh), rel
    spaeher = fertig("docs/worker/bots/ks-spaeher.settings.json")
    for teil, befehle in ((ALT[0], ("log:*", "show:*", "fetch origin")), (ALT[1], ("fetch origin",))):
        for befehl in befehle:
            assert '"Bash(git -C %s/%s %s)"' % (ORT_TEXT, teil, befehl) in spaeher, (teil, befehl)


def skripte(wurzel):
    for name in ("worker_automationen.py", "worker_start.py"):
        datei = ordner(wurzel, "scripts") / name
        datei.write_text("# x", encoding="utf-8")
    return wurzel


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_wecker_ziehen_von_alter_zu_neuer_kopie(welt, monkeypatch):
    alt_haupt, alt_kopie = welt.ort / ALT[0], welt.ort / ALT[1]
    neu_haupt = skripte(klon(welt.ort, NEU[0]))
    neu_kopie = skripte(klon(welt.ort, NEU[1]))
    monkeypatch.setattr(w, "_origin_adresse", lambda pfad, *a: (0, "https://example.invalid/t/ks-bau.git"))
    monkeypatch.setattr(wau, "_HERE", neu_kopie / "scripts")
    orca = Orca([wecker(alt_kopie.as_posix(), "KS-Worker-a", 1), wecker(alt_haupt.as_posix(), "KS-Worker-b", 2),
                 wecker(neu_haupt.as_posix(), "KS-Worker-c", 3)])
    aus = []
    ende = wau.umstellen(ausfuehren=True, orca=orca, ausgabe=aus.append)
    text = "\n".join(aus)
    for eintrag in orca.stand:
        befehle = eintrag["precheck"]["command"] + eintrag["prompt"].replace("\\", "/")
        assert befehle.count(neu_kopie.as_posix() + "/scripts/") == 3, text
    # Die genannten Papiere liegen noch an Orten, die es nicht mehr gibt: gemeldet, nicht still.
    assert ende == wau.EXIT_ABWEICHUNG, text
    for eintrag, ort in (("KS-Worker-a", alt_kopie), ("KS-Worker-b", alt_haupt)):
        assert any(z.startswith(eintrag) and "%s/docs/worker/x.md" % ort.as_posix() in z for z in aus), text
    # Die Art der Meldung kommt aus der Zeile des Weckers auf dem verlassenen Ort, nicht aus ihrem Wortlaut.
    def teile(wecker_name, ort):
        pfad = "%s/docs/worker/x.md" % ort.as_posix()
        return [t for t in (z.split(" · ") for z in aus)
                if len(t) == 3 and t[0] == wecker_name and t[2].startswith(pfad)]

    art = teile("KS-Worker-a", alt_kopie)[0][1]
    assert not any(z.startswith("KS-Worker-c · %s · " % art) for z in aus), text


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
@pytest.fixture
def cockpit(tmp_path, monkeypatch):
    yield from tc.welt.__wrapped__(tmp_path, monkeypatch)


def test_cockpit_aufgaben_ziehen_von_alter_zu_neuer_kopie(cockpit, capsys, monkeypatch):
    alt_haupt, alt_kopie = cockpit.haupt, cockpit.kopie
    neu_haupt, neu_kopie = klon(cockpit.ort, NEU[0]), klon(cockpit.ort, NEU[1])
    for teil in ("docs/vorhaben", "docs/worker"):
        ordner(neu_haupt, teil)
    (ordner(neu_kopie, "scripts") / "cockpit_takt_start.py").write_text("", encoding="utf-8")
    for name, alt in zip(tc.NAMEN, (alt_kopie, alt_haupt)):
        cockpit.aufgaben[name]["xml"] = tc._xml(alt, name)
    cockpit.haupt, cockpit.kopie = neu_haupt, neu_kopie
    monkeypatch.setattr(cockpit.modul, "__file__", str(neu_kopie / "scripts" / "cockpit_umstellen.py"))
    rc, text = tc._lauf(cockpit, capsys)
    assert rc == 0, text
    assert cockpit.stand() == cockpit.neu(), text


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_aufgaben_nehmen_den_arbeitsordner_mit(welt, capsys):
    kopie = klon(welt.ort, NEU[1])
    for name in ta.NAMEN_IN_KOPIE:
        (ordner(kopie, "scripts") / name).write_text("", encoding="utf-8")
    alt_haupt, alt_kopie, fremd = welt.ort / ALT[0], welt.ort / ALT[1], welt.ort / "anderswo"
    (ordner(alt_haupt, "scripts") / "langfuse_modell_bericht.py").write_text("", encoding="utf-8")
    ordner(alt_haupt, ".git")
    ordner(alt_kopie, "scripts")      # der Rueckweg geht nur auf Ordner, die es gibt
    aufgaben = ta.Welt()

    def lege(name, arbeitsordner, argumente=None):
        xml = ta.aufgabe(argumente or ta.ARGUMENTE[name])
        aufgaben.aufgaben[name] = xml.replace("<WorkingDirectory>%s<" % ta.HAUPT,
                                              "<WorkingDirectory>%s<" % arbeitsordner)

    lege("KS-Modell-Hinweise", alt_haupt)
    # Skript schon umgestellt: nur der Arbeitsordner ist noch alt.
    lege("KS_set_phase", alt_kopie / "scripts", '"%s"' % (kopie / "scripts" / "set_phase_prom.py"))
    lege("KS_wartezeit", fremd)
    vorher = dict(aufgaben.aufgaben)
    # Ohne Umzug des Hauptordners bleibt ein Arbeitsordner dort stehen.
    im_haupt = aufgaben.aufgaben["KS_set_phase"].replace(str(alt_kopie / "scripts"), str(alt_haupt))
    assert au._umgestellt("KS_set_phase", im_haupt, kopie)[0] is None
    (alt_haupt / ".git").rmdir()
    klon(welt.ort, NEU[0])

    def arbeitsordner(name):
        return hu._aktionen(hu._baum(aufgaben.aufgaben[name]))[0][2]

    assert au.main(["--ausfuehren"], aussen=aufgaben, klon=kopie) == 0, capsys.readouterr().out
    assert arbeitsordner("KS-Modell-Hinweise") == str(welt.ort / NEU[0])
    assert arbeitsordner("KS_set_phase") == str(kopie / "scripts")
    assert arbeitsordner("KS_wartezeit") == str(fremd)
    capsys.readouterr()
    # Rueckweg: die eigene Arbeitsordner-Aenderung zaehlt nicht als Handaenderung.
    assert au.main(["--zurueck"], aussen=aufgaben, klon=kopie) == 0
    aus = capsys.readouterr().out
    assert "weicht von der Sicherung ab" not in aus, aus
    for name in ("KS-Modell-Hinweise", "KS_set_phase"):
        assert hu._aktionen(hu._baum(aufgaben.aufgaben[name])) == hu._aktionen(hu._baum(vorher[name])), aus


def aufgaben_welt(welt, **arbeitsordner):
    """(Werkzeug-Kopie am neuen Ort, nachgestellter Aufgabenplaner) mit den genannten Arbeitsordnern."""
    kopie = klon(welt.ort, NEU[1])
    for name in ta.NAMEN_IN_KOPIE:
        (ordner(kopie, "scripts") / name).write_text("", encoding="utf-8")
    aufgaben = ta.Welt()
    aufgaben.aufgaben = {
        name: ta.aufgabe(ta.ARGUMENTE[name]).replace("<WorkingDirectory>%s<" % ta.HAUPT,
                                                     "<WorkingDirectory>%s<" % pfad)
        for name, pfad in arbeitsordner.items()}
    return kopie, aufgaben


def steht_in(aufgaben, name):
    return hu._aktionen(hu._baum(aufgaben.aufgaben[name]))[0][2]


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_arbeitsordner_im_hauptordner_bleibt_beim_hauptordner(welt, capsys):
    alt_haupt, neu_haupt = welt.ort / ALT[0], klon(welt.ort, NEU[0])
    kopie, aufgaben = aufgaben_welt(welt, KS_set_phase=alt_haupt, KS_wartezeit=alt_haupt / "teil")
    vorher = dict(aufgaben.aufgaben)
    # Den Unterordner gibt es am jetzigen Hauptordner nicht: Hindernis, keine Aufgabe wird geaendert.
    assert au.main(["--ausfuehren"], aussen=aufgaben, klon=kopie) == 1
    assert str(neu_haupt / "teil") in capsys.readouterr().out
    assert aufgaben.aufgaben == vorher
    ordner(neu_haupt, "teil")
    assert au.main(["--ausfuehren"], aussen=aufgaben, klon=kopie) == 0, capsys.readouterr().out
    assert steht_in(aufgaben, "KS_set_phase") == str(neu_haupt)
    assert steht_in(aufgaben, "KS_wartezeit") == str(neu_haupt / "teil")


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_rueckweg_sichert_spaetere_handaenderung(welt, capsys):
    alt_haupt = klon(welt.ort, ALT[0])
    kopie, aufgaben = aufgaben_welt(welt, KS_set_phase=alt_haupt)
    assert au.main(["--ausfuehren"], aussen=aufgaben, klon=kopie) == 0, capsys.readouterr().out
    assert steht_in(aufgaben, "KS_set_phase") == str(alt_haupt)      # ohne Umzug bleibt er
    # Von Hand auf einen anderen Grundkopie-Ort gestellt: das war nicht der Umsteller.
    von_hand = str(welt.ort / NEU[0])
    aufgaben.aufgaben["KS_set_phase"] = aufgaben.aufgaben["KS_set_phase"].replace(
        "<WorkingDirectory>%s<" % alt_haupt, "<WorkingDirectory>%s<" % von_hand)
    assert steht_in(aufgaben, "KS_set_phase") == von_hand
    capsys.readouterr()
    assert au.main(["--zurueck"], aussen=aufgaben, klon=kopie) == 0
    aus = capsys.readouterr().out
    ablage = Path(ablage_zustand.ordner()) / au.SICHERUNG_ORDNER
    gesichert = list(ablage.glob("KS_set_phase_vor_rueckweg_*.xml"))
    assert len(gesichert) == 1 and von_hand in gesichert[0].read_bytes().decode("utf-16"), aus
    assert gesichert[0].name in aus and steht_in(aufgaben, "KS_set_phase") == str(alt_haupt), aus


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_ohne_ortsvariable_keine_falschen_rechte(welt, monkeypatch):
    rechner_werte()
    haupt, kopie = klon(welt.ort, ALT[0]), klon(welt.ort, ALT[1])
    monkeypatch.setattr(w, "_origin_adresse", lambda pfad, *a: (0, "https://example.invalid/t/ks-bau.git"))
    monkeypatch.delenv("KS_SYSTEM_ORT")
    # Ohne Variable nie: weder vom Hauptordner noch aus der Werkzeug-Kopie gefunden.
    for gefunden in (haupt, kopie):
        monkeypatch.setattr(w, "_BAU_SYSTEM_MAIN_ROOT", gefunden.as_posix())
        for name in ("BOT_HAUPT_ORDNER", "BOT_KOPIE_ORDNER"):
            with pytest.raises(ww.WorkerFehler):
                ww.einsetzen("@@{%s}" % name, "probe.md")
        with pytest.raises(ww.WorkerFehler):
            fertig("docs/worker/bots/ks-waechter.settings.json")


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_rueckweg_der_wecker_prueft_die_skripte(welt, monkeypatch):
    alt_haupt = skripte(klon(welt.ort, ALT[0]))
    alt_kopie = skripte(klon(welt.ort, ALT[1]))
    monkeypatch.setattr(w, "_origin_adresse", lambda pfad, *a: (0, "https://example.invalid/t/ks-bau.git"))
    monkeypatch.setattr(wau, "_HERE", alt_kopie / "scripts")
    orca = Orca([wecker(alt_haupt.as_posix(), "KS-Worker-a", 1)])
    aus = []
    wau.umstellen(ausfuehren=True, orca=orca, ausgabe=aus.append)
    assert len(orca.edits()) == 1, aus
    sicherung = Path(ablage_zustand.pfad(wau.SICHERUNG_ORDNER)) / "id-1.json"
    gesichert = sicherung.read_bytes()
    # Der Hauptordner zieht um: die Sicherung nennt Skripte, die es dort nicht mehr gibt.
    neu_haupt = welt.ort / NEU[0]
    neu_haupt.parent.mkdir()
    alt_haupt.rename(neu_haupt)
    for nur in (None, "a"):
        aus = []
        ende = wau.umstellen(ausfuehren=True, zurueck=True, nur=nur, orca=orca, ausgabe=aus.append)
        assert ende == wau.EXIT_ABWEICHUNG, aus
        assert any(z.startswith("KS-Worker-a") and "%s/scripts/worker_start.py" % alt_haupt.as_posix() in z
                   for z in aus), aus
        assert len(orca.edits()) == 1 and sicherung.read_bytes() == gesichert, aus
    # Stehen die Skripte wieder, geht der Rueckweg mit derselben Sicherung.
    neu_haupt.rename(alt_haupt)
    aus = []
    assert wau.umstellen(ausfuehren=True, zurueck=True, orca=orca, ausgabe=aus.append) == wau.EXIT_OK, aus
    assert len(orca.edits()) == 2 and alt_haupt.as_posix() + "/scripts/" in orca.stand[0]["prompt"], aus


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_rechte_werte_lassen_keine_platzhalter_zu(welt):
    klon(welt.ort, ALT[0]), klon(welt.ort, ALT[1])
    spaeher = "docs/worker/bots/ks-spaeher.settings.json"
    for name in ("BOT_HAUPT_ORDNER", "BOT_KOPIE_ORDNER"):
        for wert in ("**", "*", "a/*", "a?", "a[1]", "a{b}", "a(b)", 'a"b', "a'b", "a$b", "a;b", "a&b", "a|b",
                     "a%b%", "a!", "a,b", "..", "a/..", "./a", "a./b", "a.", "/a", "a/", "a//b", "C:/a", "a b"):
            rechner_werte(**{name: wert})
            with pytest.raises(ww.WorkerFehler) as fehler:
                ww.einsetzen("@@{%s}" % name, "probe.md")
            assert name in str(fehler.value), wert
        rechner_werte(**{name: "**"})
        with pytest.raises(ww.WorkerFehler):
            fertig(spaeher)
    # Auch ein wohlgeformter Eintrag bricht ab: die Ordner kommen allein aus der Regel.
    rechner_werte(BOT_HAUPT_ORDNER="Eigen_1/k-2.alt/Ordner")
    with pytest.raises(ww.WorkerFehler):
        ww.einsetzen("@@{BOT_HAUPT_ORDNER}", "probe.md")


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_rechner_eintrag_verschiebt_die_grundkopien_nicht(welt):
    klon(welt.ort, ALT[0]), klon(welt.ort, ALT[1])
    datei = Path(ablage_zustand.pfad("worker_werte_rechner.json"))
    for name, gleich in zip(("BOT_HAUPT_ORDNER", "BOT_KOPIE_ORDNER"), ALT):
        for wert in ("anderswo", gleich, ""):
            rechner_werte(**{name: wert})
            for probe in (lambda: ww.einsetzen("@@{%s}" % name, "probe.md"),
                          lambda: fertig("docs/worker/bots/ks-waechter.settings.json")):
                with pytest.raises(ww.WorkerFehler) as fehler:
                    probe()
                assert name in str(fehler.value) and datei.name in str(fehler.value), wert
            # Ein Text, der den Namen nicht nutzt, bleibt unberuehrt.
            assert ww.einsetzen("@@{BOT_ORT_BASH}", "probe.md") == ORT_TEXT


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_rueckweg_der_aufgaben_braucht_die_ortsvariable_nicht(welt, monkeypatch, capsys):
    alt_haupt = klon(welt.ort, ALT[0])
    kopie, aufgaben = aufgaben_welt(welt, KS_set_phase=alt_haupt)
    neu_haupt = welt.ort / NEU[0]
    neu_haupt.parent.mkdir()
    alt_haupt.rename(neu_haupt)
    assert au.main(["--ausfuehren"], aussen=aufgaben, klon=kopie) == 0, capsys.readouterr().out
    assert steht_in(aufgaben, "KS_set_phase") == str(neu_haupt)
    neu_haupt.rename(alt_haupt)
    monkeypatch.delenv("KS_SYSTEM_ORT")
    capsys.readouterr()
    assert au.main(["--zurueck"], aussen=aufgaben, klon=kopie) == 0, capsys.readouterr().out
    assert steht_in(aufgaben, "KS_set_phase") == str(alt_haupt)
    # Ohne bestimmbare Regel zaehlt der neue Arbeitsordner als Abweichung: die jetzige Fassung ist gesichert.
    ablage = Path(ablage_zustand.ordner()) / au.SICHERUNG_ORDNER
    gesichert = list(ablage.glob("KS_set_phase_vor_rueckweg_*.xml"))
    assert len(gesichert) == 1 and str(neu_haupt) in gesichert[0].read_bytes().decode("utf-16")


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_wecker_ziel_ist_die_kopie_der_rechte(welt, monkeypatch):
    alt_haupt = skripte(klon(welt.ort, ALT[0]))
    alt_kopie = skripte(klon(welt.ort, ALT[1]))
    skripte(klon(welt.ort, NEU[0]))
    neu_kopie = skripte(klon(welt.ort, NEU[1]))
    monkeypatch.setattr(w, "_origin_adresse", lambda pfad, *a: (0, "https://example.invalid/t/ks-bau.git"))
    # Die Rechte gelten der alten Kopie, das Skript laeuft aus der neuen.
    assert ww.einsetzen("@@{BOT_KOPIE_ORDNER}", "probe.md") == ALT[1]
    monkeypatch.setattr(wau, "_HERE", neu_kopie / "scripts")
    orca = Orca([wecker(alt_haupt.as_posix(), "KS-Worker-a", 1), wecker(alt_kopie.as_posix(), "KS-Worker-b", 2)])
    for ausfuehren in (False, True):
        with pytest.raises(wau.WorkerFehler) as fehler:
            wau.umstellen(ausfuehren=ausfuehren, orca=orca, ausgabe=lambda z: None)
        assert alt_kopie.as_posix() in str(fehler.value) and neu_kopie.as_posix() in str(fehler.value)
    assert orca.edits() == []
    assert wau.umstellen(ausfuehren=True, zurueck=True, orca=orca, ausgabe=lambda z: None) == wau.EXIT_OK


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_ort_kommt_nur_aus_der_ortsvariable(welt, monkeypatch, capsys):
    rechner_werte()
    haupt, kopie = klon(welt.ort, ALT[0]), klon(welt.ort, ALT[1])
    ticket = klon(welt.ort, "Bau_System.worktrees", "4611")
    probe = "@@{BOT_HAUPT_ORDNER}|@@{BOT_KOPIE_ORDNER}"
    waechter = "docs/worker/bots/ks-waechter.settings.json"
    soll = fertig(waechter)
    for name in ("KS_MAIN_ROOT", "MAIN_ROOT", "REPO_ROOT", "KS_FREMD_ABLAGE"):
        for ziel in (ticket, kopie):
            monkeypatch.setenv(name, str(ziel))
            assert ww.einsetzen(probe, "probe.md") == "|".join(ALT), name
            assert fertig(waechter) == soll, name
            monkeypatch.delenv(name)
    for name in ("KS_MAIN_ROOT", "MAIN_ROOT", "REPO_ROOT"):
        monkeypatch.setenv(name, str(ticket))
    werkzeug, aufgaben = aufgaben_welt(welt, KS_set_phase=haupt)
    vorher = dict(aufgaben.aufgaben)
    # Die neue Kopie allein: der Arbeitsordner im Hauptordner bleibt, trotz der Variablen des Aufrufers.
    assert au.main(["--ausfuehren"], aussen=aufgaben, klon=werkzeug) == 0, capsys.readouterr().out
    assert steht_in(aufgaben, "KS_set_phase") == str(haupt)
    assert w.grundkopien().hauptordner == haupt.as_posix()
    aufgaben.aufgaben = dict(vorher)
    # Wecker: ein Ticket-Ordner aus REPO_ROOT ist weder Hauptordner noch Quell-Ort.
    monkeypatch.setattr(w, "_origin_adresse", lambda pfad, *a: (0, "https://example.invalid/t/ks-bau.git"))
    skripte(kopie), skripte(ticket)
    monkeypatch.setattr(wau, "_HERE", kopie / "scripts")
    orca = Orca([wecker(ticket.as_posix(), "KS-Worker-a", 1), wecker(haupt.as_posix(), "KS-Worker-b", 2)])
    aus = []
    wau.umstellen(ausfuehren=True, orca=orca, ausgabe=aus.append)
    assert [e[2] for e in orca.edits()] == ["id-2"], aus

    def bricht_ab():
        with pytest.raises(ww.WorkerFehler) as fehler:
            ww.einsetzen(probe, "probe.md")
        capsys.readouterr()
        assert au.main(["--ausfuehren"], aussen=aufgaben, klon=werkzeug) == 1
        assert aufgaben.aufgaben == vorher
        return str(fehler.value), capsys.readouterr().out

    # Beide Orte sind derselbe.
    with monkeypatch.context() as m:
        m.setattr(w, "code_grundkopie", lambda *a, **k: haupt.as_posix())
        bricht_ab()
    # Am Ort des Hauptordners steht kein Klon.
    (haupt / ".git").rmdir()
    for text in bricht_ab():
        assert haupt.as_posix() in text
    (haupt / ".git").mkdir()
    # Ohne die Ortsvariable im laufenden Fenster: der Handgriff nennt sie.
    monkeypatch.delenv("KS_SYSTEM_ORT")
    for text in bricht_ab():
        assert "KS_SYSTEM_ORT" in text
    with pytest.raises(wau.WorkerFehler):
        wau.umstellen(orca=Orca([]), ausgabe=lambda z: None)


# Rueckverfolgung: Plan B'8, P-B'8-6 Teil 2 Punkt 4 | "Stellen mit fest eingetragenem Pfad der Werkzeug-Kopie"
def test_rueckweg_geht_nie_auf_verlassene_orte(welt, cockpit, capsys, monkeypatch):
    # Windows-Aufgaben: der gesicherte Arbeitsordner ist nach dem Umzug weg.
    ort = ordner(welt.ort, "aufgaben")
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    haupt = klon(ort, ALT[0])
    werkzeug = klon(ort, NEU[1])
    for name in ta.NAMEN_IN_KOPIE:
        (ordner(werkzeug, "scripts") / name).write_text("", encoding="utf-8")
    aufgaben = ta.Welt()
    aufgaben.aufgaben = {name: ta.aufgabe(ta.ARGUMENTE[name]).replace(
        "<WorkingDirectory>%s<" % ta.HAUPT, "<WorkingDirectory>%s<" % haupt)
        for name in ("KS_set_phase", "KS_lastwaechter")}
    neu_haupt = ort / NEU[0]
    neu_haupt.parent.mkdir()
    haupt.rename(neu_haupt)
    assert au.main(["--ausfuehren"], aussen=aufgaben, klon=werkzeug) == 0, capsys.readouterr().out
    assert steht_in(aufgaben, "KS_lastwaechter") == str(neu_haupt)
    stand = dict(aufgaben.aufgaben), dict(aufgaben.prozessliste)
    aufgaben.aufrufe.clear()
    capsys.readouterr()
    assert au.main(["--zurueck"], aussen=aufgaben, klon=werkzeug) == 1
    assert str(haupt) in capsys.readouterr().out
    # Keine Wirkung: kein Beenden des Dauerlaeufers, kein Anlegen.
    assert aufgaben.aufrufe == [] and (aufgaben.aufgaben, aufgaben.prozessliste) == stand
    neu_haupt.rename(haupt)
    assert au.main(["--zurueck"], aussen=aufgaben, klon=werkzeug) == 0, capsys.readouterr().out
    assert steht_in(aufgaben, "KS_lastwaechter") == str(haupt)

    # Cockpit: Skript oder Arbeitsordner der Sicherung sind weg.
    monkeypatch.setenv("KS_SYSTEM_ORT", str(cockpit.ort))
    alt_haupt, alt_kopie = cockpit.haupt, cockpit.kopie
    neu_haupt, neu_kopie = klon(cockpit.ort, NEU[0]), klon(cockpit.ort, NEU[1])
    for teil in ("docs/vorhaben", "docs/worker"):
        ordner(neu_haupt, teil)
    (ordner(neu_kopie, "scripts") / "cockpit_takt_start.py").write_text("", encoding="utf-8")
    for name, alt in zip(tc.NAMEN, (alt_kopie, alt_haupt)):
        cockpit.aufgaben[name]["xml"] = tc._xml(alt, name)
    vorher = cockpit.stand()
    cockpit.haupt, cockpit.kopie = neu_haupt, neu_kopie
    monkeypatch.setattr(cockpit.modul, "__file__", str(neu_kopie / "scripts" / "cockpit_umstellen.py"))
    capsys.readouterr()
    rc, text = tc._lauf(cockpit, capsys)
    assert rc == 0, text

    def bleibt(fehlt):
        cockpit.ereignisse.clear()
        rc, text = tc._lauf(cockpit, capsys, "--zurueck")
        assert rc != 0 and str(fehlt) in text, text
        assert cockpit.aendernde() == [] and cockpit.stand() == cockpit.neu(), text

    skript = alt_kopie / "scripts" / "cockpit_takt_start.py"
    skript.rename(skript.with_name("weg.py"))
    bleibt(skript)
    skript.with_name("weg.py").rename(skript)
    weg = alt_haupt.with_name("verschoben")
    alt_haupt.rename(weg)
    bleibt(alt_haupt)
    weg.rename(alt_haupt)
    rc, text = tc._lauf(cockpit, capsys, "--zurueck")
    assert rc == 0, text
    assert cockpit.stand() == vorher, text
