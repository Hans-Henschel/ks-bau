"""Ticket #4614 (SYS-FIXDIENST-01): `ende` raeumt Werkstuecke mit ueberlangen Pfaden und
Rest-Ordner nach Teil-Abbruch (rest) (Plan Fassung 5, Etappen E1-E4).

Testgeruest: echtes Git in `tmp_path` (lange Pfade per `\\\\?\\`-Praefix angelegt wie in M1),
Orca/gh/Tafel ueber die Fake-Naht aus `tests/test_orca_ticket.py`. Die Langpfad-Grenze
(260 Zeichen, MAX_PATH) gibt es nur unter Windows; deshalb tragen nur die Tests, die wirklich
Pfade ueber 260 Zeichen brauchen, den Plattform-Skip mit Begruendung (Plan „Testliste fuer den
Bau“, H8-Ausnahme Plattformbedingung). Schutz- und Warnungstests ohne lange Pfade laufen
plattformunabhaengig.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest
import ticket_sitzung as ts

from scripts import orca_ticket as ot

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echtes Git in tmp_path fuer Langpfad- und Rest-Wiederholung; "
                         "die Fake-Naht aus test_orca_ticket.py deckt Orca/gh ab.",
    zustaendig="ticket-4614 / SYS-FIXDIENST-01",
)

from test_orca_ticket_4614_langpfad import (
    NR,
    WARN,
    WINDOWS_MAXPATH,
    Welt,
    _git_direct,
    _long_rel,
    _mit_fremdhost,
    _papier_grundkopie,
    _write_lang,
)


@WINDOWS_MAXPATH
def test_rest_werkstueck_wiederholung_raeumt(tmp_path, monkeypatch, capsys):
    """T5: Rest aus M1 + gelandeter Zweig + Ticket zu; Wiederholung raeumt (alt: rot).
Rueckverfolgung: Testliste T5 | „Rest aus M1 + gelandeter Zweig + Ticket zu → Wiederholung bricht mit „not a git repository“ ab (alt: rot); neu: Werkstück, Zweig, Steuer-Ordner weg“
Nachbar: test_e711b_ende_raeumt_werkstueck_im_eigenen_repo_vor_steuer (tests/test_orca_ticket.py:5034) · nur dieser fängt: die Wiederholung nach Teil-Abbruch trifft einen Rest ohne .git und bricht mit „not a git repository“ ab; nur der neue Test baut den Rest mit echtem Git und verlangt den M5-Abgleich samt Raeumung
"""
    w = Welt(tmp_path / "t5", monkeypatch)
    w.baue_rest()
    assert not (w.wt / ".git").exists()
    assert w.lauf("--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Rest ohne Git-Verknüpfung geräumt" in aus
    assert "Ordner weg" in aus and "Zweig weg" in aus and "Orca-Eintrag weg" in aus
    assert not w.wt.exists() and not w.zweig_da()
    assert not w.steuer.exists() and w.wt_entry is False


@WINDOWS_MAXPATH
def test_rest_mit_unversionierter_arbeit_bleibt(tmp_path, monkeypatch, capsys):
    """T6: Rest mit `??`-Datei bleibt stehen (I2).
Rueckverfolgung: Testliste T6 | „Rest mit `??`-Datei wird gelöscht (I2)“
Nachbar: test_e711b_halt2_gilt_fuer_beide_ordner (tests/test_orca_ticket.py:5104) · nur dieser fängt: die ??-Datei liegt in einem Rest ohne .git (Wegwerf-Index-Lesung, I2); ohne die M5-Lesung wird der Rest geloescht
"""
    w = Welt(tmp_path / "t6", monkeypatch)
    w.baue_rest()
    rel = _long_rel("Arbeit")
    _write_lang(w.wt / rel, b"arbeit")
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "Werkstueck ungesichert (Rest ohne Git-Verknüpfung)" in text
    assert "datei.asset" in text
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_rest_zweig_ungelandet_bleibt(tmp_path, monkeypatch, capsys):
    """T7: Rest mit Zweig nicht in origin/main bleibt stehen (I1).
Rueckverfolgung: Testliste T7 | „Rest mit Zweig nicht in `origin/main` wird gelöscht (I1)“
Nachbar: test_e711b_ende_schaden_laesst_das_paar_stehen[ungelandet] (tests/test_orca_ticket.py:5048) · nur dieser fängt: der Landungs-Beleg wird am Rest ohne .git ueber den Zweig der Grundkopie gefuehrt (I1); der Nachbar faelscht nur den merge-base-Exit ohne Rest
"""
    w = Welt(tmp_path / "t7", monkeypatch, langdatei=False)
    w.baue_rest(ungelandet=True)
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "Werkstueck ungelandet" in text
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_rest_ohne_zweig_bleibt(tmp_path, monkeypatch, capsys):
    """T8: Rest ohne Zweig in der Grundkopie wird nicht geloescht (R3).
