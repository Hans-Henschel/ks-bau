"""Ticket #4614 (SYS-FIXDIENST-01): `ende` raeumt Werkstuecke mit ueberlangen Pfaden und
Rest-Ordner nach Teil-Abbruch (schutz) (Plan Fassung 5, Etappen E1-E4).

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
    ZWEIG,
    Welt,
    _git_direct,
    _handgriffe_abfangen,
    _mit_fremdhost,
    _papier_grundkopie,
)


@pytest.mark.parametrize("rest", [False, True], ids=["normal", "rest"])
def test_ignorierte_datei_waechst_vor_loeschung_abbruch(tmp_path, monkeypatch, rest):
    """Groessenwechsel einer schon freigegebenen Datei darf nicht geloescht werden.
    Nachbar: test_werkstueck_aendert_sich_vor_loeschung · nur dieser fängt: Wachstum einer bereits ignorierten Datei, auch im Rest-Weg.
    Rueckverfolgung: Plan I6 | „jede Abweichung → Abbruch ohne Löschung“
    """
    w = Welt(tmp_path / "wachstum", monkeypatch, langdatei=False)
    datei = w.wt / "Library" / "cache"
    datei.parent.mkdir()
    datei.write_bytes(b"a")
    if rest:
        w.baue_rest()
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b.urteil == "raeumbar"
    datei.write_bytes(b"angewachsen")
    with pytest.raises(ot.Abbruch, match="ignorierte Dateien vor Loeschung geaendert; nichts geloescht"):
        ot.beenden(w, b, "ja")
    assert datei.read_bytes() == b"angewachsen"
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_werkstueck_fremdpfad_nicht_doppelt_gezaehlt(tmp_path, monkeypatch, capsys):
    """Ein bekanntes Orca-Kind an fremdem Pfad ist kein zweiter Zweig-Fund.
    Nachbar: test_zweig_in_anderem_worktree_nichts_geaendert · nur dieser fängt: bekanntes Orca-Kind ausserhalb des Standardpfads wird doppelt gezaehlt.
    Rueckverfolgung: Code-Review cr-26e68ce1a768-2aa740b-1 | „Before this change it was cleaned up normally.“
    """
    w = Welt(tmp_path / "fremdpfad", monkeypatch, langdatei=False)
    neu = w.root / "anderer-pfad"
    _git_direct(w.haupt, "worktree", "move", str(w.wt), str(neu))
    w.wt = neu
    assert w.lauf("--hans-wort", "ja") == 0
    assert "Mehrere Werkstuecke" not in "".join(capsys.readouterr())
    assert not w.wt.exists() and not w.zweig_da() and not w.steuer.exists()
    assert len(w.wt_rm_aufrufe()) == 1


def test_mehrere_ticket_zweige_vor_wirkung_abbruch(tmp_path, monkeypatch, capsys):
    """Weitere Ticket-Zweige sperren schon die Vorschau und jede Wirkung.
    Nachbar: test_werkstueck_orca_nachweis_frisch_zweige_und_registrierung · nur dieser fängt: zweiter Zweig eines normalen Werkstuecks wird erst nach der Loeschung entdeckt.
    Rueckverfolgung: Code-Review cr-2f9032ada74f-e297c30-3 | „bei weiteren Zweigen vor jeder Wirkung abbrechen“
    """
    w = Welt(tmp_path / "zweige", monkeypatch, langdatei=False)
    zweiter = "ticket/2118-weiterer"
    _git_direct(w.haupt, "branch", zweiter)
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b.urteil == "Werkstueck ungesichert"
    assert zweiter in b.unsauber
    assert w.effects == []
    assert w.lauf("--hans-wort", "ja") == 1
    assert zweiter in "".join(capsys.readouterr())
    assert w.effects == []
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert _git_direct(w.haupt, "branch", "--list", zweiter).stdout.strip()


def test_werkstueck_orca_eintrag_ausgetragen(tmp_path, monkeypatch, capsys):
    """T17: Fake-Orca fuehrt den Werkstueck-Eintrag weiter; ende traegt ihn aus (alt: rot).
Rueckverfolgung: Invariante I11 | „`orca worktree rm` für den Werkstück-Eintrag nur, wenn Ordner und Zweig nachweislich weg sind und der Eintrag eindeutig dieses Werkstück ist (Nachweis in E2b); nie `--force`, nie `--delete-branch`.“
Nachbar: test_e711b_ende_raeumt_werkstueck_im_eigenen_repo_vor_steuer (tests/test_orca_ticket.py:5034) · nur dieser fängt: der Orca-Eintrag steht nach dem Raeumen weiter -> heute Abbruch „Handgriff in Orca noetig“; nur der neue Test verlangt genau ein orca worktree rm --worktree id:<id> ohne --force/--delete-branch samt Gegenlesung
"""
    w = Welt(tmp_path / "t17", monkeypatch, langdatei=False)
    assert w.lauf("--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Ordner weg" in aus and "Zweig weg" in aus and "Orca-Eintrag weg" in aus
    assert "Handgriff" not in aus
    rm = w.wt_rm_aufrufe()
    assert len(rm) == 1
    assert "--force" not in rm[0] and "--delete-branch" not in rm[0]
    assert w.wt_entry is False and not w.steuer.exists()
    assert not w.zweig_da()


@pytest.mark.parametrize("fall", ["ordner_noch_da", "repo_fremd", "eltern_konflikt",
                                  "eltern_fehlt", "kinder", "sitzung", "id_gewechselt"])
def test_werkstueck_orca_nachweis_fehlt_kein_rm(tmp_path, monkeypatch, capsys, fall):
    """T18: je ein Nachweis-Teil verletzt -> kein `orca worktree rm`.
