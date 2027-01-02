"""B2: ende ohne Wort; alle externen Effekte durch die vorhandene Fake-Naht ersetzt."""

# Rückverfolgung: test_b2_zu_an_ohne_wort_sauber_raeumt | Hauptplan §9 B2 (a), Beispiel 3 | „zu, `an`, ohne Wort, sauber“
# Rückverfolgung: test_b2_zu_an_ohne_wort_ohne_kern_raeumt_nicht | Ticket #4340 | „Scharf erst nach B1 (Kern-Einbau Löschungs-Tor); bis dahin nur Trockenlauf“
# Rückverfolgung: test_b2_zu_aus_ohne_wort_ohne_kern_raeumt_wie_bisher | Ticket #2678 Entscheidung 9 | „`ende` bei Tafel `abschluss=aus` ohne Einzelwort löschen darf“
# Rückverfolgung: test_b2_zu_an_ohne_wort_unbekannte_datei_bleibt | Hauptplan §9 B2 (b), Beispiel 9 | „lässt den Ordner stehen und löscht die Datei nicht“
# Rückverfolgung: test_b2_zu_ohne_wort_unbekannt_im_werkstueck_bleibt | Hauptplan §4 Tabelle | „im Steuer-Ordner **und** in jedem Werkstück“
# Rückverfolgung: test_b2_offen_ohne_wort_raeumt_nie | Hauptplan §9 B2 (c) | „`OPEN`-Ticket ohne Wort räumt nie“
# Rückverfolgung: test_ende_ohne_wort_liste_blockt_meldet_liste | Hauptplan §5.1 | „Form-Mangel oder fehlende Datei: es wird nichts geräumt (fail-closed), laut gemeldet.“
# Rückverfolgung: test_b2_kern_marke_lesen | Ticket #4340 | „Scharf erst nach B1“
# Rückverfolgung: test_gl39_n6_14_erkennung_ohne_status_im_ordner | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (14) | „Erkennung: `prunable` + Ordner da + `.git` fehlt + gitdir passt + CLOSED + gelandet + keine Sitzung“
# Rückverfolgung: test_gl39_n6_15_vorschau_ohne_schreiben | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (15) | „Vorschau meldet den Wortlaut, Aufrufprotokoll enthält **kein** Schreiben, `restore`, `rm`“
# Rückverfolgung: test_gl39_n6_16_ohne_wort_keine_datei | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (16) | „Wirklauf ohne Wort, Scharf-Gate aus → keine Datei geschrieben“
# Rückverfolgung: test_gl39_n6_17_wirklauf_pfadform_und_reihenfolge | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (17) | „`.git` genau eine Zeile, Pfadform relativ bei `useRelativePaths=true` und absolut sonst“
# Rückverfolgung: test_gl39_n6_18_nachpruefung_negativ_rueckbau | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (18) | „Nachprüfung negativ (`rev-parse` ≠ Ordner oder `status` ≠ 0) → Abbruch, `.git` wieder entfernt“
# Rückverfolgung: test_gl39_n6_20_ungesichert_mit_grund | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (20) | „nichts geschrieben, ‚ungesichert‘ mit Grund“
# Rückverfolgung: test_gl39_n6_21_echtes_git_wegwerf_repo | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (21) | „echter Git-Test im `tmp_path`“
# Rückverfolgung: test_gl39_n6_22_ordner_fehlt_benannter_abbruch | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (22) | „Ordner ganz weg (Registrierung da) → benannter Abbruch mit Handgriff-Hinweis“
# Rückverfolgung: test_gl39_n6_23_fernweg_reicht_durch | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (23) | „`fern_beenden_vor_ort` reicht das Urteil durch“
# Rückverfolgung: test_gl39_n6_24_wegwerf_beide_stellen | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (24) | „`wegwerf` (beide Stellen) behandelt das Urteil wie `REST_URTEIL`“
# Rückverfolgung: test_gl39_n6_25_main_erreicht_urteil | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (25) | „`main()`: Einzel-`ende`, `--pruefen` und `--alle-pruefen` erreichen das Urteil“
# Rückverfolgung: test_gl39_n6_26_beenden_weiche | BAUPLAN_SYS-PCLAST-01_GL-39.md, GL39-N6 Testliste Fall (26) | „`beenden()`-Weiche: Urteil geht in den Wirkpfad“

import json
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import orca_ticket as ot
from scripts.start_hilfe import verborgen_kwargs
import test_orca_ticket as alt
import test_orca_ticket_gl39_n6 as n6   # Beispiel-Tests N6 (schreibgeschuetzt): nur das Fake `FakeVerknuepfung` und Hilfen

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Nutzt die Fixture welt aus tests/test_orca_ticket.py (Fake-Naht), deren Modul Kindprozesse "
                         "startet; diese Datei selbst startet keine. Die Fixture auszulagern hiesse die fremde "
                         "Testdatei umbauen.",
    zustaendig="ticket-4340 / SYS-ENTRUEMPELN-01-B2",
)

welt = alt.welt


def _gate(monkeypatch, wert):
    # raising=False: Auf dem alten Stand fehlt die Schnittstelle noch; der Ablauf bleibt testbar.
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda *a, **k: wert, raising=False)


@pytest.mark.parametrize("stellung", ["an", "semi"])
@pytest.mark.parametrize("fall", ["fehlt", "unlesbar", "form", "o1-fehlt", "mechanik"])
def test_ohne_wort_liste_fehlt_raeumt_nicht(tmp_path, monkeypatch, stellung, fall):
    # Fehler: ohne lesbare Liste oder passenden O1 wird trotzdem freigegeben.
    _gate(monkeypatch, True)
    p = tmp_path / "liste.json"
    daten = json.loads(ot.RAEUM_LISTE_PFAD.read_text(encoding="utf-8"))
    if fall == "unlesbar":
        p.write_bytes(b"\xff")
    elif fall == "form":
        p.write_text("{}", encoding="utf-8")
    elif fall == "o1-fehlt":
        daten["orte"] = [e for e in daten["orte"] if e["id"] != "O1"]
        p.write_text(json.dumps(daten), encoding="utf-8")
    elif fall == "mechanik":
        next(e for e in daten["orte"] if e["id"] == "O1")["mechanik"] = "ps1-kindprozess"
        p.write_text(json.dumps(daten), encoding="utf-8")
    monkeypatch.setattr(ot, "RAEUM_LISTE_PFAD", p)
    assert not ot.loeschfreigabe(stellung, [], False, False, "CLOSED")


@pytest.mark.parametrize("stellung", ["an", "semi"])
def test_ohne_wort_o1_zaehlen_raeumt_nicht(tmp_path, monkeypatch, stellung):
    # Fehler: O1 auf zaehlen erteilt dennoch eine Loeschfreigabe.
    _gate(monkeypatch, True)
    daten = json.loads(ot.RAEUM_LISTE_PFAD.read_text(encoding="utf-8"))
    next(e for e in daten["orte"] if e["id"] == "O1")["stellung"] = "zaehlen"
    p = tmp_path / "liste.json"
    p.write_text(json.dumps(daten), encoding="utf-8")
    monkeypatch.setattr(ot, "RAEUM_LISTE_PFAD", p)
    assert not ot.loeschfreigabe(stellung, [], False, False, "CLOSED")


@pytest.mark.parametrize("stellung", ["an", "semi"])
def test_ohne_wort_liste_und_kern_raeumt(tmp_path, monkeypatch, stellung):
    # Fehler: eine gueltige raeumen-Liste blockiert trotz Kern die Freigabe.
    _gate(monkeypatch, True)
    p = tmp_path / "liste.json"
    p.write_bytes(ot.RAEUM_LISTE_PFAD.read_bytes())
    monkeypatch.setattr(ot, "RAEUM_LISTE_PFAD", p)
    # V7-Begruendung (#6418 Runde 4, Punkt 2): `semi` raeumt ohne Hans' Wort nie, auch nicht geschlossene Tickets.
    assert ot.loeschfreigabe(stellung, [], False, False, "CLOSED") is (stellung == "an")


def _kein_rm(welt):
    assert not any(e[:3] == ("orca", "worktree", "rm") for e in welt.effects)
    assert not any(e[0] == "fremd-git" and "remove" in e for e in welt.effects)