Rueckverfolgung: Testliste T8 | „Rest ohne Zweig in der Grundkopie wird gelöscht (R3)“
Nachbar: test_zweig_rest_ohne_main_beleg_bleibt_mit_handgriff (tests/test_orca_ticket.py:1120) · nur dieser fängt: der Zweig fehlt ganz in der Grundkopie (R3 „kein Beleg: Zweig fehlt“); der Nachbar prueft nur den fehlenden origin/main-Beleg fuer den Steuer-Restzweig
"""
    w = Welt(tmp_path / "t8", monkeypatch, langdatei=False)
    w.baue_rest()
    _git_direct(w.haupt, "branch", "-D", w.wt_branch)
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "kein Beleg: Zweig fehlt in der Grundkopie" in text
    assert w.wt.exists() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_rest_noch_registriert_abbruch(tmp_path, monkeypatch, capsys):
    """T9: Rest mit stehender Registrierung bricht ab statt zu loeschen (I5).
Rueckverfolgung: Testliste T9 | „Rest mit stehender Registrierung wird wie ein Rest gelöscht statt Abbruch (I5)“
Nachbar: keiner (Suche: grep -rn "noch als Worktree registriert" tests/test_orca_ticket*.py -> 0 Treffer ausser 4614) · nur dieser fängt: ein Rest mit stehender Worktree-Registrierung in .git/worktrees/ wird wie raeumbar behandelt statt abzubrechen (I5)
"""
    w = Welt(tmp_path / "t9", monkeypatch, langdatei=False)
    w.baue_rest(behalte_registrierung=True)
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "noch als Worktree registriert" in text and "Handgriff" in text
    assert w.wt.exists() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_rest_aendert_sich_vor_loeschung(tmp_path, monkeypatch, capsys):
    """T10: zwischen Pruefung und Loeschung neu angelegte Datei wird nicht mitgeloescht (I6).
Rueckverfolgung: Testliste T10 | „zwischen Prüfung und Löschung neu angelegte Datei wird mitgelöscht (I6)“
Nachbar: keiner (Suche: grep -rn "GIT_INDEX_FILE" tests/test_orca_ticket*.py -> 0 Treffer ausser 4614; die Wegwerf-Index-Lesung wird sonst nirgends getestet) · nur dieser fängt: zwischen Pruefung und Loeschung neu angelegte Datei wird mitgeloescht, weil die frische Lesung vor beenden() fehlt (I6)
"""
    w = Welt(tmp_path / "t10", monkeypatch, langdatei=False)
    w.baue_rest()
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b.urteil == "raeumbar"
    neu = w.wt / "Neu" / "datei.txt"
    neu.parent.mkdir(parents=True, exist_ok=True)
    neu.write_text("neu", encoding="utf-8")
    with pytest.raises(ot.Abbruch):
        ot.beenden(w, b, "ja")
    assert w.wt.exists() and neu.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_rest_ordner_weg_zweig_da(tmp_path, monkeypatch, capsys):
    """T12: Ordner weg, Zweig und Orca-Eintrag da -> Zweig weg, Orca-Eintrag ausgetragen (alt: rot).
Rueckverfolgung: Testliste T12 | „Ordner weg, Zweig und Orca-Eintrag da → Abbruch mit `OSError` statt Zweig-Räumung (alt: rot); neu: Zweig weg, Orca-Eintrag über E2b ausgetragen“
Nachbar: test_e711b_alt_werkstueck_ohne_orca_eintrag_wird_geraeumt (tests/test_orca_ticket.py:5125) · nur dieser fängt: Ordner weg, Zweig und Orca-Eintrag da -> heute Abbruch mit OSError; nur der neue Test verlangt den E2b-Austrag (orca worktree rm ohne --force/--delete-branch) vor der Steuer-Raeumung
"""
    w = Welt(tmp_path / "t12", monkeypatch, langdatei=False)
    w.baue_ordner_weg()
    assert not w.wt.exists() and w.zweig_da()
    assert w.lauf("--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Ordner weg" in aus and "Zweig weg" in aus and "Orca-Eintrag weg" in aus
    assert "Handgriff" not in aus
    assert not w.zweig_da() and not w.steuer.exists()
    assert len(w.wt_rm_aufrufe()) == 1
    assert "--force" not in w.wt_rm_aufrufe()[0]
    assert "--delete-branch" not in w.wt_rm_aufrufe()[0]


@WINDOWS_MAXPATH
def test_rest_fehlende_gitignore_gleich_streng(tmp_path, monkeypatch, capsys):
    """T16: fehlende `.gitignore` schreibt nicht, erkennt ignorierte Dateien (M5); geaenderte
    `.gitignore` wird nicht durch skip-worktree verdeckt.