Rueckverfolgung: Testliste T18 | „je ein Nachweis-Teil verletzt (Ordner noch da, `repoId` fremd, Eltern-Konflikt, Kinder, Sitzung im Pfad, Id gewechselt) → trotzdem `rm`“
Nachbar: test_e711b_platten_fund_fremder_eltern_einzel_bricht_vor_wirkung_ab (tests/test_orca_ticket.py:5186; Gegenfall test_e711b_ende_werkstueck_ohne_lokalen_beleg_bricht_vor_wirkung_ab :5145; Kinder test_e711b_werkstueck_mit_kindern_wird_nicht_kaskadiert :5238) · nur dieser fängt: je ein Nachweis-Teil (Ordner noch da, repoId fremd, Eltern-Konflikt/fehlt, Kinder, Sitzung im Pfad, Id gewechselt) wird verletzt und trotzdem orca worktree rm gefeuert - der Nachbar prueft nur Eltern-Konflikt/Platten-Fund, nicht die E2b-Nachweis-Kette
"""
    w = Welt(tmp_path / ("t18-" + fall), monkeypatch, langdatei=False)
    if fall == "ordner_noch_da":
        w.baue_ordner_weg()
        b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
        w.wt.mkdir(parents=True)
        with pytest.raises(ot.Abbruch):
            ot.beenden(w, b, "ja")
    elif fall == "sitzung":
        w.sitzungen_folge[ot.norm(w.wt)] = [
            [], [],
            [{"orcaSessionId": "s1", "state": "working"}],
        ]
        assert w.lauf("--hans-wort", "ja") == 1
    else:
        override = {
            "repo_fremd": {"repoId": "fremd-repo"},
            "eltern_konflikt": {"parentWorktreeId": "fremd-eltern"},
            "eltern_fehlt": {"parentWorktreeId": None},
            "kinder": {"childWorktreeIds": ["kind-1"]},
            "id_gewechselt": {"id": "wt-id-neu"},
        }[fall]
        w.wt_override = override
        assert w.lauf("--hans-wort", "ja") == 1
    capsys.readouterr()
    assert w.wt_rm_aufrufe() == []
    assert w.steuer.exists()


def test_werkstueck_orca_rm_verweigert_handgriff(tmp_path, monkeypatch, capsys):
    """T19: Orca verweigert rm bzw. fuehrt den Eintrag danach weiter -> Handgriff, kein Erfolg.
Rueckverfolgung: Testliste T19 | „Fake-Orca verweigert `rm` bzw. führt den Eintrag danach weiter → kein Handgriff, Lauf meldet Erfolg“
Nachbar: test_e711b_ende_schaden_laesst_das_paar_stehen[orca_bleibt] (tests/test_orca_ticket.py:5048) · nur dieser fängt: Orca verweigert rm oder fuehrt den Eintrag danach weiter -> Lauf meldet Erfolg statt Handgriff-Zeile („Orca verweigert rm“ / „Orca-Eintrag nach rm noch da“); der Nachbar meldet nur einen generischen Handgriff
"""
    handgriffe = _handgriffe_abfangen(monkeypatch)
    w = Welt(tmp_path / "t19a", monkeypatch, langdatei=False)
    w.wt_rm_verweigert = True
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "Orca verweigert rm" in text
    assert "Handgriff: Arbeitsordner-Eintrag id:" in text
    assert handgriffe and any("orca worktree rm --worktree id:" in " ".join(h) for h in handgriffe)
    assert w.wt_entry is True and w.steuer.exists()

    w2 = Welt(tmp_path / "t19b", monkeypatch, langdatei=False)
    w2.wt_rm_ohne_wirkung = True
    assert w2.lauf("--hans-wort", "ja") == 1
    text2 = "".join(capsys.readouterr())
    assert "Orca-Eintrag nach rm noch da" in text2 and "Handgriff" in text2
    assert w2.wt_entry is True and w2.steuer.exists()


def test_lesung_warnung_werkstueck_ungesichert(tmp_path, monkeypatch, capsys):
    """T13: Warnung bei `git status` im Werkstueck -> ungesichert, kein remove (alt: rot).
Rueckverfolgung: Invariante I10 | „Unvollständige Lesung ist kein Beleg (E3).“
Nachbar: keiner (Suche: grep -rn "warning" tests/test_orca_ticket*.py -> 0 Treffer ausser 4614) · nur dieser fängt: eine warning:-Zeile auf stderr von git status im Werkstueck wird verworfen und das Urteil faellt „raeumbar“ statt „Werkstueck ungesichert (Lesung unvollstaendig)“
"""
    w = Welt(tmp_path / "t13", monkeypatch, langdatei=False)
    ziel = w.wt

    def haken(args, wo, p, umgebung):
        if args[:1] == ("status",) and Path(wo) == ziel:
            return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
        return None

    w.git_haken = haken
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "Werkstueck ungesichert (Lesung unvollständig:" in text
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_lesung_warnung_ignorierte_und_steuer(tmp_path, monkeypatch, capsys):
    """T13b: dieselbe Warnung bei `ls-files --others --ignored` (Werkstueck) und bei
    `git status` des Steuer-Ordners -> nichts geloescht (alt: rot).