@pytest.mark.parametrize("stellung", ["an", "semi"])
def test_ende_ohne_wort_liste_blockt_meldet_liste(welt, monkeypatch, tmp_path, stellung):
    # Fehler: Kern steht, Liste fehlt; Begruendung sagt faelschlich "wartet auf Kern-Einbau".
    welt.state, welt.st = "CLOSED", stellung
    _gate(monkeypatch, True)
    monkeypatch.setattr(ot, "RAEUM_LISTE_PFAD", tmp_path / "fehlt.json")
    ot.main(["ende", "--ticket", "2118"], naht=welt)
    kommentare = [e for e in welt.effects if e[:3] == ("gh", "issue", "comment")]
    text = " ".join(str(x) for e in kommentare for x in e)
    # V7-Begruendung (#6418 Runde 4, Punkt 2): `semi` raeumt ohne Hans' Wort nie, auch nicht geschlossene Tickets.
    erwartet = "Raeum-Liste fehlt/unlesbar" if stellung == "an" else "semi: Loeschen braucht --hans-wort"
    assert erwartet in text and "Kern-Einbau" not in text
    assert welt.target.is_dir()
    _kein_rm(welt)


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
def test_b2_zu_an_ohne_wort_sauber_raeumt(welt, monkeypatch, stellung):
    # Fehler: Wort-Pflicht blockt bereits geschlossene Tickets.
    welt.state, welt.st = "CLOSED", stellung
    _gate(monkeypatch, True)
    assert ot.main(["ende", "--ticket", "2118"], naht=welt) == 0
    # V7-Begruendung (#6418 Runde 4, Punkt 2): `semi` raeumt ohne Hans' Wort nie, auch nicht geschlossene Tickets.
    raeumt = stellung != "semi"
    assert welt.state == "CLOSED" and welt.target.is_dir() is not raeumt
    assert any(e[:3] == ("orca", "worktree", "rm") for e in welt.effects) is raeumt
    assert not any(e[:3] == ("gh", "issue", "close") for e in welt.effects)


@pytest.mark.parametrize("stellung", ["an", "semi"])
def test_b2_zu_an_ohne_wort_ohne_kern_raeumt_nicht(welt, monkeypatch, capsys, stellung):
    # Fehler: Loeschen vor dem Kern-Einbau B1.
    welt.state, welt.st = "CLOSED", stellung
    _gate(monkeypatch, False)
    ot.main(["ende", "--ticket", "2118"], naht=welt)
    ausgabe = capsys.readouterr()
    # V7-Begruendung (#6418 Runde 4, Punkt 2): `semi` raeumt ohne Hans' Wort nie, auch nicht geschlossene Tickets.
    erwartet = "Kern-Einbau" if stellung == "an" else "semi: Loeschen braucht --hans-wort"
    assert erwartet in ausgabe.out + ausgabe.err
    assert welt.state == "CLOSED" and welt.target.is_dir()
    _kein_rm(welt)


def test_b2_zu_aus_ohne_wort_ohne_kern_raeumt_wie_bisher(welt, monkeypatch):
    # Fehler: Das neue Kern-Gate blockiert den bestehenden aus-Weg.
    welt.state, welt.st = "CLOSED", "aus"
    datei = welt.target / "Auftrag.md"
    datei.write_bytes(b"bekannt")
    welt.ignored = [datei.name]
    _gate(monkeypatch, False)
    orca = welt.orca

    def orca_mit_bekannter_datei(*args):
        if args[:2] == ("worktree", "rm"):
            datei.unlink()  # Nur die selbst angelegte Datei unter tmp_path.
        return orca(*args)

    monkeypatch.setattr(welt, "orca", orca_mit_bekannter_datei)
    assert ot.main(["ende", "--ticket", "2118"], naht=welt) == 0
    assert welt.state == "CLOSED" and not welt.target.is_dir() and not datei.exists()
    assert any(e[:3] == ("orca", "worktree", "rm") for e in welt.effects)
    assert not any(e[:3] == ("gh", "issue", "close") for e in welt.effects)


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
def test_b2_zu_an_ohne_wort_unbekannte_datei_bleibt(welt, monkeypatch, stellung):
    # Fehler: S4 fehlt bei Stellung an; Ordner samt Datei wird geloescht.
    welt.state, welt.st = "CLOSED", stellung
    datei = welt.target / "bild.png"
    datei.write_bytes(b"bild")
    welt.ignored = [datei.name]
    _gate(monkeypatch, True)
    assert ot.main(["ende", "--ticket", "2118"], naht=welt) == 0
    assert welt.state == "CLOSED" and welt.target.is_dir() and datei.read_bytes() == b"bild"
    _kein_rm(welt)
    kommentar = next(e[-1] for e in welt.effects if e[:3] == ("gh", "issue", "comment"))
    assert "Ticket zu, Ordner noch da" in kommentar and "bild.png" in kommentar


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
def test_b2_zu_ohne_wort_unbekannt_im_werkstueck_bleibt(tmp_path, monkeypatch, stellung):
    # Fehler: S4 wird nur im Steuer-Ordner, nicht im Werkstueck angewandt.
    welt = alt.FakeFremdEnde(tmp_path, monkeypatch)
    welt.state, welt.st = "CLOSED", stellung
    datei = welt.werk / "unbekannt.bin"
    datei.write_bytes(b"Arbeit")
    welt.w_ignored = [datei.name]
    _gate(monkeypatch, True)
    assert ot.main(["ende", "--ticket", "2118"], naht=welt) == 0
    assert welt.state == "CLOSED" and welt.target.is_dir() and welt.werk.is_dir()
    assert datei.read_bytes() == b"Arbeit"
    _kein_rm(welt)
    kommentar = next(e[-1] for e in welt.effects if e[:3] == ("gh", "issue", "comment"))
    assert "Ticket zu, Ordner noch da" in kommentar and "unbekannt.bin" in kommentar


def test_b2_offen_ohne_wort_raeumt_nie(welt, monkeypatch, capsys):
    # Fehler: ein offenes Ticket wird ohne Wort geschlossen oder geraeumt.
    _gate(monkeypatch, True)
    assert ot.main(["ende", "--ticket", "2118"], naht=welt) == 1
    assert "Schließen braucht Hans' Wort" in capsys.readouterr().err
    assert welt.state == "OPEN" and welt.target.is_dir() and welt.effects == []
    _kein_rm(welt)


def test_b2_kern_marke_lesen(tmp_path):
    # Fehler: falsche Zeile gelesen oder fehlende Datei nicht fail-closed.
    datei = tmp_path / "AGENTS.md"
    datei.write_text("- (2) nicht rückholbarer Wirkung — regel_raeum_orte\n", encoding="utf-8")
    assert ot.kern_raeum_orte_eingebaut(datei) is True
    datei.write_text("- (2) nicht rückholbarer Wirkung — andere Regel\n", encoding="utf-8")
    assert ot.kern_raeum_orte_eingebaut(datei) is False
    datei.write_text("- (2) nicht rückholbarer Wirkung — andere Regel\nregel_raeum_orte\n", encoding="utf-8")
    assert ot.kern_raeum_orte_eingebaut(datei) is False
    assert ot.kern_raeum_orte_eingebaut(tmp_path / "fehlt.md") is False


# ---------------------------------------------------------------------------------------------
# GL-39 (#4343) N2/N4: Rest-Zustand (Ticket zu, gelandet, registriert, nur ` D` + bekannte `??`).
# Fakes fangen Logik, Reihenfolge und Meldungen; sie fangen nicht das echte Windows-Sperrverhalten
# und nicht Orcas internen Stopp.
# ---------------------------------------------------------------------------------------------

RM = ("orca", "worktree", "rm")


def _restore_call(c):
    # Aufruf (welt.calls) `git --literal-pathspecs restore ...` bzw. Wirkung (welt.effects) `("git", "restore", *pfade)`.
    return c[0] == "git" and "restore" in c[:3]


def _restore_effekt(e):
    return e[:2] == ("git", "restore")


def _rest(welt, monkeypatch, *, gate=True, stellung="an", n=3, extra=""):
    welt.state, welt.st = "CLOSED", stellung
    welt.status = "".join(f" D datei{i}.py\n" for i in range(n)) + extra
    _gate(monkeypatch, gate)


def _angefasst(welt):
    return [e for e in welt.effects if e[:3] == RM or _restore_effekt(e)]