Rueckverfolgung: Testliste T16 | „Rest ohne `.gitignore`: ignorierte Dateien werden ohne Schreiben erkannt und eine `??`-Arbeitsdatei bleibt `??` (M5); fängt auch, dass das Merkmal eine vorhandene, geänderte `.gitignore` verdeckt“
Nachbar: keiner (Suche: grep -rn -e skip-worktree -e checkout-index tests/test_orca_ticket*.py -> 0 Treffer ausser 4614) · nur dieser fängt: eine fehlende .gitignore fuehrt zu Schreibversuchen oder verdeckt geaenderte .gitignore-Inhalte; nur der neue Test verlangt schreibfreie Erkennung ueber den Temp-Index (M5)
"""
    w = Welt(tmp_path / "t16a", monkeypatch)
    w.baue_rest()
    rel = _long_rel()
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b.urteil == "raeumbar"
    assert rel in [p for p, _, _ in b.werkstuecke[0].ignoriert]
    assert not (w.wt / ".gitignore").exists()
    arbeit = w.wt / "Arbeit" / "datei.txt"
    arbeit.parent.mkdir(parents=True, exist_ok=True)
    arbeit.write_text("x", encoding="utf-8")
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "Arbeit/datei.txt" in text and "Werkstueck ungesichert" in text
    assert w.wt.exists() and arbeit.exists() and not (w.wt / ".gitignore").exists()

    w2 = Welt(tmp_path / "t16b", monkeypatch)
    w2.baue_rest()
    (w2.wt / ".gitignore").write_text("Library/\n# geaendert\n", encoding="utf-8")
    b2 = ot.pruefen(w2, ot.Ziel(w2.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b2.urteil != "raeumbar"
    assert w2.lauf("--hans-wort", "ja") == 1
    text2 = "".join(capsys.readouterr())
    assert "Werkstueck ungesichert" in text2
    assert w2.wt.exists() and (w2.wt / ".gitignore").read_text(encoding="utf-8") == "Library/\n# geaendert\n"
    assert w2.wt_rm_aufrufe() == []


def test_wiederholung_nur_orca_eintrag(tmp_path, monkeypatch, capsys):
    """T20: Wiederholung mit nur dem Orca-Eintrag (I11b); Hinweis auf origin, kein Halt.
Rueckverfolgung: Invariante I11b | „Es gelten nur die Vorbedingungen von `_orca_rest_raeumen()`, auf das Werkstück übertragen:“
Nachbar: test_e711b_alt_werkstueck_ohne_orca_eintrag_wird_geraeumt (tests/test_orca_ticket.py:5125) · nur dieser fängt: Wiederholung mit nur stehendem Orca-Eintrag (Ordner, Zweig, Registrierung weg) -> heute OSError aus symbolic-ref; nur der neue Test verlangt I11b-Erfuellung, den origin-Hinweis und das Nein bei je einem verletzten I11b-Teil
"""
    w = Welt(tmp_path / "t20a", monkeypatch, langdatei=False)
    w.baue_nur_orca()
    assert not w.wt.exists() and not w.zweig_da()
    assert w.lauf("--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Ordner weg" in aus and "Zweig weg" in aus and "Orca-Eintrag weg" in aus
    rm = w.wt_rm_aufrufe()
    assert len(rm) == 1 and "--force" not in rm[0] and "--delete-branch" not in rm[0]
    assert w.wt_entry is False and not w.steuer.exists()

    w2 = Welt(tmp_path / "t20b", monkeypatch, langdatei=False)
    w2.baue_nur_orca(remote_ungelandet=True)
    assert w2.lauf("--hans-wort", "ja") == 0
    aus2 = capsys.readouterr().out
    assert "Hinweis: origin/ticket/2118-ungelandet ungelandet, bleibt auf origin" in aus2
    assert "Ordner weg" in aus2 and "Zweig weg" in aus2 and "Orca-Eintrag weg" in aus2
    assert "Handgriff" not in aus2
    assert _git_direct(w2.werk_origin, "branch", "--list", "ticket/2118-ungelandet").stdout.strip()

    # I11b verletzt: je ein Teil -> kein rm
    def fall(name):
        x = Welt(tmp_path / ("t20-" + name), monkeypatch, langdatei=False)
        x.baue_nur_orca()
        return x

    x = fall("pfad")
    x.wt = x.root / "fremd" / NR
    assert x.lauf("--hans-wort", "ja") == 1 and x.wt_rm_aufrufe() == []
    x = fall("repo")
    x.wt_override = {"repoId": "fremd-repo"}
    assert x.lauf("--hans-wort", "ja") == 1 and x.wt_rm_aufrufe() == []
    x = fall("kinder")
    x.wt_override = {"childWorktreeIds": ["kind-1"]}
    assert x.lauf("--hans-wort", "ja") == 1 and x.wt_rm_aufrufe() == []
    x = fall("sitzung")
    x.sitzungen[ot.norm(x.wt)] = [{"orcaSessionId": "s1", "state": "working"}]
    assert x.lauf("--hans-wort", "ja") == 1 and x.wt_rm_aufrufe() == []
    capsys.readouterr()
    x = fall("registrierung")
    # Registrierung steht: Worktree-Eintrag im Haupt-Repo wieder anlegen, Ordner+Zweig weg.
    reg = x.haupt / ".git" / "worktrees" / x.wt.name
    reg.mkdir(parents=True)
    (reg / "gitdir").write_text((x.wt / ".git").as_posix() + "\n", encoding="utf-8")
    assert x.lauf("--hans-wort", "ja") == 1 and x.wt_rm_aufrufe() == []
    capsys.readouterr()
    x = fall("eltern")
    x.wt_override = {"parentWorktreeId": None}
    assert x.lauf("--hans-wort", "ja") == 1 and x.wt_rm_aufrufe() == []


def test_werkstueck_orca_nachweis_frisch_zweige_und_registrierung(tmp_path, monkeypatch, capsys):
    """T27: direkt vor dem Orca-Austrag frisch gelesen - ein weiterer `ticket/<nr>-*`-Zweig
    oder eine wieder stehende Worktree-Registrierung des Pfads in der Grundkopie -> kein
    `orca worktree rm` (neuer Zweig bzw. Registrierung entsteht nach der Erstpruefung).