Rueckverfolgung: Testliste T13b | „dieselbe Warnung bei `ls-files --others --ignored` (Werkstück) und bei `git status` des Steuer-Ordners → geräumt (alt: rot)“
Nachbar: keiner (Suche: grep -rn "warning" tests/test_orca_ticket*.py -> 0 Treffer ausser 4614) · nur dieser fängt: die Warnung bei ls-files --others --ignored (Werkstueck) bzw. git status des Steuer-Ordners wird verworfen und der Lauf meldet Erfolg statt „Lesung unvollstaendig“ ohne jede Loeschung
"""
    w = Welt(tmp_path / "t13b-a", monkeypatch, langdatei=False)

    def haken_ls(args, wo, p, umgebung):
        if args[:2] == ("ls-files", "--others") and Path(wo) == w.wt:
            return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
        return None

    w.git_haken = haken_ls
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "Lesung unvollständig" in text
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []

    w2 = Welt(tmp_path / "t13b-b", monkeypatch, langdatei=False)

    def haken_status(args, wo, p, umgebung):
        if args[:1] == ("status",) and Path(wo) == w2.steuer:
            return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
        return None

    w2.git_haken = haken_status
    assert w2.lauf("--hans-wort", "ja") == 1
    text2 = "".join(capsys.readouterr())
    assert "Lesung unvollständig" in text2
    assert w2.steuer.exists() and w2.wt.exists()
    assert w2.wt_rm_aufrufe() == []


def test_lesung_warnung_rest_und_frisch(tmp_path, monkeypatch, capsys):
    """T13c: Warnung in der Wegwerf-Index-Lesung des Rests und in der frischen Lesung vor
    der Loeschung -> nichts geloescht; auch unbekannte `warning:`-Zeile haelt an.
Rueckverfolgung: Testliste T13c | „Warnung in der Wegwerf-Index-Lesung des Rests und in der frischen Lesung vor der Löschung → gelöscht; auch eine unbekannte `warning:`-Zeile hält an“
Nachbar: keiner (Suche: grep -rn "warning" tests/test_orca_ticket*.py -> 0 Treffer ausser 4614) · nur dieser fängt: die Warnung in der Wegwerf-Index-Lesung des Rests bzw. erst in der frischen Lesung vor der Loeschung wird verworfen und der Rest wird geloescht; auch eine unbekannte warning:-Zeile haelt heute nicht an
"""
    # Fall a: Warnung schon in der Wegwerf-Index-Lesung des Rests (pruefen)
    w = Welt(tmp_path / "t13c-a", monkeypatch, langdatei=False)
    w.baue_rest()

    def haken_a(args, wo, p, umgebung):
        if args[:1] == ("diff-files",) and umgebung and "GIT_INDEX_FILE" in umgebung:
            return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
        return None

    w.git_haken = haken_a
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "Lesung unvollständig" in text
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []

    # Fall b: Warnung erst in der frischen Lesung vor der Loeschung
    w2 = Welt(tmp_path / "t13c-b", monkeypatch, langdatei=False)
    w2.baue_rest()
    zaehler = {"n": 0}

    def haken_b(args, wo, p, umgebung):
        if args[:1] == ("diff-files",) and umgebung and "GIT_INDEX_FILE" in umgebung:
            zaehler["n"] += 1
            if zaehler["n"] == 2:
                return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
        return None

    w2.git_haken = haken_b
    assert w2.lauf("--hans-wort", "ja") == 1
    text2 = "".join(capsys.readouterr())
    assert "Lesung unvollständig" in text2
    assert w2.wt.exists() and w2.zweig_da() and w2.steuer.exists()
    assert w2.wt_rm_aufrufe() == []

    # Fall c: unbekannte warning:-Zeile haelt an (fail-closed)
    w3 = Welt(tmp_path / "t13c-c", monkeypatch, langdatei=False)
    w3.baue_rest()

    def haken_c(args, wo, p, umgebung):
        if args[:1] == ("diff-files",) and umgebung and "GIT_INDEX_FILE" in umgebung:
            return SimpleNamespace(stdout="", stderr="warning: irgendetwas anderes\n", returncode=0)
        return None

    w3.git_haken = haken_c
    assert w3.lauf("--hans-wort", "ja") == 1
    assert w3.wt.exists() and w3.wt_rm_aufrufe() == []


def test_lesung_warnung_registrierung_und_zweige(tmp_path, monkeypatch, capsys):
    """T29: `warning:` auf stderr bei `worktree list` bzw. `branch --list` in der frischen
    Rest-Lesung und im Orca-Nachweis -> Abbruch „Lesung unvollständig“, keine Loeschung, kein
    Orca-Austrag. Bisher wurden die Warnungen in `_worktree_registriert` und
    `_ticket_zweige_lokal` verworfen und die unvollstaendige Lesung akzeptiert.