@pytest.mark.parametrize("fehler", [False, True])
def test_t7_135_136_rest_protokoll(tmp_path, monkeypatch, fehler):
    """Teil 3; naechster GL39-Rest: echte Kopie unmittelbar vor rmtree.
    Grenze: Git/Sitzungen/Halter an Naht gefaelscht; echte Temp-Dateien, kein Windows-Sperrtest."""
    naht = alt.Fake(tmp_path, monkeypatch)
    haupt = tmp_path / "_haupt"
    haupt.mkdir()
    name = "einordnung_waechter_protokoll.jsonl"
    protokolle = alt._b77_protokolle(
        tmp_path, monkeypatch, [(naht.target, "werkstueck")], fehler=fehler)
    gesehen = protokolle.gesehen
    z = ot.Ziel(naht.target, naht.zweig)
    w = ot.Werkstueck(z, haupt, None, rest=True)
    w.ignoriert = ot._ignorierte_liste(naht, naht.target, name)

    def git(*args, **kw):
        if args[:2] == ("branch", "--list"):
            out = naht.zweig
        elif args[0] == "rev-parse":
            out = str(haupt / ".git")
        elif args[:3] == ("ls-files", "--others", "--ignored"):
            out = name + "\0"
        else:
            out = ""
        return SimpleNamespace(stdout=out, stderr="", returncode=0)

    monkeypatch.setattr(naht, "git", git)
    echt = shutil.rmtree

    def rmtree(p, **kw):
        if str(p) == ot.langpfad(naht.target):
            alt._b77_vor_rm(protokolle, naht.target)
        return echt(p, **kw)

    monkeypatch.setattr(shutil, "rmtree", rmtree)
    if fehler:
        with pytest.raises(ot.Abbruch, match="Sicherung absichtlich gesperrt"):
            ot.rest_ordner_loeschen(naht, w, lokaler_beleg=True)
        assert (naht.target / name).is_file() and not gesehen
    else:
        ot.rest_ordner_loeschen(naht, w, lokaler_beleg=True)
        assert gesehen == [(naht.target, "werkstueck")] and not naht.target.exists()
        assert haupt.is_dir() and not (haupt / name).exists()


def test_gl39_rest_wirklauf_restore_dann_rm(welt, monkeypatch, capsys):
    # Faengt: ein neues `ende` laesst den Rest-Ordner als "ungesichert" stehen. Reihenfolge: Halter-Lesung,
    # dann restore, dann der bestehende Weg bis rm.
    _rest(welt, monkeypatch, extra="?? __pycache__/\n")
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=welt) == 0
    assert not welt.target.is_dir() and not welt.branch and not welt.entry
    angefasst = _angefasst(welt)
    assert [_restore_effekt(e) for e in angefasst] == [True, False] and angefasst[1][:3] == RM   # restore vor rm
    assert angefasst[0][2:] == ("datei0.py", "datei1.py", "datei2.py")                          # nur die ` D`-Pfade
    art = ["halter" if c[0] == "halter" else "restore" if _restore_call(c) else "rm"
           for c in welt.calls if c[0] == "halter" or _restore_call(c) or c[:3] == RM]
    assert art.index("halter") < art.index("restore") < art.index("rm")
    assert not any(e[:3] == ("gh", "issue", "close") for e in welt.effects)   # Ticket war schon zu


def test_gl39_vorschau_schreibt_nichts(welt, monkeypatch, capsys):
    # Faengt: die Vorschau (`--pruefen`, `--alle-pruefen`) stellt wieder her oder loescht, oder meldet den Rest
    # nur als "ungesichert".
    _rest(welt, monkeypatch)
    assert ot.main(["ende", "--ticket", "2118", "--pruefen"], naht=welt) == 0
    assert "Rest-Zustand erkannt, Wiederherstellung von 3 Dateien beim Wirklauf" in capsys.readouterr().out
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    ausgabe = capsys.readouterr().out
    assert "Rest-Zustand erkannt, Wiederherstellung von 3 Dateien beim Wirklauf" in ausgabe
    assert "--tickets 2118" in ausgabe
    assert welt.effects == [] and welt.target.is_dir()
    assert not any(_restore_call(c) or c[:3] == RM for c in welt.calls)


@pytest.mark.parametrize("zeile", [
    "M  a.py", " M a.py", "MM a.py", "AM a.py", "A  a.py", "D  a.py", " T a.py", "R  a.py -> b.py",
    "?? unbekannt.bin", "?? __pycache__/x.pyc", "ign"],
    ids=["M_", "_M", "MM", "AM", "A_", "D_gestaged", "_T", "R_", "unbekanntes_??", "??_im_zweig", "unbekannt_ignoriert"])
def test_gl39_status_matrix_ungesichert(welt, monkeypatch, capsys, zeile):
    # Faengt: jeder andere Status-Eintrag als ` D` / bekanntes, im Zweig fehlendes `??` gilt als Rest.
    # A1: eine unbekannte ignorierte Datei (in `git status` unsichtbar) verhindert die Rest-Erkennung.
    _rest(welt, monkeypatch)
    if zeile == "ign":
        datei = welt.target / "bild.png"
        datei.write_bytes(b"bild")
        welt.ignored = [datei.name]
    else:
        welt.status += zeile + "\n"
        welt.im_zweig = {"__pycache__/x.pyc"}
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=welt) == 1
    ausgabe = capsys.readouterr()
    assert "ungesichert" in ausgabe.out + ausgabe.err
    assert welt.effects == [] and welt.target.is_dir() and not any(_restore_call(c) for c in welt.calls)


@pytest.mark.parametrize("stellung", ["an", "semi"])
def test_gl39_gate_closed_ohne_wort_nichts(welt, monkeypatch, capsys, stellung):
    # Faengt: restore/rm ohne Hans' Wort bei CLOSED und Scharf-Gate aus.
    _rest(welt, monkeypatch, gate=False, stellung=stellung)
    assert ot.main(["ende", "--ticket", "2118"], naht=welt) == 0
    assert welt.effects == [] and welt.target.is_dir() and not any(_restore_call(c) for c in welt.calls)


def test_gl39_halter_im_rest_nichts_getan(welt, monkeypatch, capsys):
    # Faengt: Rest-Wiederherstellung trotz Halter; ohne Halter-Nennung (PID und Name) bleibt Hans blind.
    # Zweiter Teil: Messfehler -> "Halter nicht bestimmbar", ebenfalls nichts geaendert.
    _rest(welt, monkeypatch)
    welt.halter = SimpleNamespace(treffer=[(4711, "python.exe")], fehler=[], nicht_lesbar=0, nicht_lesbar_eigen=0, dateien=3)
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=welt) == 1
    ausgabe = capsys.readouterr()
    assert "PID 4711 python.exe" in ausgabe.out + ausgabe.err
    assert welt.effects == [] and not any(_restore_call(c) for c in welt.calls)
    welt.halter = SimpleNamespace(treffer=[], fehler=["Restart Manager rc=5"], nicht_lesbar=0, nicht_lesbar_eigen=0, dateien=3)
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=welt) == 1
    ausgabe = capsys.readouterr()
    assert "Halter nicht bestimmbar" in ausgabe.out + ausgabe.err
    assert welt.effects == [] and not any(_restore_call(c) for c in welt.calls) and welt.target.is_dir()


def test_gl39_fernweg_reicht_rest_durch(welt, monkeypatch):
    # Faengt: `fern_beenden_vor_ort` kennt das Rest-Urteil nicht (Vorschau meldet "ungesichert", Wirklauf bricht ab).
    _rest(welt, monkeypatch)
    text = ot.fern_beenden_vor_ort(welt, "2118", "", True, "hans-mini")
    assert "Rest-Zustand erkannt, Wiederherstellung von 3 Dateien beim Wirklauf" in text
    assert welt.effects == []
    ergebnis = ot.fern_beenden_vor_ort(welt, "2118", "ja", False, "hans-mini")
    assert "Ordner weg" in ergebnis and not welt.target.is_dir()
    assert _restore_effekt(_angefasst(welt)[0]) and any(e[:3] == RM for e in welt.effects)