Nachbar: test_zweig_rest_nach_loeschung_ohne_erneuten_beleg_bleibt (tests/test_orca_ticket.py:1131) · nur dieser fängt: ein nach der Erstpruefung entstehender ticket/<nr>-*-Zweig oder eine wieder stehende Worktree-Registrierung wird vor dem Orca-Austrag uebersehen -> rm gegen frische Gegenbelege; der Nachbar prueft nur den Zweig-Beleg am Steuer-Ordner

    Rueckverfolgung: tests/test_orca_ticket_4614_rest.py::test_werkstueck_orca_nachweis_frisch_zweige_und_registrierung
    | Audit Runde 5, gpt-6.1-terra, Einwand zu scripts/orca_ticket.py:1435 | „Der Orca-Nachweis
    prueft nur `w.ziel.zweig`, nicht erneut alle lokalen `ticket/<nr>-*` und nicht die
    Git-Worktree-Registrierung.“"""
    # (a) weiterer lokaler Ticket-Zweig entsteht nach der Erstpruefung
    w = Welt(tmp_path / "t27a", monkeypatch, langdatei=False)
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b.urteil == "raeumbar"

    def haken_zweig(args, wo, p, umgebung):
        if args[:2] == ("worktree", "remove") and Path(wo) == w.haupt:
            _git_direct(w.haupt, "branch", "ticket/2118-zusatz")

    w.git_haken = haken_zweig
    with pytest.raises(ot.Abbruch, match="Ticket-Zweig ticket/2118-zusatz ist noch da"):
        ot.beenden(w, b, "ja")
    assert w.wt_rm_aufrufe() == []
    assert w.wt_entry is True and w.steuer.exists()

    # (b) Worktree-Registrierung des Werkstueck-Pfads steht wieder nach der Erstpruefung
    w2 = Welt(tmp_path / "t27b", monkeypatch, langdatei=False)
    b2 = ot.pruefen(w2, ot.Ziel(w2.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b2.urteil == "raeumbar"

    def haken_reg(args, wo, p, umgebung):
        if args[:2] == ("worktree", "remove") and Path(wo) == w2.haupt:
            reg = w2.haupt / ".git" / "worktrees" / w2.wt.name
            reg.mkdir(parents=True)
            (reg / "gitdir").write_text((w2.wt / ".git").as_posix() + "\n", encoding="utf-8")

    w2.git_haken = haken_reg
    with pytest.raises(ot.Abbruch, match="Grundkopie fuehrt den Pfad noch als Worktree"):
        ot.beenden(w2, b2, "ja")
    assert w2.wt_rm_aufrufe() == []
    assert w2.wt_entry is True and w2.steuer.exists()

    # (c) unvollstaendige Lesung (E3) einer der beiden frischen Lesungen -> kein Austrag
    w3 = Welt(tmp_path / "t27c", monkeypatch, langdatei=False)
    b3 = ot.pruefen(w3, ot.Ziel(w3.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b3.urteil == "raeumbar"

    def haken_zweig_warn(args, wo, p, umgebung):
        if (args[:3] == ("branch", "--list", "ticket/2118-*") and Path(wo) == w3.haupt):
            return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)

    w3.git_haken = haken_zweig_warn
    with pytest.raises(ot.Abbruch, match="Lesung unvollständig"):
        ot.beenden(w3, b3, "ja")
    assert w3.wt_rm_aufrufe() == []
    assert w3.wt_entry is True and w3.steuer.exists()

    w4 = Welt(tmp_path / "t27d", monkeypatch, langdatei=False)
    b4 = ot.pruefen(w4, ot.Ziel(w4.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b4.urteil == "raeumbar"

    def haken_reg_warn(args, wo, p, umgebung):
        if (args[:2] == ("worktree", "list") and "-z" in args
                and Path(wo) == w4.haupt):
            return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)

    w4.git_haken = haken_reg_warn
    with pytest.raises(ot.Abbruch, match="Lesung unvollständig"):
        ot.beenden(w4, b4, "ja")
    assert w4.wt_rm_aufrufe() == []
    assert w4.wt_entry is True and w4.steuer.exists()


@pytest.mark.parametrize("fall", ["alle_da", "nur_gitignore_fehlt"])
def test_rest_sauberer_abgleich_wiederholung(tmp_path, monkeypatch, capsys, fall):
    """T23: Rest ohne `.git` mit leerem, sauberem Abgleich (alle versionierten Dateien da bzw.
    nur `.gitignore` fehlt, von skip-worktree ausgeblendet) ist raeumbar und wird geraeumt (I2).