Nachbar: keiner (Suche: grep -rn "warning" tests/test_orca_ticket*.py -> 0 Treffer ausser 4614) · nur dieser fängt: warning: auf stderr bei worktree list/branch --list in _worktree_registriert/_ticket_zweige_lokal wird verworfen und die unvollstaendige Lesung akzeptiert -> Loeschung ohne Zuordnungsbeleg

    Rueckverfolgung: tests/test_orca_ticket_4614_schutz.py::test_lesung_warnung_registrierung_und_zweige
    | Audit Runde 7, gpt-6.1-sol, Einwand zu scripts/orca_ticket.py:1247 | „Löschung wird trotz
    unvollständigem Zuordnungsbeleg angefordert; der geforderte Abbruch bleibt aus.“"""
    # (a) frische Rest-Lesung: Warnung bei `worktree list` (Registrierung) -> kein Loeschen
    w = Welt(tmp_path / "t29a", monkeypatch, langdatei=False)
    w.baue_rest()
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b.urteil == "raeumbar"
    zaehler = {"n": 0}

    def haken_reg(args, wo, p, umgebung):
        if (args[:2] == ("worktree", "list") and "-z" in args
                and Path(wo) == w.haupt):
            zaehler["n"] += 1
            if zaehler["n"] == 1:
                return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
        return None

    w.git_haken = haken_reg
    with pytest.raises(ot.Abbruch, match="Lesung unvollständig"):
        ot.beenden(w, b, "ja")
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []

    # (b) frische Rest-Lesung: Warnung bei `branch --list` (Zweige), gueltige Zweig-Ausgabe
    w2 = Welt(tmp_path / "t29b", monkeypatch, langdatei=False)
    w2.baue_rest()
    b2 = ot.pruefen(w2, ot.Ziel(w2.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b2.urteil == "raeumbar"
    zaehler2 = {"n": 0}

    def haken_zweig(args, wo, p, umgebung):
        if (args[:3] == ("branch", "--list", "ticket/2118-*")
                and "--format=%(refname:short)" in args and Path(wo) == w2.haupt):
            zaehler2["n"] += 1
            if zaehler2["n"] == 1:
                return SimpleNamespace(stdout=p.stdout, stderr=WARN + "\n", returncode=0)
        return None

    w2.git_haken = haken_zweig
    with pytest.raises(ot.Abbruch, match="Lesung unvollständig"):
        ot.beenden(w2, b2, "ja")
    assert w2.wt.exists() and w2.zweig_da() and w2.steuer.exists()
    assert w2.wt_rm_aufrufe() == []

    # (c) Orca-Nachweis: Warnung bei `branch --list <zweig>` vor dem Austrag -> kein rm
    w3 = Welt(tmp_path / "t29c", monkeypatch, langdatei=False)
    b3 = ot.pruefen(w3, ot.Ziel(w3.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b3.urteil == "raeumbar"
    zaehler3 = {"n": 0}

    def haken_nachweis(args, wo, p, umgebung):
        if args == ("branch", "--list", w3.wt_branch) and Path(wo) == w3.haupt:
            zaehler3["n"] += 1
            if zaehler3["n"] == 3:
                return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
        return None

    w3.git_haken = haken_nachweis
    with pytest.raises(ot.Abbruch, match="Lesung unvollständig"):
        ot.beenden(w3, b3, "ja")
    assert w3.wt_rm_aufrufe() == []
    assert w3.wt_entry is True and w3.steuer.exists()

    # (d) Orca-Nachweis: Warnung bei `worktree list` -> kein rm
    w4 = Welt(tmp_path / "t29d", monkeypatch, langdatei=False)
    b4 = ot.pruefen(w4, ot.Ziel(w4.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b4.urteil == "raeumbar"

    def haken_nachweis_reg(args, wo, p, umgebung):
        if (args[:2] == ("worktree", "list") and "-z" in args
                and Path(wo) == w4.haupt):
            return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
        return None

    w4.git_haken = haken_nachweis_reg
    with pytest.raises(ot.Abbruch, match="Lesung unvollständig"):
        ot.beenden(w4, b4, "ja")
    assert w4.wt_rm_aufrufe() == []
    assert w4.wt_entry is True and w4.steuer.exists()


def test_werkstueck_aendert_sich_vor_loeschung(tmp_path, monkeypatch, capsys):
    """T21: zwischen Pruefung und normaler Werkstueck-Loeschung neu angelegte ignorierte
    Datei wird nicht mitgeloescht (I2/I3/I6/I7), auch bei Tafel `aus` ohne Hans-Wort.
Rueckverfolgung: Invariante I6 | „I1–I5 werden unmittelbar vor der Löschung neu gelesen (Muster `rest_frisch_lesen()`); jede Abweichung → Abbruch ohne Löschung.“
Nachbar: keiner (Suche: grep -rn "frische.*Lesung" tests/test_orca_ticket*.py -> Treffer betreffen nur GL-39/Audit-5-Kontexte, keinen frischen Status-/Ignoriert-Check vor der normalen Werkstueck-Loeschung) · nur dieser fängt: der normale Werkstueck-Weg loescht ohne frische Status- und Ignoriert-Lesung - zwischen Pruefung und Loeschung angelegte ignorierte Datei wird mitgeloescht (auch bei Tafel aus)

    Rückverfolgung: tests/test_orca_ticket_4614_schutz.py::test_werkstueck_aendert_sich_vor_loeschung
    | Nachbesserung Runde 1 (orca_ticket.py:1565) | „Der normale Werkstück-Weg löscht ohne frische
    Status- und Ignoriert-Lesung; nur der Rest-Weg erhält diese Nachprüfung.“"""
    w = Welt(tmp_path / "t21", monkeypatch, langdatei=False)
    w.st = "aus"
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "", False, repo_wurzeln={})
    assert b.urteil == "raeumbar"
    neu = w.wt / "Library" / "unbekannt.txt"
    neu.parent.mkdir(parents=True, exist_ok=True)
    neu.write_text("neu", encoding="utf-8")
    with pytest.raises(ot.Abbruch):
        ot.beenden(w, b, "")
    assert w.wt.exists() and neu.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_werkstueck_lesung_warnung_frisch_vor_loeschung(tmp_path, monkeypatch, capsys):
    """T22: Warnung erst in der frischen Status- bzw. Ignoriert-Lesung vor `worktree remove`
    -> Abbruch, nichts geloescht (E3/I10, I6).