def test_gl39_rest_fremdwerkstueck_1831_nie_sammel(welt, monkeypatch, capsys):
    # Faengt: Rest-Urteil umgeht die 1831-Regel ("nie Sammel-Raeumung"); Sammel-Lauf stellt wieder her und raeumt.
    _rest(welt, monkeypatch)
    welt.ziele = [(welt.target, "ticket/1831-fremd")]
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "1831"], naht=welt) == 0
    assert "Fremd-Werkstueck" in capsys.readouterr().out
    assert welt.effects == [] and welt.target.is_dir()
    ziel = ot.worktrees(welt)[0]
    assert ot.pruefen(welt, ziel, "", True).urteil == "Fremd-Werkstueck"


@pytest.mark.parametrize("gate,wort,geraeumt", [(False, "", False), (True, "", True), (False, "frei", True)],
                         ids=["ohne_wort_gate_aus", "ohne_wort_gate_an", "mit_wort_gate_aus"])
def test_gl39_sammel_und_schleife_rest(welt, monkeypatch, capsys, gate, wort, geraeumt):
    # Faengt: Sammel-Lauf (sammel=True, Aufruf wie `wegwerf`) und `ende`-Schleife erkennen den Rest nicht oder
    # raeumen ihn ohne Hans' Wort bei Scharf-Gate aus.
    _rest(welt, monkeypatch, gate=gate)
    ziel = ot.worktrees(welt)[0]
    b = ot.pruefen(welt, ziel, wort, False, sammel=True)
    assert b.urteil == ot.REST_URTEIL
    ot.beenden(welt, b, wort, sammel=True)
    assert (any(_restore_effekt(e) for e in _angefasst(welt)[:1]) and not welt.target.is_dir()) == geraeumt
    if not geraeumt:
        assert welt.effects == [] and welt.target.is_dir()


def test_gl39_vorschau_sitzungsliste_unlesbar(welt, monkeypatch, capsys):
    # Faengt: ohne lesbare Sitzungs-/Terminal-Liste wird der Rest trotzdem als solcher gemeldet (nicht fail-closed).
    _rest(welt, monkeypatch)
    welt.sitzungen_folge[ot.norm(welt.target)] = [ot.Abbruch("Orca-Liste kaputt")]
    assert ot.main(["ende", "--ticket", "2118", "--pruefen"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "ungesichert" in out and "Sitzungs-Lesung" in out and "Orca-Liste kaputt" in out
    assert "Rest-Zustand erkannt" not in out and welt.effects == []


# --- GL-39 Runde 2, E2: Terminal-Lesung im Lesepfad (fail-closed) ------------------------------------------
def test_gl39_terminal_lebend_oder_unlesbar_kein_rest(welt, monkeypatch, capsys):
    # Faengt (rot auf Runde 1): die Rest-Erkennung las nur Agent-Sitzungen; ein lebendes Terminal oder eine
    # nicht lesbare Terminal-Liste liess `rest-zustand` trotzdem zu.
    _rest(welt, monkeypatch)
    ziel = ot.worktrees(welt)[0]
    schluessel = ot.norm(welt.target)
    welt.terminale[schluessel] = [{"handle": "t1", "connected": True, "orphaned": False}]
    b = ot.pruefen(welt, ziel, "ja", True)
    assert b.urteil == "ungesichert" and "Terminal" in b.unsauber
    welt.terminale[schluessel] = ot.Abbruch("terminal list kaputt")
    b = ot.pruefen(welt, ziel, "ja", True)
    assert b.urteil == "ungesichert" and "Terminal-Lesung nicht moeglich" in b.unsauber
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=welt) == 1
    assert welt.effects == [] and welt.target.is_dir()
    welt.terminale[schluessel] = []
    assert ot.pruefen(welt, ziel, "ja", True).urteil == ot.REST_URTEIL


def test_gl39_naht_ohne_terminal_lesung_kein_rest(welt, monkeypatch):
    # Faengt: eine Naht ganz ohne Terminal-Lesefunktion lieferte `rest-zustand`.
    _rest(welt, monkeypatch)

    class OhneTerminal:
        def __getattr__(self, name):
            if name == "terminale_im":
                raise AttributeError(name)
            return getattr(welt, name)

    b = ot.pruefen(OhneTerminal(), ot.worktrees(welt)[0], "ja", True)
    assert b.urteil == "ungesichert" and "Terminal-Lesung" in b.unsauber


def test_gl39_terminale_im_form_fail_closed():
    # Echte Naht-Methode gegen eine Orca-Antwort-Attrappe: unlesbare Form / gekuerzte Liste -> Abbruch.
    def naht(antwort):
        return SimpleNamespace(orca=lambda *a: antwort)
    lesen = ot.Naht.terminale_im
    assert lesen(naht({"terminals": [{"handle": "a", "connected": True, "orphaned": False}]}), "x")
    assert lesen(naht({"terminals": [{"handle": "a", "connected": False, "orphaned": True}]}), "x") == []
    for schlecht in ({"terminals": "x"}, {"terminals": [], "truncated": True}, {"terminals": [1]}, [], None):
        with pytest.raises(ot.Abbruch):
            lesen(naht(schlecht), "x")


# Rückverfolgung: test_gl39_terminal_antwort_unvollstaendig_kein_rest | Audit R5 gpt-6.1-sol, scripts/orca_ticket.py:767–773 | „Eine Antwort mit ausgelassenem Host ohne lokalen Beleg ergibt tatsächlich `rest-zustand` statt „ungesichert““
def test_gl39_terminal_antwort_unvollstaendig_kein_rest():
    # Faengt (rot auf altem Stand): Terminal-Antwort mit nicht leerem hostScope.omittedHostIds oder
    # unlesbarem truncated/hostScope wurde als leere Terminal-Liste akzeptiert -> Rest-Freigabe.
    # Faengt nicht: echtes Orca-Verhalten.
    def naht(antwort):
        return SimpleNamespace(orca=lambda *a: antwort)
    lesen = ot.Naht.terminale_im
    assert lesen(naht({"terminals": [], "truncated": False, "hostScope": {"omittedHostIds": []}}), "x") == []
    for schlecht in ({"terminals": [], "hostScope": {"omittedHostIds": ["x"]}},
                     {"terminals": [], "truncated": False, "hostScope": {"omittedHostIds": ["x"]}},
                     {"terminals": [], "truncated": True, "hostScope": {"omittedHostIds": []}},
                     {"terminals": [], "truncated": "nein"},
                     {"terminals": [], "truncated": False, "hostScope": "x"},
                     {"terminals": [], "truncated": False, "hostScope": {"omittedHostIds": "x"}}):
        with pytest.raises(ot.Abbruch):
            lesen(naht(schlecht), "x")
    # Begruendung (Audit R6, kein Abschwaechen): diese Attrappe antwortet auch auf `worktree list`
    # mit derselben Terminal-Antwort, es gibt also keinen lokalen Beleg -> weiter Abbruch.
    # Der Fall MIT lokalem Beleg steht in test_gl39_terminal_ausgelassene_hosts_mit_lokalem_beleg.


# Rückverfolgung: test_gl39_terminal_ausgelassene_hosts_mit_lokalem_beleg | Audit R6 deepseek-v4.1-flash, scripts/orca_ticket.py:776-777 | „Der Plan (Z. 137) verlangt fail-closed nur bei „ausgelassenem Host ohne lokalen Beleg““
def test_gl39_terminal_ausgelassene_hosts_mit_lokalem_beleg(tmp_path):
    # Faengt (rot auf altem Stand): ausgelassene Fremd-Hosts brachen `terminale_im` immer ab, auch mit
    # lokalem Beleg (`lokal_belegt`) -> Rest-Raeumung griff nie. Ohne Beleg bleibt es ein Abbruch.
    # Faengt nicht: echtes Orca-Verhalten.
    term = {"terminals": [{"handle": "a", "connected": True, "orphaned": False}], "truncated": False,
            "hostScope": {"omittedHostIds": ["fremd1", "fremd2"]}}

    def naht(worktrees):
        def orca(*a):
            return term if a[0] == "terminal" else worktrees
        return SimpleNamespace(orca=orca)
    lesen = ot.Naht.terminale_im
    beleg = {"truncated": False, "worktrees": [{"id": "w1", "path": str(tmp_path), "hostId": "local"}]}
    assert [t["handle"] for t in lesen(naht(beleg), tmp_path)] == ["a"]
    for ohne in ({"truncated": False, "worktrees": []},
                 {"truncated": True, "worktrees": beleg["worktrees"]},
                 {"truncated": False, "worktrees": [{"id": "w1", "path": str(tmp_path), "hostId": "fremd1"}]}):
        with pytest.raises(ot.Abbruch):
            lesen(naht(ohne), tmp_path)


# --- GL-39 Runde 3: E3 (frische Lesung + gezielter Restore) und E4 (Ursache im Fernweg) ------------------------
# Rückverfolgung: test_gl39_terminal_lebend_oder_unlesbar_kein_rest | Router-Urteil Runde 1 E2 | „lebendes Terminal im Ordner → kein Rest-Zustand“
# Rückverfolgung: test_gl39_naht_ohne_terminal_lesung_kein_rest | Router-Urteil Runde 1 E2 | „Naht ohne Terminal-Lesung bzw. mit Lesefehler liefert nicht `rest-zustand`“
# Rückverfolgung: test_gl39_terminale_im_form_fail_closed | Router-Urteil Runde 1 E2 | „nicht lesbar → kein Rest-Zustand, „ungesichert“ mit Grund“
# Rückverfolgung: test_gl39_restore_nach_aenderung_im_fenster_nichts_ueberschrieben | Router-Urteil Runde 2 E3 | „unmittelbar vor dem Restore `git status --porcelain` frisch lesen“
# Rückverfolgung: test_gl39_restore_nur_frische_d_pfade | Router-Urteil Runde 2 E3 | „nicht pauschal `-- .` wiederherstellen, sondern nur die frisch gelesenen ` D`-Pfade“
# Rückverfolgung: test_gl39_fernweg_nennt_ursache | Router-Urteil Runde 2 E4 | „muss in Vorschau und ablehnendem Wirkpfad die Ursache aus `b.unsauber` mit ausgeben“
def test_gl39_restore_nach_aenderung_im_fenster_nichts_ueberschrieben(welt, monkeypatch, capsys):
    # Faengt (rot auf Runde-2-Stand): zwischen Rest-Erkennung (`pruefen`, mit Halter-Messung) und Restore taucht
    # ` M` auf; der pauschale `restore -- .` ueberschrieb die Aenderung. Jetzt: frische Lesung, kein Restore.
    _rest(welt, monkeypatch)
    ziel = ot.worktrees(welt)[0]
    messen = welt.halter_messen

    def messen_und_aendern(pfad):
        erg = messen(pfad)
        welt.status += " M datei0.py\n"       # Aenderung nach der Erkennung, vor dem Restore
        return erg

    monkeypatch.setattr(welt, "halter_messen", messen_und_aendern)
    b = ot.pruefen(welt, ziel, "ja", False)
    assert b.urteil == ot.REST_URTEIL
    with pytest.raises(ot.Abbruch) as exc:
        ot.beenden(welt, b, "ja")
    assert "ungesichert" in str(exc.value)
    assert welt.effects == [] and welt.target.is_dir() and not any(_restore_call(c) for c in welt.calls)


def test_gl39_restore_nur_frische_d_pfade(welt, monkeypatch):
    # Faengt: Restore ueber den gesamten Ordner (`.`) statt der frisch gelesenen ` D`-Pfade (auch mit Sonderzeichen).
    _rest(welt, monkeypatch, n=0, extra=' D mit "anfuehrung".py\n D ordner/a b.py\n?? __pycache__/\n')
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=welt) == 0
    erster = _angefasst(welt)[0]
    assert _restore_effekt(erster) and erster[2:] == ('mit "anfuehrung".py', "ordner/a b.py")