Nachbar: test_e711b_ende_raeumt_werkstueck_im_eigenen_repo_vor_steuer (tests/test_orca_ticket.py:5034) · nur dieser fängt: ein Rest mit leerem, sauberem Abgleich (alle versionierten Dateien da bzw. nur .gitignore fehlt) wird als „ungesichert“ stehen gelassen statt geraeumt (I2)

    Rueckverfolgung: Invariante I2 | „Ungesichert bleibt stehen.“
    Rückverfolgung: tests/test_orca_ticket_4614_rest.py::test_rest_sauberer_abgleich_wiederholung
    | Nachbesserung Runde 1 (orca_ticket.py:1373) | „I2 verlangt den Ausschluss anderer
    Status-Einträge, nicht mindestens einen ` D`-Eintrag.“"""
    w = Welt(tmp_path / ("t23-" + fall), monkeypatch, langdatei=False)
    w.baue_rest()
    (w.wt / "a.txt").write_text("a\n", encoding="utf-8")
    (w.wt / "sub").mkdir(exist_ok=True)
    (w.wt / "sub" / ".gitignore").write_text("Temp/\n", encoding="utf-8")
    if fall == "alle_da":
        (w.wt / ".gitignore").write_text("Library/\n", encoding="utf-8")
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b.urteil == "raeumbar", (b.urteil, b.unsauber)
    assert w.lauf("--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Rest ohne Git-Verknüpfung geräumt" in aus
    assert not w.wt.exists() and not w.zweig_da() and not w.steuer.exists()
    assert w.wt_rm_aufrufe() and w.steuer_entry is False


def test_rest_grundkopie_head_abweichend_raeumbar(tmp_path, monkeypatch, capsys):
    """T26: HEAD der Grundkopie weicht vom Baum des gelandeten Ticket-Zweigs ab; der saubere
    Rest bleibt raeumbar und wird geraeumt; HEAD, Index und `git status` der Grundkopie sind
    nach dem Abgleich unveraendert (I2/I6/I9).
Nachbar: test_e711b_ende_raeumt_werkstueck_im_eigenen_repo_vor_steuer (tests/test_orca_ticket.py:5034) · nur dieser fängt: HEAD der Grundkopie weicht vom Baum des gelandeten Ticket-Zweigs ab -> vollstaendig gesicherte Reste bleiben dauerhaft stehen; nur der neue Test verlangt den Abgleich gegen den Zweig und unveraenderten HEAD/Index/Status

    Rueckverfolgung: tests/test_orca_ticket_4614_rest.py::test_rest_grundkopie_head_abweichend_raeumbar
    | Audit Runde 4, gpt-6.1-sol, Einwand zu scripts/orca_ticket.py:1291 | „Auch vollständig gesicherte
    Reste bleiben dauerhaft stehen; Wiederholung und Abnahme-Beispiel 3 scheitern.“"""
    w = Welt(tmp_path / "t26", monkeypatch, langdatei=False)
    w.baue_rest()
    # Weiterer Commit auf main in der Grundkopie: HEAD-Baum != Baum des Ticket-Zweigs.
    (w.haupt / "a.txt").write_text("main-a\n", encoding="utf-8")
    _git_direct(w.haupt, "commit", "-am", "main weiter")
    assert (_git_direct(w.haupt, "rev-parse", "HEAD").stdout
            != _git_direct(w.haupt, "rev-parse", w.wt_branch).stdout)
    assert _git_direct(w.haupt, "merge-base", "--is-ancestor", w.wt_branch, "origin/main",
                       erlaubt=(0, 1)).returncode == 0

    kopf_vorher = _git_direct(w.haupt, "rev-parse", "HEAD").stdout
    # `git status` selbst frischt den Index der Grundkopie auf; Bezugspunkt danach nehmen.
    status_vorher = _git_direct(w.haupt, "status", "--porcelain").stdout
    idx_vorher = (w.haupt / ".git" / "index").stat().st_mtime_ns
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b.urteil == "raeumbar", (b.urteil, b.unsauber)
    assert _git_direct(w.haupt, "rev-parse", "HEAD").stdout == kopf_vorher
    assert (w.haupt / ".git" / "index").stat().st_mtime_ns == idx_vorher
    assert _git_direct(w.haupt, "status", "--porcelain").stdout == status_vorher

    assert w.lauf("--hans-wort", "ja") == 0
    capsys.readouterr()
    assert not w.wt.exists() and not w.zweig_da() and not w.steuer.exists()
    assert _git_direct(w.haupt, "rev-parse", "HEAD").stdout == kopf_vorher
    assert _git_direct(w.haupt, "status", "--porcelain").stdout == status_vorher


def test_zweig_ohne_ordner_und_eintrag_gefunden(tmp_path, monkeypatch, capsys):
    """T28: Werkstueck-Ordner UND Orca-Eintrag weg, `ticket/<nr>-*` steht noch in der Grundkopie
    -> dritte Fundquelle; die Vorschau nennt den Zweig und schreibt nicht, der Wirklauf loescht
    ihn; ein ungelandeter Zweig bleibt stehen („Werkstueck ungelandet“).