Rueckverfolgung: Invariante I6 | „I1–I5 werden unmittelbar vor der Löschung neu gelesen (Muster `rest_frisch_lesen()`); jede Abweichung → Abbruch ohne Löschung.“
Nachbar: keiner (Suche: grep -rn "warning" tests/test_orca_ticket*.py -> 0 Treffer ausser 4614) · nur dieser fängt: Warnung erst in der frischen Status- bzw. Ignoriert-Lesung vor worktree remove wird verworfen und die Loeschung laeuft (I10/I6)

    Rückverfolgung: tests/test_orca_ticket_4614_schutz.py::test_werkstueck_lesung_warnung_frisch_vor_loeschung
    | Bauplan Schutz-Invariante I10 | „Meldet eine Beleg-Lesung (`status`, `ls-files --others --ignored`,
    im normalen wie im Rest-Weg, Vorschau wie Wirklauf) auf `stderr` eine Warnung … gilt der Ordner
    als nicht belegt“"""
    w = Welt(tmp_path / "t22a", monkeypatch, langdatei=False)
    zaehler = {"status": 0}

    def haken_status(args, wo, p, umgebung):
        if args[:1] == ("status",) and Path(wo) == w.wt:
            zaehler["status"] += 1
            if zaehler["status"] == 2:
                return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
        return None

    w.git_haken = haken_status
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b.urteil == "raeumbar"
    with pytest.raises(ot.Abbruch, match="Lesung unvollständig"):
        ot.beenden(w, b, "ja")
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []

    w2 = Welt(tmp_path / "t22b", monkeypatch, langdatei=False)
    zaehler2 = {"ign": 0}

    def haken_ign(args, wo, p, umgebung):
        if args[:2] == ("ls-files", "--others") and Path(wo) == w2.wt:
            zaehler2["ign"] += 1
            if zaehler2["ign"] == 2:
                return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
        return None

    w2.git_haken = haken_ign
    b2 = ot.pruefen(w2, ot.Ziel(w2.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b2.urteil == "raeumbar"
    with pytest.raises(ot.Abbruch, match="Lesung unvollständig"):
        ot.beenden(w2, b2, "ja")
    assert w2.wt.exists() and w2.zweig_da() and w2.steuer.exists()
    assert w2.wt_rm_aufrufe() == []


def test_werkstueck_ungelandet_vor_loeschung(tmp_path, monkeypatch, capsys):
    """T24: neuer ungelandeter Commit zwischen Pruefung und Loeschung -> der frische
    Vorfahr-Beleg vor `git worktree remove` bricht ab, Ordner und Zweig bleiben (I1/I6).
Rueckverfolgung: Invariante I1 | „Gelöscht wird ein Werkstück (auch ein Rest) nur, wenn der Ticket-Zweig **in der Grundkopie** frisch nach `git fetch origin` Vorfahr von deren `origin/main` ist.“
Nachbar: test_e711b_ende_schaden_laesst_das_paar_stehen[ungelandet] (tests/test_orca_ticket.py:5048) · nur dieser fängt: neuer ungelandeter Commit zwischen Pruefung und Loeschung wird uebersehen, weil worktree remove vor dem frischen Vorfahr-Beleg laeuft (I1/I6)

    Rückverfolgung: tests/test_orca_ticket_4614_schutz.py::test_werkstueck_ungelandet_vor_loeschung
    | Nachbesserung Runde 2 (orca_ticket.py:1586) | „Im normalen Werkstück-Weg erfolgt
    `git worktree remove` vor dem frischen Vorfahr-Beleg“"""
    w = Welt(tmp_path / "t24", monkeypatch, langdatei=False)
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b.urteil == "raeumbar"
    _git_direct(w.wt, "commit", "--allow-empty", "-m", "ungelandet")
    with pytest.raises(ot.Abbruch, match="Werkstueck ungelandet"):
        ot.beenden(w, b, "ja")
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_werkstueck_detached_head_vor_loeschung(tmp_path, monkeypatch, capsys):
    """T25: Wechsel auf einen sauberen, ungelandeten Detached-HEAD zwischen Pruefung und
    Loeschung -> `symbolic-ref -q HEAD` im Werkstueck lautet nicht mehr `refs/heads/<zweig>`,
    Abbruch vor `git worktree remove`; Ordner, Zweig und Steuer-Ordner bleiben (I1/I5/I6).
Nachbar: test_e711b_ende_schaden_laesst_das_paar_stehen[ungelandet] (tests/test_orca_ticket.py:5048) · nur dieser fängt: Wechsel auf einen sauberen, ungelandeten Detached-HEAD zwischen Pruefung und Loeschung wird nicht erkannt, weil HEAD-Zuordnung und Landungsbeleg nicht zusammen frisch geprueft werden (I1/I5/I6)

    Rueckverfolgung: tests/test_orca_ticket_4614_schutz.py::test_werkstueck_detached_head_vor_loeschung
    | Audit Runde 3 (orca_ticket.py:1591) | „Vor dem Entfernen müssen aktuelle HEAD-/Zweigzuordnung
    und deren Landungsbeleg zusammen geprüft werden.“"""
    w = Welt(tmp_path / "t25", monkeypatch, langdatei=False)
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", False, repo_wurzeln={})
    assert b.urteil == "raeumbar"
    # Alter Ticket-Zweig bleibt unveraendert gelandet; das Werkstueck steht danach sauber auf
    # einem ungelandeten Detached-HEAD (Status leer, HEAD nicht in origin/main).
    _git_direct(w.wt, "checkout", "--detach")
    _git_direct(w.wt, "commit", "--allow-empty", "-m", "ungelandet")
    assert _git_direct(w.wt, "status", "--porcelain", "--untracked-files=all").stdout.strip() == ""
    assert _git_direct(w.haupt, "merge-base", "--is-ancestor", w.wt_branch, "origin/main",
                       erlaubt=(0, 1)).returncode == 0
    with pytest.raises(ot.Abbruch, match="HEAD nicht auf ticket/2118-x"):
        ot.beenden(w, b, "ja")
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_grundkopie_unlesbar_abbruch(tmp_path, monkeypatch, capsys):
    """T30: unlesbare Grundkopie bei der neuen Zweig-Suche (Warnung oder Fehler von
    `git rev-parse --git-common-dir`) -> Abbruch statt Ueberspringen; Steuer-Ordner,
    Ticket-Zweig und Orca-Eintrag bleiben, kein `orca worktree rm` (I5/I11b, fail-closed).