def test_gl39_fernweg_nennt_ursache(welt, monkeypatch):
    # Faengt (rot auf Runde-2-Stand): `fern_beenden_vor_ort` gab nur "ungesichert" aus; die Ursache aus `b.unsauber`
    # (hier: Halter nicht bestimmbar) ging in Vorschau und ablehnendem Wirkpfad verloren.
    _rest(welt, monkeypatch)
    welt.halter = SimpleNamespace(treffer=[], fehler=["Restart Manager rc=5"], nicht_lesbar=0, nicht_lesbar_eigen=0, dateien=3)
    text = ot.fern_beenden_vor_ort(welt, "2118", "", True, "hans-mini")
    assert "ungesichert" in text and "Halter nicht bestimmbar (Restart Manager rc=5)" in text
    with pytest.raises(ot.Abbruch) as exc:
        ot.fern_beenden_vor_ort(welt, "2118", "ja", False, "hans-mini")
    assert "ungesichert" in str(exc.value) and "Halter nicht bestimmbar (Restart Manager rc=5)" in str(exc.value)
    assert welt.effects == []


def test_gl39_rest_meldung_nennt_ungepruefte_fremde_prozesse(welt, monkeypatch, capsys):
    # Faengt: das Rest-Urteil verliert den Zusatz "n Prozesse anderer Benutzer nur ueber Restart Manager
    # geprueft" (Vorschau und Wirkpfad). Faengt nicht: ob der Restart Manager fremde Prozesse wirklich sieht.
    zusatz = "1 Prozesse anderer Benutzer nur ueber Restart Manager geprueft"
    _rest(welt, monkeypatch)
    welt.halter = SimpleNamespace(treffer=[], fehler=[], nicht_lesbar=1, nicht_lesbar_eigen=0, dateien=3)
    assert ot.main(["ende", "--ticket", "2118", "--pruefen"], naht=welt) == 0
    ausgabe = capsys.readouterr().out
    assert "Rest-Zustand erkannt, Wiederherstellung von 3 Dateien beim Wirklauf" in ausgabe and zusatz in ausgabe
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=welt) == 0
    ausgabe = capsys.readouterr()
    assert zusatz in ausgabe.out + ausgabe.err
    assert not welt.target.is_dir()


def _wegwerf_vorbereiten(welt, monkeypatch, tmp_path, stellung):
    # `wegwerf` auf der Einzel-Ticket-Fake-Naht: O1-Wurzel = Eltern-Ordner des Ticket-Ordners; gh-Vorfilter liefert #2118.
    echt = ot.raeum_liste_lesen
    p = tmp_path / "raeum_orte_gl39.json"
    o1 = {"id": "O1", "laufwerk": "D:", "wurzel": str(welt.target.parent), "einheit": "worktree",
          "mechanik": "orca-worktree-rm", "alter_tage": None, "schutz": ["S1"], "nie": ["_gesichert"],
          "quelle": "Wert · Quelle · Konsequenz", "stellung": stellung,
          "go": "https://x/1" if stellung == "raeumen" else None}
    p.write_text(json.dumps({"version": 1, "orte": [o1]}), encoding="utf-8")
    monkeypatch.setattr(ot, "raeum_liste_lesen", lambda *a, **k: echt(p), raising=False)
    fake_gh = welt.gh

    def gh(*args):
        if args[:2] == ("issue", "list"):
            return json.dumps([{"number": 2118}])
        return fake_gh(*args)
    monkeypatch.setattr(welt, "gh", gh)


def test_gl39_wegwerf_raeumt_rest_ordner_ueber_beenden(welt, monkeypatch, capsys, tmp_path):
    # Faengt: `wegwerf` laesst das Rest-Urteil nicht zur frischen wirkenden Pruefung und zu `beenden` durch und
    # legt den Rest-Ordner als "sonstig" ab. Faengt nicht: echtes Orca-Loeschen (Fake-Naht).
    _rest(welt, monkeypatch, extra="?? __pycache__/\n")
    _wegwerf_vorbereiten(welt, monkeypatch, tmp_path, "raeumen")
    assert ot.main(["wegwerf", "--ausfuehren"], naht=welt) == 0
    angefasst = _angefasst(welt)
    assert [_restore_effekt(e) for e in angefasst] == [True, False] and angefasst[1][:3] == RM
    assert not welt.target.is_dir()
    capsys.readouterr()


def test_gl39_wegwerf_rest_nicht_scharf_eigener_grund(welt, monkeypatch, capsys, tmp_path):
    # Faengt: Rest-Kandidat im nicht scharfen Lauf wird angefasst oder als "sonstig" statt "rest" gemeldet.
    _rest(welt, monkeypatch)
    _wegwerf_vorbereiten(welt, monkeypatch, tmp_path, "zaehlen")
    assert ot.main(["wegwerf", "--ausfuehren", "--json"], naht=welt) == 0
    teil = json.loads(capsys.readouterr().out)
    assert _angefasst(welt) == [] and welt.target.is_dir()
    assert [e["grund"] for e in teil["uebersprungen"] if e["nr"] == 2118] == ["rest"]