Nachbar: test_b5_ohne_ordner_sieht_klon (tests/test_orca_ticket_raeum_b5.py:395) · nur dieser fängt: Werkstueck-Ordner UND Orca-Eintrag weg bei stehendem ticket/<nr>-* in der Grundkopie -> Fund wird verpasst (kein Hinweis, kein Raeumen); nur der neue Test verlangt die dritte Fundquelle samt Vorschau-Ohne-Schreiben und Mehrfach-Zweig-Abbruch

    Rueckverfolgung: tests/test_orca_ticket_4614_rest.py::test_zweig_ohne_ordner_und_eintrag_gefunden
    | Konsumenten-Vorschau #4859, Kommentar 7828111965 | „Die Vorschau nennt weder das fehlende
    Werkstueck noch den stehenden Zweig ticket/4859-… in ks-fremd-probe/_haupt.“"""
    w = Welt(tmp_path / "t28", monkeypatch, langdatei=False)
    w.wt_entry = False
    w.baue_ordner_weg()
    # Weiterer Commit auf main in der Grundkopie: HEAD-Baum != Baum des Ticket-Zweigs.
    (w.haupt / "a.txt").write_text("main-a\n", encoding="utf-8")
    _git_direct(w.haupt, "commit", "-am", "main weiter")
    assert not w.wt.exists() and w.zweig_da()
    assert (_git_direct(w.haupt, "rev-parse", "HEAD").stdout
            != _git_direct(w.haupt, "rev-parse", w.wt_branch).stdout)
    assert _git_direct(w.haupt, "merge-base", "--is-ancestor", w.wt_branch, "origin/main",
                       erlaubt=(0, 1)).returncode == 0

    kopf_vorher = _git_direct(w.haupt, "rev-parse", "HEAD").stdout
    status_vorher = _git_direct(w.haupt, "status", "--porcelain").stdout
    assert w.lauf("--pruefen", "--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert f"Werkstueck-Zweig {w.wt_branch} in {w.haupt}, Ordner weg" in aus
    # I9: die Vorschau schreibt nicht - Zweig, HEAD und Arbeitsbaum der Grundkopie unveraendert.
    assert w.zweig_da() and not w.wt.exists()
    assert _git_direct(w.haupt, "rev-parse", "HEAD").stdout == kopf_vorher
    assert _git_direct(w.haupt, "status", "--porcelain").stdout == status_vorher

    assert w.lauf("--hans-wort", "ja") == 0
    capsys.readouterr()
    assert not w.zweig_da() and not w.wt.exists() and not w.steuer.exists()
    assert _git_direct(w.haupt, "rev-parse", "HEAD").stdout == kopf_vorher
    assert _git_direct(w.haupt, "status", "--porcelain").stdout == status_vorher

    # ungelandeter Zweig: Urteil „Werkstueck ungelandet“, nichts geloescht.
    w2 = Welt(tmp_path / "t28b", monkeypatch, langdatei=False)
    w2.wt_entry = False
    _git_direct(w2.wt, "commit", "--allow-empty", "-m", "ungelandet")
    w2.baue_ordner_weg()
    assert not w2.wt.exists() and w2.zweig_da()
    assert _git_direct(w2.haupt, "merge-base", "--is-ancestor", w2.wt_branch, "origin/main",
                       erlaubt=(0, 1)).returncode == 1
    assert w2.lauf("--pruefen", "--hans-wort", "ja") == 0
    aus2 = capsys.readouterr().out
    assert "Werkstueck ungelandet" in aus2
    assert f"Werkstueck-Zweig {w2.wt_branch} in {w2.haupt}, Ordner weg" in aus2
    assert w2.zweig_da() and not w2.wt.exists()
    assert w2.lauf("--hans-wort", "ja") == 1
    text2 = "".join(capsys.readouterr())
    assert "Werkstueck ungelandet" in text2
    assert w2.zweig_da() and w2.steuer.exists()

    # Mehr als ein Zweig fuer dieselbe Nummer -> Abbruch wie `MehrereWerkstuecke`, nichts geraeumt.
    w3 = Welt(tmp_path / "t28c", monkeypatch, langdatei=False)
    w3.wt_entry = False
    w3.baue_ordner_weg()
    _git_direct(w3.haupt, "branch", "ticket/2118-zusatz")
    assert w3.lauf("--hans-wort", "ja") == 1
    text3 = "".join(capsys.readouterr())
    assert "Mehrere Werkstuecke zu #2118" in text3
    assert w3.zweig_da() and w3.zweig_da("ticket/2118-zusatz") and w3.steuer.exists()


def test_rest_lokal_belegt_ohne_orca_eintrag_bei_fremdhost(tmp_path, monkeypatch, capsys):
    """T32: Werkstueck-Fund ohne Orca-Eintrag (Rest, Ordner-weg) ist bei ausgelassenem Fremdhost
    ueber Dateisystem und eigene Grundkopie lokal belegt und wird geraeumt; ein Orca-Eintrag
    ohne `hostId: local` bleibt ein Abbruch „nicht nachweislich lokal“.