Nachbar: keiner (Suche: grep -rn "unlesbare Grundkopie" tests/test_orca_ticket*.py -> 0 Treffer ausser 4614) · nur dieser fängt: unlesbare Grundkopie (Warnung oder Fehler von git rev-parse --git-common-dir) bei der Zweig-Suche wird uebersprungen statt laut abzubrechen (fail-closed)

    Rueckverfolgung: tests/test_orca_ticket_4614_schutz.py::test_grundkopie_unlesbar_abbruch
    | Audit Runde 8, gpt-6.1-terra, Einwand zu scripts/orca_ticket.py:1095 | „Eine unlesbare
    Grundkopie wird bei der neuen Zweig-Suche übersprungen, statt die Suche abzubrechen.“"""
    for variante in ("warnung", "fehler"):
        w = Welt(tmp_path / ("t30-" + variante), monkeypatch, langdatei=False)
        w.wt_entry = False
        w.baue_ordner_weg()
        haupt = w.haupt

        def haken(args, wo, p, umgebung, variante=variante, haupt=haupt):
            if (args[:2] == ("rev-parse", "--path-format=absolute")
                    and "--git-common-dir" in args and Path(wo) == haupt):
                if variante == "warnung":
                    return SimpleNamespace(stdout="", stderr=WARN + "\n", returncode=0)
                raise ot.Abbruch("rev-parse --git-common-dir fehlgeschlagen")
            return None

        w.git_haken = haken
        assert w.lauf("--hans-wort", "ja") == 1
        text = "".join(capsys.readouterr())
        assert (f"Grundkopie {w.haupt} unlesbar; Werkstueck-Zweig nicht pruefbar; nichts geraeumt"
                in text)
        assert w.steuer.exists() and w.zweig_da()
        assert _git_direct(w.ks, "branch", "--list", "ticket/2118-steuer").stdout.strip()
        assert not [c for c in w.orca_calls if c[1:3] == ("worktree", "rm")]


def test_lokal_beleg_nur_fuer_reste(tmp_path, monkeypatch, capsys):
    """Ein normales, registriertes Werkstück ohne Orca-Eintrag bekommt bei ausgelassenem
    Fremdhost KEINEN lokalen Beleg: die Liste ist unvollstaendig, der #2678-Prüfungstor
    „nicht nachweislich lokal“ bleibt. Der Beleg ohne Eintrag gilt nur fuer Rest-Funde
    (Rest ohne Git-Verknüpfung, Ordner weg, nur-Zweig-Fund) und liest die Grundkopie frisch
    (`git rev-parse --git-common-dir`), statt nur `os.access` zu fragen.
Nachbar: test_rest_lokal_belegt_ohne_orca_eintrag_bei_fremdhost (tests/test_orca_ticket_4614_langpfad.py:1312, T32) · nur dieser fängt: ein NORMALES, registriertes Werkstück (`.git` da, kein Rest) ohne Orca-Eintrag bei ausgelassenem Fremdhost wird geräumt, obwohl die Liste unvollständig ist; T32 deckt nur Rest-Funde (Rest, Ordner weg), die weiter lokal belegt bleiben

    Rueckverfolgung: tests/test_orca_ticket_4614_schutz.py::test_lokal_beleg_nur_fuer_reste
    | Code-Review cr-fc73d4538499-437d1c0-3 (_runtime/router/pruef_funde_vorschlag.md,
    Abschnitt „Offen, trifft zu“) | „gibt auch normalen Werkstücken ohne Orca-Eintrag den
    lokalen Beleg“"""
    w = Welt(tmp_path / "tcr1", monkeypatch, langdatei=False)
    w.wt_entry = False                       # normales Werkstueck, kein Orca-Eintrag
    monkeypatch.setattr(w, "orca", _mit_fremdhost(w))
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b.urteil == "raeumbar", (b.urteil, b.unsauber)
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "nicht nachweislich lokal" in text, text
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_zweig_in_anderem_worktree_nichts_geaendert(tmp_path, monkeypatch, capsys):
    """Ist der Werkstück-Zweig an einem ANDEREN Pfad ausgecheckt, bricht die Prüfung vor jeder
    Wirkung ab (Vorschau und Wirklauf, „nichts geaendert“) - vorher meldete die Vorschau
    „räumbar“, der Wirklauf schloss das Ticket und scheiterte erst am `git branch -D`.