# --- GL-39 N6 (#4343): Rest-Ordner mit fehlender `.git`-Verknuepfung (Faelle 14 bis 26; Fall 19 = die bestehenden
# GL39-/N2-Tests oben bleiben gruen). Fake `FakeVerknuepfung` aus den Beispiel-Tests; es bildet Git nicht nach:
# es faengt Aufruf-Reihenfolge, Meldungstext und "kein repair/prune"; die echte Pfadform belegt nur Fall 21.
# ---------------------------------------------------------------------------------------------------------------
WORT_VORSCHAU = n6.WORT_VORSCHAU
WORT_OHNE_FREIGABE = n6.WORT_OHNE_FREIGABE
WORT_ORDNER_FEHLT = n6.WORT_ORDNER_FEHLT


@pytest.fixture
def vwelt(tmp_path, monkeypatch):
    return n6.FakeVerknuepfung(tmp_path, monkeypatch)


def _nichts_angefasst(vwelt):
    return (vwelt.effects == [] and not any(_restore_call(c) or c[:3] == RM for c in vwelt.calls)
            and n6._kein_repair_prune(vwelt))


def test_gl39_n6_14_erkennung_ohne_status_im_ordner(vwelt, monkeypatch):
    # Faengt: `pruefen` liest `git status` im Ordner ohne `.git` und stirbt mit Exit 128, statt die fehlende
    # Verknuepfung zu erkennen (prunable + Ordner da + `.git` fehlt + gitdir passt + CLOSED + gelandet + frei).
    n6._rest_ohne_git(vwelt, monkeypatch)
    ziel = ot.worktrees(vwelt)[0]
    assert ziel.prunable
    b = ot.pruefen(vwelt, ziel, "ja", True)
    assert b.urteil == ot.VERKNUEPFUNG_URTEIL
    assert b.verknuepfung.resolve() == vwelt.registrierung.resolve()
    assert vwelt.target not in vwelt.status_cwd
    assert WORT_VORSCHAU in ot.urteil_text(b)
    assert _nichts_angefasst(vwelt) and not (vwelt.target / ".git").exists()
    # Absicherung: ist die `.git`-Datei da (kein prunable), gilt der bestehende Weg.
    (vwelt.target / ".git").write_text("gitdir: egal\n", encoding="utf-8")
    ziel = ot.worktrees(vwelt)[0]
    assert not ziel.prunable
    assert ot.pruefen(vwelt, ziel, "ja", True).urteil == ot.REST_URTEIL


def test_gl39_n6_15_vorschau_ohne_schreiben(vwelt, monkeypatch, capsys):
    # Faengt: die Vorschau (`--pruefen`, `--alle-pruefen`) bricht mit Exit 128 ab oder schreibt/stellt her/loescht.
    n6._rest_ohne_git(vwelt, monkeypatch)
    assert ot.main(["ende", "--ticket", "2118", "--pruefen"], naht=vwelt) == 0
    assert WORT_VORSCHAU in capsys.readouterr().out
    assert ot.main(["ende", "--alle-pruefen"], naht=vwelt) == 0
    ausgabe = capsys.readouterr().out
    assert WORT_VORSCHAU in ausgabe and "--tickets 2118" in ausgabe
    assert _nichts_angefasst(vwelt) and vwelt.target.is_dir() and not (vwelt.target / ".git").exists()


def test_gl39_n6_16_ohne_wort_keine_datei(vwelt, monkeypatch, capsys):
    # Absicherung (gruen auch auf dem alten Stand): Wirklauf ohne Wort und ohne Scharf-Gate schreibt keine Datei.
    n6._rest_ohne_git(vwelt, monkeypatch, gate=False)
    ot.main(["ende", "--ticket", "2118"], naht=vwelt)
    ausgabe = capsys.readouterr()
    assert WORT_OHNE_FREIGABE in ausgabe.out + ausgabe.err
    assert not (vwelt.target / ".git").exists() and _nichts_angefasst(vwelt)


@pytest.mark.parametrize("relativ", [True, False], ids=["useRelativePaths_true", "useRelativePaths_aus"])
def test_gl39_n6_17_wirklauf_pfadform_und_reihenfolge(vwelt, monkeypatch, capsys, relativ):
    # Faengt: Wirklauf bricht an der fehlenden `.git`-Datei ab; erwartet: genau eine Zeile `gitdir: …` in der Form
    # der Git-Einstellung (relativ bei true, sonst absolut), dann Nachpruefung, `restore`, `rm`, nie repair/prune.
    n6._rest_ohne_git(vwelt, monkeypatch)
    if relativ:
        original = vwelt.git

        def git(*args, **kw):
            if args[0] == "config" and "worktree.useRelativePaths" in args:
                vwelt.calls.append(("git", *args))
                return SimpleNamespace(stdout="true\n", returncode=0)
            return original(*args, **kw)
        monkeypatch.setattr(vwelt, "git", git)
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=vwelt) == 0
    inhalt = vwelt.git_inhalt_bei_rm
    assert inhalt is not None and inhalt.endswith("\n")
    zeilen = inhalt.splitlines()
    assert len(zeilen) == 1 and zeilen[0].startswith("gitdir: ")
    ziel = zeilen[0][len("gitdir: "):]
    if relativ:
        assert not Path(ziel).is_absolute() and (vwelt.target / ziel).resolve() == vwelt.registrierung.resolve()
    else:
        assert Path(ziel).is_absolute() and ziel == vwelt.registrierung.as_posix()
    art = ["config" if c[:2] == ("git", "config") else "toplevel" if c[0] == "toplevel"
           else "restore" if _restore_call(c) else "rm"
           for c in vwelt.calls if c[:2] == ("git", "config") or c[0] == "toplevel" or _restore_call(c) or c[:3] == RM]
    assert art.index("config") < art.index("toplevel") < art.index("restore") < art.index("rm"), art
    assert n6._kein_repair_prune(vwelt) and not vwelt.target.is_dir() and not vwelt.branch and not vwelt.entry


@pytest.mark.parametrize("fall", ["toplevel_falsch", "status_kaputt"])
def test_gl39_n6_18_nachpruefung_negativ_rueckbau(vwelt, monkeypatch, capsys, fall):
    # Faengt: eine geschriebene `.git`-Datei bleibt nach negativer Nachpruefung liegen, oder es folgt trotzdem
    # `restore`/`rm`.
    n6._rest_ohne_git(vwelt, monkeypatch)
    if fall == "toplevel_falsch":
        vwelt.toplevel_falsch = True
    else:
        vwelt.status_nach_schreiben_kaputt = True
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=vwelt) == 1
    ausgabe = capsys.readouterr()
    assert "Verknüpfung wieder entfernt" in ausgabe.out + ausgabe.err
    assert vwelt.toplevel_gelesen_mit_git_datei and not (vwelt.target / ".git").exists()
    assert vwelt.target.is_dir() and vwelt.branch and vwelt.entry and _nichts_angefasst(vwelt)


@pytest.mark.parametrize("fall", ["gitdir_woandershin", "gitdir_gleicher_name_anderer_pfad", "ticket_offen",
                                  "zweig_ungemergt", "sitzung", "terminal", "sitzungsliste_unlesbar", "halter",
                                  "git_existiert_schon"])