Nachbar: test_e711b_ende_werkstueck_ausgelassener_host_lokal_geraeumt (tests/test_orca_ticket.py:5134; Gegenfall test_e711b_ende_werkstueck_ohne_lokalen_beleg_bricht_vor_wirkung_ab :5145) · nur dieser fängt: Werkstueck-Fund ohne Orca-Eintrag (Rest/Ordner-weg) bei ausgelassenem Fremdhost wird nie raeumbar, weil der lokale Beleg ueber Dateisystem und eigene Grundkopie fehlt; umgekehrt wird ein Eintrag ohne hostId: local faelschlich geraeumt

    Rueckverfolgung: tests/test_orca_ticket_4614_rest.py::test_rest_lokal_belegt_ohne_orca_eintrag_bei_fremdhost
    | Code-Review cr-037af0480bd4-81fe178-6 | „Ordner-weg-Funde sind nie räumbar, wenn Orca
    Fremdhosts auslässt“"""
    # (a) Rest mit Ordner, kein Orca-Eintrag, ausgelassener Fremdhost -> geraeumt.
    w = Welt(tmp_path / "t32a", monkeypatch, langdatei=False)
    w.baue_rest()
    w.wt_entry = False
    monkeypatch.setattr(w, "orca", _mit_fremdhost(w))
    assert w.lauf("--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Rest ohne Git-Verknüpfung geräumt" in aus
    assert not w.wt.exists() and not w.zweig_da() and not w.steuer.exists()

    # (b) Ordner weg, nur der Zweig in der Grundkopie, kein Orca-Eintrag -> Zweig geraeumt.
    w2 = Welt(tmp_path / "t32b", monkeypatch, langdatei=False)
    w2.wt_entry = False
    w2.baue_ordner_weg()
    monkeypatch.setattr(w2, "orca", _mit_fremdhost(w2))
    assert w2.lauf("--hans-wort", "ja") == 0
    aus2 = capsys.readouterr().out
    assert "Ordner weg" in aus2 and "Zweig weg" in aus2
    assert not w2.wt.exists() and not w2.zweig_da() and not w2.steuer.exists()
    assert "nicht nachweislich lokal" not in aus2

    # (c) Orca-Eintrag ohne `hostId: local` -> weiter Abbruch, nichts geraeumt.
    w3 = Welt(tmp_path / "t32c", monkeypatch, langdatei=False)
    w3.baue_rest()
    monkeypatch.setattr(w3, "orca", _mit_fremdhost(w3, host_id="fremder-host", nur_pfad=w3.wt))
    assert w3.lauf("--hans-wort", "ja") == 1
    text3 = "".join(capsys.readouterr())
    assert "nicht nachweislich lokal" in text3
    assert w3.wt.exists() and w3.zweig_da() and w3.steuer.exists()
    assert w3.wt_rm_aufrufe() == []


def test_rest_umlaut_pfad_sauber(tmp_path, monkeypatch, capsys):
    """T34: getrackte `.gitignore` in einem Umlaut-Ordner (`dä/.gitignore`) fehlt im Rest;
    mit NUL-getrennter `ls-files --deleted -z`-Lesung wird sie als skip-worktree erkannt, die
    von ihr ignorierte Datei bleibt ignoriert und der Rest ist raeumbar statt „ungesichert“.