Nachbar: test_rest_ordner_weg_zweig_da (tests/test_orca_ticket_4614_langpfad.py:475, T12) · nur dieser fängt: der Ordner-weg-Fund mit Zweig, der an einem anderen Pfad ausgecheckt ist, gilt als räumbar und scheitert erst beim branch -D nach Schließen; T12 prueft denselben Fund ohne zweiten Worktree (Zweig nirgends ausgecheckt) und räumt weiter

    Rueckverfolgung: tests/test_orca_ticket_4614_schutz.py::test_zweig_in_anderem_worktree_nichts_geaendert
    | Code-Review cr-037af0480bd4-81fe178-3 (_runtime/router/pruef_funde_vorschlag.md,
    Abschnitt „Offen, trifft zu“) | „Ist der Zweig an einem anderen Pfad ausgecheckt, meldet
    die Vorschau ‚räumbar'“"""
    w = Welt(tmp_path / "tcr2", monkeypatch, langdatei=False)
    w.baue_ordner_weg()
    anderer = w.root / "anderer-wt"
    _git_direct(w.haupt, "worktree", "add", str(anderer), w.wt_branch)
    assert "worktree" in _git_direct(w.haupt, "worktree", "list", "--porcelain").stdout

    # Vorschau: Abbruch mit dem neuen Urteil, Ticket bleibt offen, nichts geaendert.
    assert w.lauf("--pruefen", "--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "in anderem Worktree ausgecheckt" in text, text
    assert Path(anderer).as_posix() in text
    assert w.zweig_da() and w.steuer.exists() and not w.wt.exists()
    assert w.wt_rm_aufrufe() == []

    # Wirklauf: derselbe Abbruch vor jeder Wirkung; Ticket, Zweig, zweiter Worktree bleiben.
    assert w.lauf("--hans-wort", "ja") == 1
    text2 = "".join(capsys.readouterr())
    assert "in anderem Worktree ausgecheckt" in text2, text2
    assert w.zweig_da() and w.steuer.exists() and anderer.exists()
    assert w.wt_rm_aufrufe() == []


def test_orca_rest_ohne_handgriff_bei_ruhen_und_verworfen(tmp_path, monkeypatch):
    """Die Tafel-Handgriff-Zeile fuer „Eintrag nach rm noch da oder Gegenlesung unvollstaendig“
    bleibt auf den Werkstück-Weg beschraenkt: die Aufrufer `_verworfen_ohne_ordner`
    (vorbereitet „Ticket zu, Zweig gesichert“) und `ruhen` („Marke ab, Zweig gesichert“)
    brechen wie auf origin/main ohne Tafel-Zeile ab. Die „Orca verweigert rm“-Zeile bleibt in
    allen Wegen; der tote Nach-Check im Werkstück-Weg ist entfernt (die Zeile dort kommt aus
    `_orca_rest_raeumen`).
Nachbar: test_werkstueck_orca_rm_verweigert_handgriff (tests/test_orca_ticket_4614_langpfad.py:642, T19) · nur dieser fängt: der ruhen-/verworfen-Aufrufer von `_orca_rest_raeumen` legt bei „Eintrag nach rm noch da“ eine Tafel-Handgriff-Zeile an, obwohl derselbe Befehl fortsetzt; T19 prueft nur den Werkstück-Weg, in dem die Zeile bleiben muss

    Rueckverfolgung: tests/test_orca_ticket_4614_schutz.py::test_orca_rest_ohne_handgriff_bei_ruhen_und_verworfen
    | Code-Review cr-d6215bdd48c4-437d1c0-5 (_runtime/router/pruef_funde_vorschlag.md,
    Abschnitt „Offen, trifft zu“) | „schreibt die Handgriff-Zeile jetzt auch für
    `_verworfen_ohne_ordner` und `ruhen`“"""
    # (a) ruhen-/verworfen-Aufrufer: Abbruch OHNE Tafel-Zeile (Stand origin/main).
    handgriffe = _handgriffe_abfangen(monkeypatch)
    w = Welt(tmp_path / "tcr3a", monkeypatch, langdatei=False)
    w.wt_rm_ohne_wirkung = True              # rm laeuft durch, Gegenlesung zeigt den Eintrag
    with pytest.raises(ot.Abbruch) as exc:
        ot._orca_rest_raeumen(w, NR, {"id": w.wt_id}, vorbereitet="Marke ab, Zweig gesichert")
    assert "Orca-Eintrag nach rm noch da" in str(exc.value)
    assert handgriffe == [], handgriffe

    # (b) „Orca verweigert rm“: Tafel-Zeile bleibt auch beim ruhen-/verworfen-Aufrufer.
    w2 = Welt(tmp_path / "tcr3b", monkeypatch, langdatei=False)
    w2.wt_rm_verweigert = True
    handgriffe2 = _handgriffe_abfangen(monkeypatch)
    with pytest.raises(ot.Abbruch) as exc2:
        ot._orca_rest_raeumen(w2, NR, {"id": w2.wt_id}, vorbereitet="Ticket zu, Zweig gesichert")
    assert "Orca verweigert rm" in str(exc2.value)
    assert handgriffe2 and any("orca worktree rm" in " ".join(h) for h in handgriffe2)

    # (c) Werkstück-Weg: Tafel-Zeile fuer „Eintrag nach rm noch da“ bleibt (Ende-zu-Ende: T19b).
    w3 = Welt(tmp_path / "tcr3c", monkeypatch, langdatei=False)
    w3.wt_rm_ohne_wirkung = True
    handgriffe3 = _handgriffe_abfangen(monkeypatch)
    with pytest.raises(ot.Abbruch):
        ot._orca_rest_raeumen(w3, NR, {"id": w3.wt_id},
                              vorbereitet="Werkstück-Ordner und Zweig geräumt", tafel_nach_rm=True)
    assert handgriffe3 and any("Orca-Eintrag nach rm noch da" in " ".join(h) for h in handgriffe3)


def _rm_meldet_unbekannt(w, monkeypatch, *, austragen=True, gekuerzt=False, ablauf=None):
    """Attrappe: `orca worktree rm` des Werkstueck-Eintrags scheitert in der Orca-Fehlerform
    (`w.selektor_fehler_code`); `austragen` = Orca hat den Eintrag dabei nicht mehr."""
    orca = w.orca

    def ersatz(*args):
        if args[:3] == ("worktree", "rm", "--worktree") and args[3] == "id:" + w.wt_id:
            w.orca_calls.append(("orca", *args))
            if austragen:
                w.wt_entry = False
            w._selektor_unbekannt(args[3])
        daten = orca(*args)
        if args[:2] == ("worktree", "list"):
            if ablauf is not None:
                ablauf.append("gegenlesung")
            daten["truncated"] = gekuerzt
        return daten

    monkeypatch.setattr(w, "orca", ersatz)


def test_rest_eintrag_von_orca_selbst_ausgetragen_raeumt_weiter(tmp_path, monkeypatch, capsys):
    """Orca hat den Eintrag selbst ausgetragen, der Ordner ist weg: `ende` raeumt im selben Lauf
    weiter; beim `ruhen`-Aufruf laeuft der Wirkungs-Merker erst nach der Gegenlesung.
    Nachbar: test_werkstueck_orca_eintrag_ausgetragen; nur dieser faengt: `rm` meldet `selector_not_found` und der Lauf bricht ab.
    Rueckverfolgung: tests/test_orca_ticket_4614_schutz.py::test_rest_eintrag_von_orca_selbst_ausgetragen_raeumt_weiter
    | Uebergabe #3023, issuecomment-8284003113 | „Ist der Ordner weg und kennt Orca den Eintrag nicht mehr, gilt er als ausgetragen, und `ende` räumt weiter.“
    """
    handgriffe = _handgriffe_abfangen(monkeypatch)
    w = Welt(tmp_path / "ende", monkeypatch, langdatei=False)
    _rm_meldet_unbekannt(w, monkeypatch)
    assert w.lauf("--hans-wort", "ja") == 0, "".join(capsys.readouterr())
    assert len(w.wt_rm_aufrufe()) == 1
    assert not w.wt.exists() and not w.zweig_da() and not w.steuer.exists()
    assert w.steuer_entry is False
    assert handgriffe == []

    w2 = Welt(tmp_path / "ruhen", monkeypatch, langdatei=False)
    w2.baue_ordner_weg()
    eintrag = next(e for e in w2._entries() if e["id"] == w2.wt_id)
    ablauf = []
    _rm_meldet_unbekannt(w2, monkeypatch, ablauf=ablauf)
    ot._orca_rest_raeumen(w2, NR, eintrag, vorbereitet="Marke ab, Zweig gesichert",
                          arbeitet=lambda: None, nach_rm=lambda: ablauf.append("wirkung"))
    assert ablauf == ["gegenlesung", "wirkung"]
    assert handgriffe == []


@pytest.mark.parametrize("fall", ["anderer_code", "ordner_steht", "noch_in_liste",
                                  "liste_unvollstaendig", "fremder_rechner"])
def test_rest_eintrag_unbekannt_bricht_sonst_weiter_ab(tmp_path, monkeypatch, fall):
    """Jeder andere Stand bleibt Abbruch ohne Wirkungs-Merker.
    Nachbar: test_werkstueck_orca_rm_verweigert_handgriff; nur dieser faengt: eine echte Verweigerung oder ein unklarer Stand gilt als ausgetragen.
    Rueckverfolgung: tests/test_orca_ticket_4614_schutz.py::test_rest_eintrag_unbekannt_bricht_sonst_weiter_ab
    | Uebergabe #3023, issuecomment-8284003113 | „Alle anderen Orca-Fehler brechen weiter laut ab.“
    """
    _handgriffe_abfangen(monkeypatch)
    w = Welt(tmp_path / fall, monkeypatch, langdatei=False)
    if fall != "ordner_steht":
        w.baue_ordner_weg()
    eintrag = next(e for e in w._entries() if e["id"] == w.wt_id)
    if fall == "anderer_code":
        w.selektor_fehler_code = "runtime_error"
    if fall == "fremder_rechner":
        eintrag = dict(eintrag, hostId="runtime:fremder-host")
    _rm_meldet_unbekannt(w, monkeypatch, austragen=fall != "noch_in_liste",
                         gekuerzt=fall == "liste_unvollstaendig")
    wirkungen = []
    with pytest.raises(ot.Abbruch):
        ot._orca_rest_raeumen(w, NR, eintrag, nach_rm=lambda: wirkungen.append("wirkung"))
    assert wirkungen == []


def test_zweig_quelle_papier_und_werkstueck_je_ein_fund(tmp_path, monkeypatch):
    """T35/L5: Papier-Grundkopie liegt ausserhalb der Ablage; nur Werkstueck wird gefunden.
    Nachbar: test_zweig_ohne_ordner_und_eintrag_gefunden; nur dieser baut echten Papier-Ort.
    Rueckverfolgung: Auftrag L5 | „Werkstück-Zweig wird gefunden, Papier-Zweig läuft über die eigene Meldung“
    """
    w = Welt(tmp_path / "t35", monkeypatch, langdatei=False)
    papier_haupt, _papier_zweig = _papier_grundkopie(w)
    wurzeln = {ot.norm(w.haupt): "repo-werkstueck", ot.norm(papier_haupt): "repo-papier"}
    funde = ot.zweig_werkstuecke(w, NR, repo_wurzeln=wurzeln, steuer_repo=w.steuer)
    papier_pfad = ts.papier_pfad(NR)
    assert set(funde) == {ot.norm(w.wt)}, funde
    assert funde[ot.norm(w.wt)][1] == ZWEIG
    assert not (w.ablage / ts.PAPIER_PROJEKT / '_haupt').exists()
    assert w.rolle_von(NR, papier_pfad) == "papier"
    assert w.rolle_von(NR, w.wt) == "werkstueck"


@pytest.mark.parametrize("belegt", [True, False])
def test_fern_vorschau_rest_ohne_orca_eintrag(tmp_path, monkeypatch, belegt):
    """Fern-Vorschau eines Rests ohne Orca-Eintrag braucht den lokalen Beleg.
    Nachbar: test_vorschau_rest_orca_kennt_pfad_nicht_raeumbar; nur dieser faengt: fern_beenden_vor_ort verliert den lokalen Beleg bei der abschliessenden Sitzungslesung (selector_not_found).
    Rueckverfolgung: Code-Review cr-bfa66d39810a-97f945c-1 | „so the new `selector_not_found` fallback in `sitzungen_im` never runs“
    """
    w = Welt(tmp_path / str(belegt), monkeypatch, langdatei=False)
    w.omitted_hosts = ["runtime:fremder-host"]
    monkeypatch.setattr(w, "orca", _mit_fremdhost(w))
    w.baue_rest()
    w.wt_entry = False
    if not belegt:
        # Belegverlust vor der letzten Fern-Lesung: kein Ersatz ohne positiven Nachweis.
        original = ot.pruefen

        def pruefen(*args, **kwargs):
            b = original(*args, **kwargs)
            monkeypatch.setattr(ot, "werkstueck_lokal_belegt", lambda *a: False)
            return b

        monkeypatch.setattr(ot, "pruefen", pruefen)
    if belegt:
        text = ot.fern_beenden_vor_ort(w, NR, "ja", True)
        assert "nur geprueft" in text
    else:
        with pytest.raises(ot.Abbruch, match="omittedHostIds"):
            ot.fern_beenden_vor_ort(w, NR, "ja", True)
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.effects == []