def test_gl39_n6_20_ungesichert_mit_grund(vwelt, monkeypatch, fall):
    # Absicherung: jede nicht belegte Bedingung = nichts geschrieben, "ungesichert" mit Grund (fail-closed).
    n6._rest_ohne_git(vwelt, monkeypatch)
    schluessel = ot.norm(vwelt.target)
    if fall == "gitdir_woandershin":
        vwelt.gitdir_zeigt_auf(vwelt.target.parent / "ein-anderer-ordner")
    elif fall == "gitdir_gleicher_name_anderer_pfad":
        vwelt.gitdir_zeigt_auf(vwelt.target.parent / "anderswo" / vwelt.target.name)
    elif fall == "ticket_offen":
        vwelt.state = "OPEN"
    elif fall == "zweig_ungemergt":
        vwelt.ancestor = 1
    elif fall == "sitzung":
        vwelt.sitzungen[schluessel] = [{"orcaSessionId": "s1", "state": "working"}]
    elif fall == "terminal":
        vwelt.terminale[schluessel] = [{"handle": "t1", "connected": True, "orphaned": False}]
    elif fall == "sitzungsliste_unlesbar":
        vwelt.sitzungen_folge[schluessel] = [ot.Abbruch("Orca-Liste kaputt")]
    elif fall == "halter":
        vwelt.halter = SimpleNamespace(treffer=[(4711, "editor.exe")], fehler=[], nicht_lesbar=0,
                                       nicht_lesbar_eigen=0, dateien=1)
    ziel = ot.worktrees(vwelt)[0]
    if fall == "git_existiert_schon":
        (vwelt.target / ".git").write_text("gitdir: vorhanden\n", encoding="utf-8")
        ziel = ot.Ziel(vwelt.target, vwelt.zweig, prunable=True)   # Registrierung weiter als prunable gemeldet
    b = ot.pruefen(vwelt, ziel, "ja", True)
    erwartet = "ungelandet" if fall == "zweig_ungemergt" else "ungesichert"
    assert b.urteil == erwartet, b
    if erwartet == "ungesichert":
        assert b.unsauber.strip(), "kein Grund genannt"
    if fall == "git_existiert_schon":
        assert (vwelt.target / ".git").read_text(encoding="utf-8") == "gitdir: vorhanden\n"
    else:
        assert not (vwelt.target / ".git").exists()
    assert _nichts_angefasst(vwelt) and not any(c[0] == "toplevel" for c in vwelt.calls)


def test_gl39_n6_20b_exklusives_anlegen_race(vwelt, monkeypatch):
    # Faengt: eine zwischen Lesung und Schreiben aufgetauchte `.git`-Datei wird ueberschrieben; erwartet: Abbruch,
    # Datei unberuehrt (exklusives Anlegen, nie Rueckbau einer fremden Datei).
    n6._rest_ohne_git(vwelt, monkeypatch)
    ziel = ot.worktrees(vwelt)[0]
    (vwelt.target / ".git").write_text("gitdir: fremd\n", encoding="utf-8")
    with pytest.raises(ot.Abbruch):
        ot.verknuepfung_herstellen(vwelt, ziel, vwelt.registrierung)
    assert (vwelt.target / ".git").read_text(encoding="utf-8") == "gitdir: fremd\n"
    assert not any(c[0] == "toplevel" for c in vwelt.calls)


class _EchtesGit:
    """Nur `git` in der Form der Programm-Naht (Abbruch bei Exit ausserhalb `erlaubt`), Standard-`cwd` = Hauptrepo."""

    def __init__(self, haupt):
        self.haupt = haupt

    def grundkopie_pfad(self, projekt):
        # V7 (#5280, Runde 3, gc-s0-v0-2; Begruendungszeile: Fake folgt der Naht-Schnittstelle von B'7.3b (b), keine Pruefung
        # abgeschwaecht): `worktrees()` liest den ks-bau-Klon ueber die Naht; im Wegwerf-Repo gibt es ihn nicht (keine zweite Quelle).
        return self.haupt.parent / (projekt + "-nicht-vorhanden")

    def git(self, *args, cwd=None, erlaubt=(0,)):
        p = subprocess.run(["git", *args], cwd=cwd or self.haupt, capture_output=True, text=True,
                           encoding="utf-8", stdin=subprocess.DEVNULL, check=False, **verborgen_kwargs())
        if p.returncode not in erlaubt:
            raise ot.Abbruch(f"git {' '.join(args)}: Exit {p.returncode}: {p.stderr.strip()}")
        return p


class _HybridNaht(alt.Fake):
    """Echtes `git` (Standard-`cwd` = Hauptrepo) fuer den Produktiv-Weg `ende`; gh/Orca-Liste/Terminal/Halter bleiben
    Fake. `orca worktree rm` fuehrt die echte Wirkung am Wegwerf-Repo aus: `git worktree remove` (ohne `--force`)
    und `branch -D`; nur das echte Orca-Programm bleibt gefakt (Handgriff #4399)."""

    def __init__(self, tmp_path, monkeypatch, haupt, wt):
        super().__init__(tmp_path, monkeypatch)
        self.target.rmdir()                          # Fake-Ordner des Oberbaus nicht benutzen
        self.haupt, self.target, self.zweig = haupt, wt, "ticket/9001-x"
        self.state, self.st = "CLOSED", "an"

    def git(self, *args, cwd=None, erlaubt=(0,)):
        self.calls.append(("git", *args))
        if args[:2] == ("fetch", "origin") or args[:1] == ("fetch",):
            return SimpleNamespace(stdout="", returncode=0)     # kein Remote im Wegwerf-Repo
        p = _EchtesGit(self.haupt).git(*args, cwd=cwd if cwd is not None and Path(cwd) != ot.ROOT else None,
                                       erlaubt=erlaubt)
        if args[:2] == ("--literal-pathspecs", "restore"):
            self.effects.append(("git", "restore"))              # Wirkung nur vermerkt; sie lief am echten Repo
        return p

    def orca(self, *args):
        if args[:2] != ("worktree", "rm"):
            return super().orca(*args)
        self.calls.append(("orca", *args))
        self.effects.append(("orca", *args))
        self.git("worktree", "remove", str(self.target))         # ohne `--force`: der Ordner muss sauber sein
        self.git("branch", "-D", self.zweig)
        self.entry = False
        return {}


@pytest.mark.parametrize("relativ", [True, False], ids=["useRelativePaths_true", "useRelativePaths_aus"])
def test_gl39_n6_21_echtes_git_wegwerf_repo(tmp_path, monkeypatch, capsys, relativ):
    # Faengt: die echte `.git`-Pfadform (relativ/absolut) und die echte Git-Reaktion; das Fake kann das nicht.
    # V7 (B′7.3 (c)): kein Fake dieser Datei -> Alt-Weg ausdruecklich; die Vorgabe ist jetzt `ks-bau` (`worktrees()`
    # sucht sonst den ks-bau-Klon, der in diesem Wegwerf-Repo fehlt).
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    assert shutil.which("git"), "Begruendung: ohne `git` im PATH laesst sich Fall 21 (echter Git-Test) nicht belegen"
    haupt, wt = tmp_path / "haupt", tmp_path / "wt" / "9001"

    def g(cwd, *args, check=True):
        p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd,
                           capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, check=False, **verborgen_kwargs())
        assert not check or p.returncode == 0, (args, p.stderr)
        return p

    haupt.mkdir()
    g(haupt, "init", "-q", "-b", "main")
    (haupt / "a.txt").write_text("a\n", encoding="utf-8")
    g(haupt, "add", "a.txt")
    g(haupt, "commit", "-q", "-m", "start")
    if relativ:
        g(haupt, "config", "worktree.useRelativePaths", "true")
    g(haupt, "worktree", "add", "-q", "-b", "ticket/9001-x", str(wt))
    zeile = (wt / ".git").read_text(encoding="utf-8").strip()
    # Die Pfadform, die Git selbst anlegt, ist die Vorgabe fuer den Nachbau.
    assert (not Path(zeile[len("gitdir: "):]).is_absolute()) == relativ, zeile
    for e in wt.iterdir():                      # Ordner leer wie #4399: versionierte Dateien und `.git` weg
        shutil.rmtree(e) if e.is_dir() else e.unlink()
    assert g(wt, "status", "--porcelain", check=False).returncode == 128
    echt = _EchtesGit(haupt)
    ziel = next(z for z in ot.worktrees(echt) if z.pfad.name == "9001")
    assert ziel.prunable
    registrierung, grund = ot.verknuepfung_registrierung(echt, ziel)
    assert grund is None and registrierung.resolve() == (haupt / ".git" / "worktrees" / "9001").resolve()
    # Gelandet-Beleg fuer den Produktiv-Weg: `merge-base --is-ancestor <zweig> origin/main` (lokale Ref statt Fetch).
    g(haupt, "update-ref", "refs/remotes/origin/main", "HEAD")
    # Messweg fuer "ohne spuerbare Dauer" (Plan GL39-N6, Rechnerlast): nur gemessen und ausgegeben, kein Grenzwert.
    dauer_herstellen = time.perf_counter()
    ot.verknuepfung_herstellen(echt, ziel, registrierung)
    dauer_herstellen = time.perf_counter() - dauer_herstellen
    # Zuruecksetzen auf "Verknuepfung fehlt", damit der volle Produktiv-Weg `main(["ende", ...])` sie selbst herstellt.
    (wt / ".git").unlink()
    assert g(wt, "status", "--porcelain", check=False).returncode == 128

    welt = _HybridNaht(tmp_path, monkeypatch, haupt, wt)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda *a, **k: True, raising=False)
    beginn = time.perf_counter()
    rc = ot.main(["ende", "--ticket", "9001", "--hans-wort", "ja"], naht=welt)
    dauer = time.perf_counter() - beginn
    print(f"Fall 21 ({'relativ' if relativ else 'absolut'}): verknuepfung_herstellen {dauer_herstellen:.3f} s, "
          f"ende gesamt {dauer:.3f} s")                 # Messwert ohne Grenzwert
    assert rc == 0, capsys.readouterr()
    # Wirkpfad am echten Git: Orca-Rm lief erst nach Herstellung + Restore (am echten Repo ausgefuehrt), Ordner weg.
    assert any(e[:2] == ("git", "restore") for e in welt.effects) and any(e[:3] == RM for e in welt.effects)
    assert welt.effects.index(next(e for e in welt.effects if e[:2] == ("git", "restore"))) < \
        welt.effects.index(next(e for e in welt.effects if e[:3] == RM))
    assert not wt.exists() and all(z.pfad.name != "9001" for z in ot.worktrees(echt))
    assert "ticket/9001-x" not in g(haupt, "branch", "--list").stdout
    assert not any(c[0] == "git" and c[1:3] in (("worktree", "repair"), ("worktree", "prune")) for c in welt.calls)