Nachbar: keiner (Suche: grep -rn "Umlaut" tests/test_orca_ticket*.py -> nur test_umlaut_schreibweise_gleich in test_orca_ticket_doppel.py:174, Namens-Schreibweise ohne Git-Loeschung) · nur dieser fängt: getrackte .gitignore in einem Umlaut-Ordner bleibt in der Rest-Lesung unentdeckt -> Werkstueck faelschlich „ungesichert“ statt raeumbar (NUL-getrennte ls-files --deleted -z-Lesung)

    Rueckverfolgung: tests/test_orca_ticket_4614_rest.py::test_rest_umlaut_pfad_sauber
    | Code-Review cr-037af0480bd4-81fe178-8 | „Bei Umlaut-Ordnern bleibt das Werkstück fälschlich
    „ungesichert“.“"""
    w = Welt(tmp_path / "t34", monkeypatch, langdatei=False)
    (w.wt / "dä").mkdir()
    (w.wt / "dä" / ".gitignore").write_text("Temp/\n", encoding="utf-8")
    _git_direct(w.wt, "add", "-A")
    _git_direct(w.wt, "commit", "-m", "umlaut")
    _git_direct(w.haupt, "merge", "--ff-only", w.wt_branch)
    _git_direct(w.haupt, "push", "origin", "main")
    _git_direct(w.haupt, "fetch", "origin")
    assert _git_direct(w.haupt, "merge-base", "--is-ancestor", w.wt_branch, "origin/main",
                       erlaubt=(0, 1)).returncode == 0

    w.baue_rest()
    (w.wt / "dä" / ".gitignore").unlink()
    (w.wt / "dä" / "Temp").mkdir()
    (w.wt / "dä" / "Temp" / "datei.txt").write_text("temp", encoding="utf-8")
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b.urteil == "raeumbar", (b.urteil, b.unsauber)
    assert w.lauf("--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Rest ohne Git-Verknüpfung geräumt" in aus
    assert not w.wt.exists() and not w.zweig_da() and not w.steuer.exists()


def test_papier_zweig_uebrig_bleibt_fail_closed(tmp_path, monkeypatch, capsys):
    """T36/L5: Papier-Zweig am echten Ort bleibt fail-closed; Werkstueck wird gefunden.
    Nachbar: test_zweig_ohne_ordner_und_eintrag_gefunden; nur dieser hat uebrigen Papier-Zweig.
    Rueckverfolgung: Auftrag L5 | „Papier-Zweig läuft über die eigene Meldung“
    """
    w = Welt(tmp_path / "t36", monkeypatch, langdatei=False)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    monkeypatch.setattr(ts, "ks_bau_klon", lambda: w.ks)
    papier_haupt, papier_zweig = _papier_grundkopie(w)
    w.repos.append({"path": str(papier_haupt), "id": "repo-papier"})
    original_grundkopie = w.grundkopie_pfad
    monkeypatch.setattr(w, "grundkopie_pfad",
                        lambda projekt, _o=original_grundkopie, _h=papier_haupt:
                        _h if projekt == ts.PAPIER_PROJEKT else _o(projekt))
    w.wt_entry = False
    w.baue_ordner_weg()
    papier_pfad = ts.papier_pfad(NR)
    assert not w.wt.exists() and w.zweig_da() and not papier_pfad.exists()

    # Echter Aufbau: kein kalter-stern/_haupt. Papier bleibt eigene fail-closed-Meldung.
    assert not (w.ablage / ts.PAPIER_PROJEKT / '_haupt').exists()
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer", repo=w.ks), "ja", True)
    assert b.urteil == "Papier fehlt, Zweig steht", (b.urteil, b.unsauber)
    assert {w.rolle for w in b.werkstuecke} == {"werkstueck"}
    assert {ot.norm(w.ziel.pfad) for w in b.werkstuecke} == {ot.norm(w.wt)}
    def papier_zweig_da():
        out = _git_direct(papier_haupt, "branch", "--list", papier_zweig,
                          erlaubt=(0, 1)).stdout
        return bool(out.strip())

    assert w.zweig_da() and not w.wt.exists()
    assert papier_zweig_da() and not papier_pfad.exists()

    # Wirklauf: Papier-Meldung vor jeder Wirkung, beide Zweige und Steuer bleiben.
    assert w.lauf("--hans-wort", "ja") == 1
    # Zwei-Ordner-Wirklauf bricht vor Wirkung ab: main meldet Abbruch auf stderr.
    assert 'Papier fehlt, Zweig steht' in capsys.readouterr().err
    assert w.zweig_da() and papier_zweig_da()
    assert w.steuer.exists()
    assert w.wt_rm_aufrufe() == []              # kein Eintrag -> kein rm (Rest ohne Eintrag)