def test_gl39_n6_22_ordner_fehlt_benannter_abbruch(vwelt, monkeypatch, capsys):
    # Faengt: roher OSError aus `git status … cwd=<ordner>` bei fehlendem Ordner; erwartet: benannter Abbruch mit
    # Handgriff-Hinweis (auch in der Vorschau), nichts geschrieben.
    n6._rest_ohne_git(vwelt, monkeypatch)
    vwelt.target.rmdir()
    for args in (["--pruefen"], ["--hans-wort", "ja"]):
        try:
            rc = ot.main(["ende", "--ticket", "2118", *args], naht=vwelt)
        except OSError as exc:
            pytest.fail(f"roher Fehler statt benanntem Abbruch: {exc!r}")
        ausgabe = capsys.readouterr()
        text = ausgabe.out + ausgabe.err
        assert rc == 1, text
        assert WORT_ORDNER_FEHLT in text and "Registrierung selbst prüfen" in text, text
        assert "halte_tafel.py handgriff --ticket 2118" in text, text
    assert not vwelt.target.exists() and _nichts_angefasst(vwelt)


def test_gl39_n6_23_fernweg_reicht_durch(vwelt, monkeypatch):
    # Faengt: `fern_beenden_vor_ort` kennt das Urteil nicht (Vorschau meldet "ungesichert", Wirklauf bricht ab).
    n6._rest_ohne_git(vwelt, monkeypatch)
    text = ot.fern_beenden_vor_ort(vwelt, "2118", "", True, "hans-mini")
    assert WORT_VORSCHAU in text and _nichts_angefasst(vwelt) and not (vwelt.target / ".git").exists()
    ergebnis = ot.fern_beenden_vor_ort(vwelt, "2118", "ja", False, "hans-mini")
    assert "Ordner weg" in ergebnis and not vwelt.target.is_dir()
    assert vwelt.git_inhalt_bei_rm is not None and any(e[:3] == RM for e in vwelt.effects)


@pytest.mark.parametrize("stellung", ["raeumen", "zaehlen"])
def test_gl39_n6_24_wegwerf_beide_stellen(vwelt, monkeypatch, capsys, tmp_path, stellung):
    # Faengt: `wegwerf` laesst das Urteil nicht zur frischen wirkenden Pruefung und zu `beenden` durch (beide
    # Stellen) bzw. legt es als "sonstig" ab; nicht scharf bleibt alles unberuehrt, Grund "verknuepfung".
    n6._rest_ohne_git(vwelt, monkeypatch)
    _wegwerf_vorbereiten(vwelt, monkeypatch, tmp_path, stellung)
    assert ot.main(["wegwerf", "--ausfuehren", "--json"], naht=vwelt) == 0
    teil = json.loads(capsys.readouterr().out)
    if stellung == "raeumen":
        assert not vwelt.target.is_dir() and vwelt.git_inhalt_bei_rm is not None
        assert any(e["nr"] == 2118 for e in teil["geraeumt"])
    else:
        assert vwelt.target.is_dir() and _nichts_angefasst(vwelt) and not (vwelt.target / ".git").exists()
        assert [e["grund"] for e in teil["uebersprungen"] if e["nr"] == 2118] == ["verknuepfung"]


def test_gl39_n6_24b_wegwerf_ohne_scharf_gate_nichts(vwelt, monkeypatch, capsys, tmp_path):
    # Faengt: `wegwerf` (scharf) schreibt/loescht bei CLOSED ohne Wort, obwohl das Scharf-Gate aus ist.
    n6._rest_ohne_git(vwelt, monkeypatch, gate=False)
    _wegwerf_vorbereiten(vwelt, monkeypatch, tmp_path, "raeumen")
    assert ot.main(["wegwerf", "--ausfuehren", "--json"], naht=vwelt) == 0
    teil = json.loads(capsys.readouterr().out)
    # Der Sammel-Kommentar des scharfen Laufs (gh issue comment) ist erlaubt; geschrieben/geloescht wird nichts.
    assert vwelt.target.is_dir() and not (vwelt.target / ".git").exists() and _angefasst(vwelt) == []
    assert not any(_restore_call(c) or c[:3] == RM for c in vwelt.calls) and n6._kein_repair_prune(vwelt)
    assert [e["grund"] for e in teil["uebersprungen"] if e["nr"] == 2118] == ["verknuepfung"]


def test_gl39_n6_25_main_erreicht_urteil(vwelt, monkeypatch, capsys):
    # Faengt: eine der `main()`-Weichen (Einzel-`ende`, `--pruefen`, `--alle-pruefen` lesend/wirkend) kennt
    # das Urteil nicht und meldet "ungesichert" bzw. "bleibt stehen".
    n6._rest_ohne_git(vwelt, monkeypatch)
    assert ot.main(["ende", "--ticket", "2118", "--pruefen"], naht=vwelt) == 0
    assert WORT_VORSCHAU in capsys.readouterr().out
    assert ot.main(["ende", "--alle-pruefen"], naht=vwelt) == 0
    assert "--tickets 2118" in capsys.readouterr().out and _nichts_angefasst(vwelt)
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben", "--tickets", "2118"],
                   naht=vwelt) == 0
    ausgabe = capsys.readouterr()
    assert "bleibt stehen" not in ausgabe.out + ausgabe.err
    assert not vwelt.target.is_dir() and vwelt.git_inhalt_bei_rm is not None


@pytest.mark.parametrize("gate,wort,geraeumt", [(False, "", False), (True, "", True), (False, "frei", True)],
                         ids=["ohne_wort_gate_aus", "ohne_wort_gate_an", "mit_wort_gate_aus"])
def test_gl39_n6_26_beenden_weiche(vwelt, monkeypatch, gate, wort, geraeumt):
    # Faengt: `beenden()` schickt das Urteil in den allgemeinen Pfad ("sonstig": Kommentar/Schliessen) statt in
    # den Wirkpfad; ohne Freigabe muss die benannte Meldung kommen und nichts passieren.
    n6._rest_ohne_git(vwelt, monkeypatch, gate=gate)
    ziel = ot.worktrees(vwelt)[0]
    b = ot.pruefen(vwelt, ziel, wort, False, sammel=True)
    assert b.urteil == ot.VERKNUEPFUNG_URTEIL
    ergebnis = ot.beenden(vwelt, b, wort, sammel=True)
    if geraeumt:
        assert "Ordner weg" in ergebnis and vwelt.git_inhalt_bei_rm is not None and not vwelt.target.is_dir()
    else:
        assert WORT_OHNE_FREIGABE in ergebnis and vwelt.effects == [] and not (vwelt.target / ".git").exists()
