"""Tests `ticket_sitzung.py wieder` (W-WIEDEREINSTIEG-1 E1, Abnahmen A2, A4, A5, A16).

Kein Netz, kein echtes Git: `gh` und `git` werden ersetzt (`_gh`, `_wieder_git`), der Ordner ist ein tmp-Ordner.
"""
import contextlib
import importlib.util
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from _gh_kommentar_seiten import rest_antwort  # #5423: alte Ticket-Daten fuer neue REST-Naht.

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
NR = "42"
NOTIZ_ZEIT = "2026-11-02T10:00:00Z"
NOTIZ_EPOCHE = 1793613600            # 2026-11-02T10:00:00Z in Sekunden


def test_wieder_melder_meldet_im_ks_bau_ordner(tmp_path, monkeypatch, capsys):
    """B′6 Test 40: JSON-Nutzlast durch echten Melder, Textbeschaffung an Systemgrenze ersetzt."""
    import io
    from scripts import set_schalter, wurzeln
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
    monkeypatch.delenv("KS_WIEDER_STILL", raising=False)
    monkeypatch.setattr(wurzeln, "DEFAULT_MAIN_ROOT", str(tmp_path / "ks-bau/_haupt"))
    spec = importlib.util.spec_from_file_location("ksbau_wieder_schalter", set_schalter.__file__)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    spec = importlib.util.spec_from_file_location("ksbau_wieder_melder", SKRIPTE / "hooks/wieder_melder.py")
    melder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(melder)
    monkeypatch.setattr(melder, "ticket_kennung_aus_cwd", probe.ticket_kennung_aus_cwd)
    monkeypatch.delenv(melder.STILL_ENV, raising=False)
    aufrufe = []
    def hole_text(cwd):
        aufrufe.append(cwd)
        return "Wieder: Probe 9102"
    monkeypatch.setattr(melder, "hole_text", hole_text)
    cwd = str(tmp_path / "Bau_System.worktrees/9102")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps({"cwd": cwd}).encode())))
    assert melder.main([]) == 0
    assert aufrufe == [cwd]
    assert "Wieder: Probe 9102" in capsys.readouterr().out
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(
        json.dumps({"cwd": str(tmp_path / "fremd")}).encode())))
    assert melder.main([]) == 0
    assert aufrufe == [cwd]
    assert capsys.readouterr().out == ""


def _modul():
    spec = importlib.util.spec_from_file_location("ticket_sitzung_wieder_test", SKRIPTE / "ticket_sitzung.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _kommentar(body, autor="mini", datum="2026-11-02T09:00:00Z"):
    return {"author": {"login": autor}, "body": body, "createdAt": datum}


class Welt:
    """Ersetzt gh und git fuer `wieder`; zaehlt die gh-Aufrufe."""

    def __init__(self, ts, ordner):
        self.ts, self.ordner = ts, ordner
        self.body = ""
        self.kommentare = []
        self.gh_fehler = None
        self.gh_aufrufe = []
        self.commit_zeiten = []
        self.status = " M a.py\n?? b.py\n"
        self.zaehlung = "4\t2\n"                       # hinter, vor (rev-list --left-right origin/main...HEAD)
        self.tafel = ({"body": "", "comments": []}, None)   # Halte-Tafel: eigener Abruf, nicht _gh

    def gh(self, *args, **kw):
        self.gh_aufrufe.append((args, kw))
        if self.gh_fehler:
            sys.exit("ABBRUCH: `gh issue view` ohne Antwort nach 8 s (Netz?). Nichts angelegt." if self.gh_fehler == "zeit"
                     else "ABBRUCH: `gh issue view` fehlgeschlagen: %s Nichts angelegt." % self.gh_fehler)
        return json.dumps({"body": self.body, "comments": self.kommentare})

    def git(self, wo, *args):
        if args[0] == "rev-parse":
            return str(self.ordner) + "\n"
        if args[0] == "status":
            return self.status
        if args[0] == "rev-list":
            return self.zaehlung
        if args[0] == "log":
            return "".join("%d\n" % z for z in self.commit_zeiten)
        raise AssertionError(args)

    def rolle(self, name):
        if name is None:
            (self.ordner / "Auftrag.md").write_text("# Auftrag zu Ticket #%s: T\n\n## Ziel\nx\n" % NR, encoding="utf-8")
        else:
            (self.ordner / "Auftrag.md").write_text(
                "# Auftrag zu Ticket #%s: T\n\n## Ziel\nx\n\n## Rolle\n%s\n\n## Erster Schritt\nx\n"
                % (NR, self.ts.ROLLE_ANFANG[name] % NR + self.ts.ROLLE_SCHLUSS), encoding="utf-8")

    def lauf(self, capsys, *argv):
        rc = self.ts.main(["wieder", *argv])
        return rc, capsys.readouterr().out


@pytest.fixture
def welt(tmp_path, monkeypatch):
    ts = _modul()
    # GL-26/E4: `wieder` legt den Tafel-Zwischenspeicher im gemeinsamen Ablage-Ordner an
    # (conftest: tmp_path/ablage_zustand), nie im Ticket-Ordner. Der Ticket-Ordner ist darum ein
    # eigener Unterordner; sonst waere "ablage_zustand" ein Eintrag IM Ticket-Ordner des Tests.
    ticket_ordner = tmp_path / "ticket"
    ticket_ordner.mkdir()
    w = Welt(ts, ticket_ordner)
    # #5711: nie echte Werkstuecke. Nur `_ablage` des geladenen Moduls, nicht KS_FREMD_ABLAGE: die Umgebung
    # wuerde auch die Vorwaermung umlenken, deren Warnung dann vor `Wieder:` stuende.
    monkeypatch.setattr(ts, "_ablage", lambda: tmp_path / "fremd_ablage")
    monkeypatch.setattr(ts, "_gh", w.gh)
    # #5423: neue gemeinsame Netznaht; ts._gh bleibt die dynamisch ersetzbare Test-Attrappe.
    def rest(args, zeit, eingabe=None):
        try:
            roh = ts._gh(*args, zeit=zeit)
        except SystemExit as exc:
            return None, str(exc.code)
        try:
            return json.dumps(rest_antwort(args, json.loads(roh))), None
        except ValueError:
            return roh, None
    # #5615: der Vorfahren-Abruf nutzt dieselbe Netznaht; hier immer "kein Eltern-Ticket".
    ohne_eltern = json.dumps({"data": {"repository": {"eigen": {"parent": None}, "planer": None}}})
    monkeypatch.setattr(ts.halte_tafel, "_gh", lambda args, zeit, eingabe=None: (
        (ohne_eltern, None) if "graphql" in args and any("eigen:" in a for a in args)
        else rest(args, zeit, eingabe)))
    from types import SimpleNamespace
    monkeypatch.setattr(ts.halte_tafel, "time", SimpleNamespace(monotonic=lambda: 0.0))
    monkeypatch.setattr(ts, "_wieder_git", w.git)
    monkeypatch.setattr(ts.halte_tafel, "tafel_lesen", lambda zeit=None: w.tafel)
    monkeypatch.setattr(ts, "_ticket_nr_aus_ordner", lambda cwd: NR)
    w.rolle("ticket")
    return w


# --- Form und Grundverhalten ------------------------------------------------------------------------------

def test_erste_marke_rolle_und_ordner(welt, capsys):
    welt.rolle("planer")
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0
    assert out.startswith("Wieder: ticket-42 · Rolle dieses Ordners: Planer\n") and "Selbstlauf" not in out
    assert "Ordner: 2 Dateien geändert · 2 Commits vor origin/main · 4 hinter" in out
    assert "Lesepflicht vor der ersten Antwort: .opencode/agent/ks-steuer.md, dann python scripts/ticket_sitzung.py wieder" in out


def test_lesepflicht_je_rolle(welt, monkeypatch, capsys):
    kurz = ("Lesepflicht vor der ersten Antwort: .opencode/agent/ks-steuer.md, "
            "dann python scripts/ticket_sitzung.py wieder")
    voll = "Lesepflicht vor der ersten Antwort: .opencode/agent/ks-steuer.md"
    welt.rolle("ticket")
    out = welt.lauf(capsys, "--kurz")[1]
    assert ("Lesepflicht vor der ersten Antwort: .opencode/agent/ks-ticket.md, "
            "dann python scripts/ticket_sitzung.py wieder") in out
    assert "ks-steuer" not in out and "Als Erstes" not in out
    welt.rolle("manager")
    out = welt.lauf(capsys, "--kurz")[1]
    assert kurz in out and "Als Erstes" not in out
    welt.rolle("planer")
    out = welt.lauf(capsys, "--kurz")[1]
    assert kurz in out and "Als Erstes" not in out
    monkeypatch.setattr(welt.ts, "_lage_text", lambda nr: ("l", None))
    for rolle in ("planer", "manager"):
        welt.rolle(rolle)
        zeilen = welt.lauf(capsys)[1].splitlines()
        assert zeilen.index(voll) < zeilen.index("Lage:")
        assert ", dann python scripts/ticket_sitzung.py wieder" not in "\n".join(zeilen)
    welt.rolle("ticket")
    voll_ticket = welt.lauf(capsys)[1]
    assert "Lesepflicht vor der ersten Antwort: .opencode/agent/ks-ticket.md" in voll_ticket.splitlines()
    assert "ks-steuer" not in voll_ticket


def test_ausserhalb_eines_ticket_ordners_eine_zeile_exit_0(tmp_path, monkeypatch, capsys):
    ts = _modul()
    monkeypatch.chdir(tmp_path)
    assert ts.main(["wieder", "--kurz"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and out[0].startswith("Wieder: kein Ticket-Ordner")


def test_schreibt_nichts_und_liest_den_stand_mit_einer_gh_abfrage(welt, capsys):
    vorher = sorted(p.name for p in welt.ordner.iterdir())
    inhalt = (welt.ordner / "Auftrag.md").read_bytes()
    welt.kommentare = [_kommentar("## Stand 2026-11-02\nDas ist der Stand.", datum=NOTIZ_ZEIT)]
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and "Das ist der Stand." in out
    assert sorted(p.name for p in welt.ordner.iterdir()) == vorher
    assert (welt.ordner / "Auftrag.md").read_bytes() == inhalt
    # #5423: explizite Aufruf-Form jetzt Kopf + Seite statt einer seriellen issue-view-Lesung.
    assert len(welt.gh_aufrufe) == 2
    assert {args[1].split("/issues/")[1] for args, _ in welt.gh_aufrufe} == {NR, NR + "/comments?per_page=100&page=1"}
    # #5423/V7: erster Einzelaufruf jetzt 2,5 s statt voller 8-s-Gesamtfrist.
    assert all(args[0] == "api" and kw == {"zeit": 2.5} for args, kw in welt.gh_aufrufe)


def test_vollform_gh_abfrage_ohne_8s_grenze(welt, monkeypatch, capsys):
    welt.rolle("manager")
    monkeypatch.setattr(welt.ts, "_lage_text", lambda nr: ("l", None))
    lesung = welt.ts.halte_tafel.ticket_mit_kommentaren_lesen
    gesamtfristen = []

    def lesen(nr, **kwargs):
        gesamtfristen.append(kwargs["zeit"])
        return lesung(nr, **kwargs)

    monkeypatch.setattr(welt.ts.halte_tafel, "ticket_mit_kommentaren_lesen", lesen)
    rc, out = welt.lauf(capsys)
    assert rc == 0 and "Lage:\nl" in out
    assert gesamtfristen == [welt.ts.GH_ZEITLIMIT]
    # #5423/V7: auch bei 60-s-Gesamtfrist gilt die neue 2,5-s-Grenze fuer den ersten Versuch.
    assert all(kw == {"zeit": 2.5} for _, kw in welt.gh_aufrufe)


def test_gh_zeitparameter_an_gh(monkeypatch):
    ts = _modul()
    gesehen = []

    def fake_run(cmd, **kw):
        gesehen.append(kw["timeout"])
        return type("P", (), {"returncode": 0, "stdout": "{}", "stderr": ""})()

    monkeypatch.setattr(ts.subprocess, "run", fake_run)
    ts._gh("issue", "view", "1")
    ts._gh("issue", "view", "1", zeit=8)
    assert gesehen == [ts.GH_ZEITLIMIT, 8]


# --- A2: nichts aus Loesch-Liste B -----------------------------------------------------------------------

def test_a2_quelle_nennt_die_loesch_liste_nicht():
    text = (SKRIPTE / "ticket_sitzung.py").read_text(encoding="utf-8")
    for name in ("reno" + "_orient", "session_briefing", "session_bausteine"):
        assert name not in text


def test_a2_laeuft_bei_gesperrtem_import_des_frueheren_orient_skripts(welt, monkeypatch, capsys):
    for name in ("reno" + "_orient", "session_briefing", "session_bausteine"):
        monkeypatch.setitem(sys.modules, name, None)       # `import <name>` wirft ImportError
    welt.rolle("planer")
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and out.startswith("Wieder: ticket-42 · Rolle dieses Ordners: Planer")


def test_a2_ausfall_der_lage_wird_laut_genannt_und_wieder_laeuft_weiter(welt, monkeypatch, capsys):
    welt.rolle("manager")
    monkeypatch.setattr(welt.ts, "_lage_text", lambda nr: (None, "gh issue list fehlgeschlagen"))
    rc, out = welt.lauf(capsys)
    assert rc == 0 and out.startswith("Wieder: ticket-42 · Rolle dieses Ordners: Manager")
    assert "Lage: nicht gelesen (gh issue list fehlgeschlagen)" in out
    assert _tafel_zeilen(out) == ["Halte-Tafel: alle an"]


def test_vollform_mini_liest_lage_der_eigenen_nummer(welt, monkeypatch, capsys):
    welt.rolle("planer")
    nummern = []
    monkeypatch.setattr(welt.ts, "_lage_text", lambda nr: (nummern.append(nr), ("baum", None))[1])
    assert welt.lauf(capsys)[0] == 0
    assert nummern == [NR]


# --- A4: fehlende Stand-Notiz, Commit-Warnung ---------------------------------------------------------------

@pytest.mark.parametrize("rolle", ["manager", "planer", "ticket"])
def test_a4_ohne_notiz_steht_die_zeile_auf_jeder_ebene_auch_ohne_commits(welt, capsys, rolle):
    welt.rolle(rolle)
    welt.zaehlung = "0\t0\n"
    welt.commit_zeiten = []
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and "keine Stand-Notiz am Ticket" in out
    assert "⚠" not in out


def test_a4_commit_warnung_nur_in_der_ticket_sitzung_nach_committer_datum(welt, capsys):
    welt.kommentare = [_kommentar("## Stand 2026-11-02\nx", datum=NOTIZ_ZEIT)]
    # zwei Commits nach der Notiz (Committer-Datum, so auch nach `commit --amend`), einer davor
    welt.commit_zeiten = [NOTIZ_EPOCHE + 60, NOTIZ_EPOCHE + 3600, NOTIZ_EPOCHE - 60]
    welt.rolle("ticket")
    out = welt.lauf(capsys, "--kurz")[1]
    assert "⚠ 2 Commits nach der letzten Stand-Notiz; der Stand kann veraltet sein." in out
    assert "keine Stand-Notiz am Ticket" not in out
    for rolle in ("manager", "planer"):
        welt.rolle(rolle)
        assert "⚠" not in welt.lauf(capsys, "--kurz")[1]


def test_a4_ein_commit_im_singular_und_keine_warnung_ohne_neuere_commits(welt, capsys):
    welt.kommentare = [_kommentar("## Stand x", datum=NOTIZ_ZEIT)]
    welt.commit_zeiten = [NOTIZ_EPOCHE + 1]
    assert "⚠ 1 Commit nach der letzten Stand-Notiz" in welt.lauf(capsys, "--kurz")[1]
    welt.commit_zeiten = [NOTIZ_EPOCHE - 1]
    assert "⚠" not in welt.lauf(capsys, "--kurz")[1]


@pytest.mark.parametrize("kopf", ["## Stand 2026-11-02", "##Stand", "**Stand 2026-11-02**", "Stand: erledigt", "Stand"])
def test_notiz_erkennt_strenge_und_freie_form(welt, capsys, kopf):
    welt.kommentare = [_kommentar(kopf + "\nrest", datum=NOTIZ_ZEIT)]
    out = welt.lauf(capsys, "--kurz")[1]
    assert "keine Stand-Notiz am Ticket" not in out and "Stand (#42, mini, 2026-11-02)" in out


@pytest.mark.parametrize("kopf", ["Standard ist so", "Der Stand ist gut", "### Stand", "Wartet auf Hans: nichts"])
def test_andere_erste_zeilen_sind_keine_notiz(welt, capsys, kopf):
    welt.kommentare = [_kommentar(kopf)]
    assert "keine Stand-Notiz am Ticket" in welt.lauf(capsys, "--kurz")[1]


def test_ohne_notiz_dient_der_abschnitt_stand_im_ticket_text_als_stand(welt, capsys):
    welt.body = "## Ziel\nx\n\n## Stand\nHalb fertig.\n\n## Anderes\ny"
    out = welt.lauf(capsys, "--kurz")[1]
    assert "Halb fertig." in out and "y" not in out.split("Halb fertig.")[1].split("Wartet")[0]
    assert "keine Stand-Notiz am Ticket" in out


def test_wieder_behaelt_node_kennung_fuer_die_historie(welt, monkeypatch, capsys):
    from test_wartet_marke import _e3_welt
    ticket, antwort, _, _ = _e3_welt()
    kommentar = ticket["comments"][0]
    aufrufe = []

    def rest(args, zeit, eingabe=None):
        if "/comments?" not in args[1]:
            return json.dumps({"body": ticket["body"], "comments": 1}), None
        return json.dumps([{"id": 1234567890, "node_id": "IC_nichts", "body": kommentar["body"],
                            "created_at": kommentar["createdAt"], "user": kommentar["author"],
                            "html_url": "https://example.test/#issuecomment-1234567890"}]), None

    def gh(*args, **kwargs):
        assert args[:2] == ("api", "graphql")
        aufrufe.append(args)
        # Die Systemgrenze akzeptiert nur die echte Node-Form, nicht die REST-Zahl.
        if "kommentar=IC_nichts" not in args:
            return json.dumps({"errors": [{"message": "Node nicht gefunden"}]})
        return json.dumps(antwort)

    monkeypatch.setattr(welt.ts.halte_tafel, "_gh", rest)
    monkeypatch.setattr(welt.ts, "_gh", gh)
    daten, grund = welt.ts._wieder_ticket_lesen(NR, kurz=False)
    assert grund is None
    assert daten["comments"][0]["id"] == "IC_nichts"
    rc, text = welt.lauf(capsys)
    assert rc == 0 and "Neue Frage" in text
    assert len(aufrufe) == 1 and "kommentar=IC_nichts" in aufrufe[0]


def test_wartet_auf_hans_aus_dem_text(welt, capsys):
    welt.body = "## Wartet auf Hans\nGo fuer E2\n"
    assert "Wartet auf Hans: Abschnitt 'Wartet auf Hans' im Ticket-Text: Go fuer E2" in welt.lauf(capsys, "--kurz")[1]


# --- A5: Rolle, nie geraten --------------------------------------------------------------------------------

@pytest.mark.parametrize("rolle,name", [("manager", "Manager"), ("planer", "Planer"), ("ticket", "Ticket-Sitzung")])
def test_a5_rolle_wird_aus_dem_abschnitt_gelesen(welt, capsys, rolle, name):
    welt.rolle(rolle)
    assert "Rolle dieses Ordners: %s" % name in welt.lauf(capsys, "--kurz")[1]


def test_a5_ohne_abschnitt_rolle_nicht_eingetragen_mit_befehl_ohne_geratene_rolle(welt, capsys):
    welt.rolle(None)
    out = welt.lauf(capsys, "--kurz")[1]
    assert out.startswith("Wieder: ticket-42 · Rolle nicht eingetragen\n") and "Selbstlauf" not in out
    assert "python scripts/orca_ticket.py auf 42 --rolle manager|planer|ticket" in out
    assert "alt: chef, mini" not in out
    assert "Rolle dieses Ordners" not in out and "Als Erstes" not in out and "Lesepflicht" not in out and "⚠" not in out


def test_t9_hinweis_rolle_nachtragen_neue_werte(welt, capsys):
    """E1e T8: der Hinweis nennt nur die neuen Werte, kein alter Zusatz."""
    welt.rolle(None)
    out = welt.lauf(capsys, "--kurz")[1]
    assert "--rolle manager|planer|ticket" in out
    assert "alt: chef, mini" not in out
    assert "--rolle chef|mini" not in out


def test_t8_alte_rollen_zeile_wird_planer(welt, capsys):
    """E1e: Alt-Wert entfernt, Gegentest T15: Waechter statt irrefuehrendem Nachtrag-Hinweis."""
    for anfang, name in (("Mini:", "Planer"), ("Chef:", "Manager")):
        (welt.ordner / "Auftrag.md").write_text(
            "# Auftrag zu Ticket #%s: T\n\n## Rolle\n%s Du führst dieses Ticket ... `gh issue view 1321 --comments`\n"
            "\n## Ziel\nx\n" % (NR, anfang), encoding="utf-8")
        out = welt.lauf(capsys, "--kurz")[1]
        assert "Rollen-Zeile veraltet: ‚%s‘ → ‚%s:‘" % (anfang, name) in out
        assert "sed -b -i" in out and str(welt.ordner / "Auftrag.md") in out
        assert "Rolle nicht eingetragen" not in out and "Rolle nachtragen:" not in out


def test_a5_ohne_auftragsdatei_ebenso(welt, capsys):
    (welt.ordner / "Auftrag.md").unlink()
    assert "Rolle nicht eingetragen" in welt.lauf(capsys, "--kurz")[1]


# --- Beispiel 5: Netz weg -------------------------------------------------------------------------------

@pytest.mark.parametrize("fehler", ["zeit", "no route to host"])
def test_beispiel5_netz_weg_rolle_und_ordner_kommen_trotzdem(welt, capsys, fehler):
    welt.rolle("planer")
    welt.gh_fehler = fehler
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0
    assert "Ticket nicht lesbar" in out
    assert "Rolle dieses Ordners: Planer" in out and "Ordner: 2 Dateien geändert" in out
    assert "keine Stand-Notiz am Ticket" not in out        # unlesbar ist nicht "keine Notiz"
    assert "Traceback" not in out


def test_unlesbare_gh_antwort_ist_nicht_lesbar_und_exit_0(welt, monkeypatch, capsys):
    monkeypatch.setattr(welt.ts, "_gh", lambda *a, **k: "kein json")
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and "Ticket nicht lesbar" in out


def test_git_ausfall_endet_lesbar(welt, monkeypatch, capsys):
    monkeypatch.setattr(welt.ts, "_wieder_git", lambda wo, *a: None)
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and "Ordner: nicht lesbar Dateien geändert · nicht lesbar Commits vor origin/main · nicht lesbar hinter" in out


def test_unerwarteter_fehler_ist_kein_traceback_und_exit_0(welt, monkeypatch, capsys):
    monkeypatch.setattr(welt.ts, "_rolle_lesen", lambda w: 1 / 0)
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and out.startswith("Wieder: nicht lesbar (ZeroDivisionError")


# --- A16: Kommentare seit der Notiz ----------------------------------------------------------------------

def test_a16_zwei_kommentare_nach_der_notiz_mit_verfasser_datum_erster_zeile(welt, capsys):
    welt.kommentare = [
        _kommentar("alt: vor der Notiz", autor="x", datum="2026-11-01T08:00:00Z"),
        _kommentar("## Stand 2026-11-02\nStand-Text", datum=NOTIZ_ZEIT),
        _kommentar("Hans' Frage: warum 8 s?\nzweite Zeile", autor="Hans-Henschel", datum="2026-11-02T11:00:00Z"),
        _kommentar("Antwort vom Mini\nmehr", autor="mini", datum="2026-11-03T08:30:00Z"),
    ]
    out = welt.lauf(capsys, "--kurz")[1]
    assert "Seit der Notiz: Hans-Henschel · 2026-11-02 · Hans' Frage: warum 8 s?" in out
    assert "Seit der Notiz: mini · 2026-11-03 · Antwort vom Mini" in out
    assert "vor der Notiz" not in out and "zweite Zeile" not in out
    assert out.count("## Stand 2026-11-02") == 1                    # die Notiz erscheint nicht doppelt


def test_a16_sieben_kommentare_nur_anzahl_und_befehl(welt, capsys):
    welt.kommentare = [_kommentar("## Stand x", datum=NOTIZ_ZEIT)] + [
        _kommentar("frage %d" % i, datum="2026-11-02T1%d:00:00Z" % i) for i in range(7)]
    out = welt.lauf(capsys, "--kurz")[1]
    assert "7 Kommentare seit der Notiz: `gh issue view 42 --comments`" in out
    assert "frage 0" not in out and "Seit der Notiz:" not in out


def test_a16_genau_fuenf_werden_gezeigt(welt, capsys):
    welt.kommentare = [_kommentar("## Stand x", datum=NOTIZ_ZEIT)] + [_kommentar("frage %d" % i) for i in range(5)]
    out = welt.lauf(capsys, "--kurz")[1]
    assert out.count("Seit der Notiz: mini") == 5 and "Kommentare seit der Notiz:" not in out


def test_a16_ohne_notiz_ueber_fuenf_nur_anzahl_und_befehl(welt, capsys):
    welt.kommentare = [_kommentar("frage %d" % i) for i in range(8)]
    out = welt.lauf(capsys, "--kurz")[1]
    assert "keine Stand-Notiz am Ticket" in out
    assert "8 Kommentare am Ticket: `gh issue view 42 --comments`" in out
    assert "frage 7" not in out and "Jüngste Kommentare:" not in out


def test_ohne_notiz_bis_fuenf_die_juengsten_mit_zeile(welt, capsys):
    welt.kommentare = [_kommentar("frage %d" % i) for i in range(5)]
    out = welt.lauf(capsys, "--kurz")[1]
    assert out.count("Jüngste Kommentare: mini") == 5


def test_a16_stand_notizen_erscheinen_nicht_als_kommentar_zeile(welt, capsys):
    welt.kommentare = [_kommentar("**Stand 2026-11-01**\nalt", datum="2026-11-01T08:00:00Z"),
                       _kommentar("**Stand 2026-11-02**\nneu", datum=NOTIZ_ZEIT),
                       _kommentar("danach")]
    out = welt.lauf(capsys, "--kurz")[1]
    assert out.count("Seit der Notiz:") == 1 and "Seit der Notiz: mini · 2026-11-02 · danach" in out
    assert "neu" in out and "Stand 2026-11-01" not in out


# --- Text-Grenze -------------------------------------------------------------------------------------

def test_text_kappt_nur_die_notiz_alle_uebrigen_zeilen_bleiben(welt, capsys):
    welt.rolle("ticket")
    welt.body = "## Wartet auf Hans\nGo fuer E2\n"
    welt.kommentare = [_kommentar("## Stand x\n" + ("lang " * 2000), datum=NOTIZ_ZEIT), _kommentar("Frage danach")]
    welt.commit_zeiten = [NOTIZ_EPOCHE + 60, NOTIZ_EPOCHE + 120]
    out = welt.lauf(capsys, "--kurz")[1].rstrip("\n")
    assert len(out) <= welt.ts.WIEDER_TEXT_MAX
    assert "… gekürzt, Rest: `gh issue view 42 --comments`" in out
    assert "Go fuer E2" in out and "Seit der Notiz: mini · 2026-11-02 · Frage danach" in out
    assert "Ordner: 2 Dateien geändert" in out
    assert "⚠ 2 Commits nach der letzten Stand-Notiz" in out


def test_kurze_notiz_wird_nicht_gekappt(welt, capsys):
    welt.kommentare = [_kommentar("## Stand x\nkurz", datum=NOTIZ_ZEIT)]
    assert "gekürzt" not in welt.lauf(capsys, "--kurz")[1]


def test_vollform_manager_liest_nur_eigenen_baum(welt, monkeypatch, capsys):
    """V-4: Manager wie Planer nur der eigene Baum; keine globalen Listen; eigene Halte-Tafel bleibt."""
    aufrufe = []
    monkeypatch.setattr(welt.ts, "_lage_text", lambda nr: (aufrufe.append(("lage", nr)), ("baum", None))[1])
    monkeypatch.setattr(welt.ts, "_hans_punkte", lambda: (aufrufe.append("hans"), ("Nichts", None))[1])
    monkeypatch.setattr(welt.ts, "_park_lauf", lambda: (aufrufe.append("park"), ("p", None))[1])
    welt.rolle("manager")
    rc, out = welt.lauf(capsys)
    assert rc == 0 and aufrufe == [("lage", NR)]
    assert "Lage:\nbaum" in out and _tafel_zeilen(out) == ["Halte-Tafel: alle an"]
    assert "Hans-Punkte" not in out and "Park-Wiedervorlage" not in out and "Wartet auf Hans (Marke" not in out
    for rolle, erwartet in (("planer", [("lage", NR)]), ("ticket", [])):
        aufrufe.clear()
        welt.rolle(rolle)
        welt.lauf(capsys)
        assert aufrufe == erwartet


def test_park_unterprozess_ohne_eigene_zeitgrenze(monkeypatch):
    ts = _modul()
    gesehen = {}

    def fake_run(cmd, **kw):
        gesehen.update(kw)
        return type("P", (), {"returncode": 0, "stdout": "ok\n", "stderr": ""})()

    monkeypatch.setattr(ts.subprocess, "run", fake_run)
    assert ts._park_lauf() == ("ok", None)
    assert "timeout" not in gesehen


def test_commit_pruefung_nicht_moeglich_wird_genannt(welt, monkeypatch, capsys):
    welt.kommentare = [_kommentar("## Stand x", datum=NOTIZ_ZEIT)]
    echt = welt.git
    monkeypatch.setattr(welt.ts, "_wieder_git", lambda wo, *a: None if a[0] == "log" else echt(wo, *a))
    assert "Commit-Prüfung nicht möglich" in welt.lauf(capsys, "--kurz")[1]


def test_git_aufrufe_ohne_eigene_zeitgrenze_und_fehler_lesbar(monkeypatch):
    ts = _modul()
    gesehen = []

    def fake_run(cmd, **kw):
        gesehen.append(kw)
        return type("P", (), {"returncode": 0, "stdout": "ok\n", "stderr": ""})()

    monkeypatch.setattr(ts.subprocess, "run", fake_run)
    assert ts._wieder_git(".", "status") == "ok\n"
    assert "timeout" not in gesehen[0]

    def kaputt(cmd, **kw):
        raise OSError("git fehlt")

    monkeypatch.setattr(ts.subprocess, "run", kaputt)
    assert ts._wieder_git(".", "status") is None


def test_lage_warnungen_von_stderr_stehen_nach_dem_lage_text(monkeypatch):
    ts = _modul()

    def fake_lage(args):
        print("#42 Ticket | offen")
        print("WARNUNG: `gh pr list` lieferte genau 2000 PRs - alte PRs koennen fehlen.", file=sys.stderr)
        return 0

    monkeypatch.setattr(ts, "cmd_lage", fake_lage)
    text, grund = ts._lage_text("42")
    assert grund is None
    assert text.splitlines() == ["#42 Ticket | offen",
                                 "WARNUNG: `gh pr list` lieferte genau 2000 PRs - alte PRs koennen fehlen."]


def test_hans_punkte_mit_limit_und_laute_meldung_bei_erreichen(monkeypatch):
    ts = _modul()
    aufrufe = []

    def gh(*args, **kw):
        aufrufe.append(args)
        n = ts.HANS_PUNKTE_LIMIT if len(aufrufe) == 2 else 2
        return json.dumps([{"number": i, "title": "t%d" % i} for i in range(n)])

    monkeypatch.setattr(ts, "_gh", gh)
    text, grund = ts._hans_punkte()
    assert grund is None and text == "#0 t0; #1 t1"
    assert "--limit" in aufrufe[0] and aufrufe[0][aufrufe[0].index("--limit") + 1] == "200"
    text, grund = ts._hans_punkte()
    assert text is None and "Limit erreicht (200 Tickets)" in grund


# --- Halte-Tafel-Zeile (SYS-HALTE-TAFEL-01 W-HT-2) -------------------------------------------------------

def _tafel_zeilen(out):
    return [z for z in out.splitlines() if z.startswith("Halte-Tafel:")]


def test_tafel_zeile_alle_an_in_kurz_und_voll(welt, capsys):
    for argv in (("--kurz",), ()):
        assert _tafel_zeilen(welt.lauf(capsys, *argv)[1]) == ["Halte-Tafel: alle an"]


def test_tafel_zeile_zeigt_abweichungen_und_ticket_vorrang(welt, capsys):
    welt.tafel = ({"body": "", "comments": [_kommentar("Halte-Tafel: h5=semi h7=aus")]}, None)
    welt.kommentare = [_kommentar("Halte-Tafel: start=aus, h5=aus")]
    assert _tafel_zeilen(welt.lauf(capsys, "--kurz")[1]) == [
        "Halte-Tafel: an: h4, beispiele, abschluss, sonstig, familien"
        " · aus: h5 (Ticket), h7, start (Ticket)"]


def test_tafel_zeile_nicht_lesbar_alle_an_mit_grund(welt, capsys):
    welt.tafel = (None, "gh ohne Antwort nach 8 s")
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0
    assert _tafel_zeilen(out) == ["Halte-Tafel: nicht lesbar, alle an (gh ohne Antwort nach 8 s)"]


def test_tafel_zeile_ticket_nicht_lesbar_bleibt_zeile(welt, capsys):
    welt.gh_fehler = "kaputt"
    welt.tafel = ({"body": "", "comments": [_kommentar("Halte-Tafel: h5=semi")]}, None)
    zeile = _tafel_zeilen(welt.lauf(capsys, "--kurz")[1])
    assert len(zeile) == 1 and zeile[0].startswith("Halte-Tafel: alle an") and "semi" not in zeile[0]
    assert "Ticket nicht lesbar, alle an (" in zeile[0] and "kaputt" in zeile[0]


def test_tafel_zeile_ueberlebt_die_kappung(welt, capsys):
    welt.kommentare = [_kommentar("## Stand x\n" + ("lang " * 2000), datum=NOTIZ_ZEIT)]
    out = welt.lauf(capsys, "--kurz")[1]
    assert "gekürzt" in out and _tafel_zeilen(out) == ["Halte-Tafel: alle an"]


def test_tafel_abruf_wirft_nie_aus_wieder(welt, monkeypatch, capsys):
    def kaputt(zeit=None):
        raise RuntimeError("boom")
    monkeypatch.setattr(welt.ts.halte_tafel, "tafel_lesen", kaputt)
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and "Halte-Tafel: nicht lesbar, alle an (RuntimeError: boom)" in out


# --- Starter-Zeile (E7.11k, #2678) ------------------------------------------------------------------------

def _auftrag_anhaengen(welt, *zeilen):
    datei = welt.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "".join(z + "\n" for z in zeilen), encoding="utf-8")


def _worktree_id(ordner):
    """worktreeId in Orcas Schreibweise fuer einen Ordner unter dem echten Ticket-Dach."""
    from scripts import set_schalter
    return "2b6b55b1::" + set_schalter.TICKET_DACH + ordner


@pytest.fixture
def orca(monkeypatch):
    """Ersetzt nur den Prozess der echten Orca-Naht; `antwort` ist `result` oder eine Ausnahme."""
    import orca_ticket
    stand = SimpleNamespace(antwort={"places": [{"worktreeId": _worktree_id("1839")}]}, aufrufe=[])

    def prozess(self, argv, cwd, erlaubt=(0,), zeit=None):
        stand.aufrufe.append((argv, zeit))
        if isinstance(stand.antwort, Exception):
            raise stand.antwort
        return SimpleNamespace(stdout=json.dumps({"ok": True, "result": stand.antwort}))

    monkeypatch.setattr(orca_ticket.Naht, "prozess", prozess)
    return stand


@pytest.mark.parametrize("zeilen, erwartet", [
    (("Starter: orca_session_id:abc-1", "Starter-Ticket: #1839"), "Starter: #1839 (orca_session_id:abc-1)"),
    ((), "Starter: nicht eingetragen"),
    (("Starter-Ticket: #1839",), "Starter: nicht eingetragen"),
    (("Starter: irgendwer",), "Starter: nicht eingetragen (Starter: ohne Kennung in Auftrag.md)"),
])
@pytest.mark.parametrize("argv", [("--kurz",), ()])
def test_starter_zeile_aus_der_datei_vor_der_lesepflicht(welt, orca, capsys, zeilen, erwartet, argv):
    _auftrag_anhaengen(welt, *zeilen)
    rc, out = welt.lauf(capsys, *argv)
    ausgabe = out.splitlines()
    assert rc == 0 and [z for z in ausgabe if z.startswith("Starter")] == [erwartet]
    stelle = ausgabe.index(erwartet)
    assert ausgabe[stelle + 1].startswith("Lesepflicht vor der ersten Antwort:")
    assert stelle > next(i for i, z in enumerate(ausgabe) if z.startswith("Ordner:"))
    assert orca.aufrufe == []                              # brauchbare Datei bzw. keine Id: keine Abfrage


@pytest.mark.parametrize("zusatz", [(), ("Starter-Ticket: #x",)])
def test_starter_ohne_nummer_in_der_datei_fragt_orca_genau_einmal(welt, orca, capsys, zusatz):
    _auftrag_anhaengen(welt, "Starter: orca_session_id:abc-1", *zusatz)
    vorher = (welt.ordner / "Auftrag.md").read_bytes()
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and "Starter: #1839 (orca_session_id:abc-1)" in out.splitlines()
    assert orca.aufrufe == [(["orca", "agent", "show", "orca_session_id:abc-1", "--json"], 1.3)]
    assert (welt.ordner / "Auftrag.md").read_bytes() == vorher


@pytest.mark.parametrize("antwort, grund", [
    (OSError("orca fehlt"), "orca fehlt"),
    (subprocess.TimeoutExpired("orca", 1.3), "Zeitgrenze 1.3 s"),
    ({"places": []}, "Orca-Antwort ohne places[].worktreeId"),
    ({"places": None}, "Orca-Antwort ohne places[].worktreeId"),
    ({"places": [{"workspace": "2678"}]}, "Orca-Antwort ohne places[].worktreeId"),
    ({"places": [{"worktreeId": "2b6b55b1::C:/anderswo"}]}, "nicht genau ein Ticket-Ordner"),
    ({"places": [{"worktreeId": _worktree_id("1839")}, {"worktreeId": _worktree_id("2847")}]},
     "nicht genau ein Ticket-Ordner"),
    ("text", "result ist str"),
])
def test_starter_abfrage_scheitert_nennt_grund_und_wieder_bleibt_vollstaendig(welt, orca, capsys, antwort, grund):
    orca.antwort = antwort
    _auftrag_anhaengen(welt, "Starter: orca_session_id:abc-1")
    rc, out = welt.lauf(capsys, "--kurz")
    zeile = next(z for z in out.splitlines() if z.startswith("Starter"))
    assert rc == 0 and zeile.startswith("Starter: orca_session_id:abc-1 (Nummer nicht bestimmbar: ")
    assert grund in zeile and "Lesepflicht vor der ersten Antwort:" in out
    assert len(orca.aufrufe) == 1


@pytest.mark.schwer(
    warum_nicht_leichter="echter Prozessbaum: nur so zeigt sich, ob `run` trotz Zeitgrenze an der vom Kind "
                         "offen gehaltenen Ausgabe haengt",
    zustaendig="#2678",
)
def test_starter_abfrage_kehrt_trotz_haengendem_kindprozess_zurueck(welt, tmp_path, monkeypatch):
    """Ersatz-Programm startet ein Kind, das die Ausgabe erbt, und haengt: nach der Grenze kommt die Zeile."""
    import orca_ticket
    pid_datei = tmp_path / "kind.pid"
    ersatz = tmp_path / "ersatz_orca.py"
    ersatz.write_text(
        "import subprocess, sys, time\n"
        "kind = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'],\n"
        "                        stdout=sys.stdout, stderr=sys.stderr)\n"
        f"open({str(pid_datei)!r}, 'w').write(str(kind.pid))\n"
        "time.sleep(20)\n", encoding="utf-8")
    monkeypatch.setattr(orca_ticket, "ORCA_BEFEHL", (sys.executable, str(ersatz)))
    _auftrag_anhaengen(welt, "Starter: orca_session_id:abc-1")
    try:
        beginn = time.monotonic()
        zeile = welt.ts._wieder_starter_zeile(welt.ordner)
        dauer = time.monotonic() - beginn
        assert zeile == "Starter: orca_session_id:abc-1 (Nummer nicht bestimmbar: Zeitgrenze 1.3 s)"
        assert pid_datei.exists() and dauer < 10          # weit unter den 20 s, die das Kind die Ausgabe haelt
    finally:
        if pid_datei.exists():
            with contextlib.suppress(OSError):
                os.kill(int(pid_datei.read_text()), signal.SIGTERM)


@pytest.mark.parametrize("fehler", [PermissionError("gesperrt"),
                                    UnicodeDecodeError("utf-8", b"\xff", 0, 1, "kaputt")])
def test_starter_zweites_lesen_scheitert_nur_die_starter_zeile_faellt_aus(welt, orca, monkeypatch, capsys, fehler):
    """`nachzug._starter` liest noch, der zweite Zugriff scheitert: die uebrige Wieder-Ausgabe bleibt."""
    import nachzug
    _auftrag_anhaengen(welt, "Starter: orca_session_id:abc-1", "Starter-Ticket: #1839")
    echt_starter, echt_lesen = nachzug._starter, Path.read_text

    def lesen(pfad, *a, **k):
        if pfad.name == "Auftrag.md":
            raise fehler
        return echt_lesen(pfad, *a, **k)

    def starter(ordner):
        ergebnis = echt_starter(ordner)
        monkeypatch.setattr(Path, "read_text", lesen)       # erst ab hier ist die Datei unlesbar
        return ergebnis

    monkeypatch.setattr(nachzug, "_starter", starter)
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and out.startswith("Wieder: ticket-42 · ")
    assert [z for z in out.splitlines() if z.startswith("Starter")] == [f"Starter: nicht lesbar (Auftrag.md: {fehler})"]
    assert "Ordner: " in out and "Lesepflicht vor der ersten Antwort:" in out
    assert orca.aufrufe == []


def test_starter_zeile_liest_was_auf_schreibt(welt, capsys):
    """Schreiber und Leser zusammen: die echten Setzer aus orca_ticket, dann `wieder`."""
    from scripts import orca_ticket as ot
    datei = welt.ordner / "Auftrag.md"
    ot.starter_setzen(datei, "abc-1")
    ot.starter_ticket_setzen(datei, "1839")
    ot.starter_setzen(datei, "abc-2")
    ot.starter_ticket_setzen(datei, "2847")
    assert datei.read_text(encoding="utf-8").count("Starter") == 2
    assert "Starter: #2847 (orca_session_id:abc-2)" in welt.lauf(capsys, "--kurz")[1].splitlines()

# #4834 (E1d): Parameter-IDs der Rollen-Tests tragen seit E1d die neuen Werte manager/planer statt chef/mini
# (alte IDs per Commit-Zeile Test-entfernt abgemeldet; die Faelle selbst bestehen weiter).


# --- Spiele-Wissen (SPIELE-BASIS-01 W2-1, #5711) ----------------------------------------------------------

SPIEL_ZEILE = ("Spiele-Wissen: Dieses Projekt ist ein Spiel. Vor dem Plan Basis-Abgleich nach "
               "regeln/bei-spiele-arbeit-spiel-spielidee-prototyp-engine/"
               "regel_spiele_wissen_abruf_2026-12-26_ticket-5711.md; Angebot, keine Sperre.")


def _spiel_welt(welt, monkeypatch, tmp_path, werkstuecke):
    """Werkstuecke {Projekt: Antwort von `git show origin/main:ks-projekt.json`} unter einer tmp-Ablage."""
    ablage = tmp_path / "ablage"
    ablage.mkdir(parents=True)
    monkeypatch.setattr(welt.ts, "_ablage", lambda: ablage.resolve())
    # Geprueft wird der `wieder`-Text; die Vorwaermung haengt am Zustand des Ordners, aus dem der Test laeuft.
    monkeypatch.setattr(welt.ts, "_erzeugnisse_vorwaermen", lambda ordner: True)
    for projekt in werkstuecke:
        (ablage / projekt / NR).mkdir(parents=True)

    def git(wo, *args):
        if args[0] == "show":
            assert args[1] == "origin/main:ks-projekt.json"
            antwort = werkstuecke[Path(wo).parent.name]
            if isinstance(antwort, Exception):
                raise antwort
            return antwort
        return welt.git(wo, *args)

    monkeypatch.setattr(welt.ts, "_wieder_git", git)


def test_spiele_zeile_genau_einmal_mit_und_ohne_kurz(welt, monkeypatch, tmp_path, capsys):
    _spiel_welt(welt, monkeypatch, tmp_path, {"Spielx": '{"spiel": true}'})
    for argv in (["--kurz"], []):
        rc, out = welt.lauf(capsys, *argv)
        assert rc == 0 and out.startswith("Wieder: ticket-42")
        assert out.splitlines().count(SPIEL_ZEILE) == 1


@pytest.mark.parametrize("werkstuecke", [{"Spielx": '{"test": "x"}'}, {"Spielx": '{"spiel": false}'}, {},
                                         {"kalter-stern": None}, {"ks-bau": None}])
def test_spiele_zeile_fehlt_ohne_marke_oder_werkstueck(welt, monkeypatch, tmp_path, capsys, werkstuecke):
    _spiel_welt(welt, monkeypatch, tmp_path, werkstuecke)
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and out.startswith("Wieder: ticket-42")
    assert "Spiele-Wissen" not in out


@pytest.mark.parametrize("antwort", ["{kaputt", None, RuntimeError("Leser wirft")])
def test_spiele_zeile_warnt_ohne_abbruch(welt, monkeypatch, tmp_path, capsys, antwort):
    _spiel_welt(welt, monkeypatch, tmp_path / "eins", {})
    welt.lauf(capsys, "--kurz")                 # erster Lauf fuellt den Tafel-Zwischenspeicher, sonst zweierlei Zeile
    ohne = welt.lauf(capsys, "--kurz")[1].splitlines()
    _spiel_welt(welt, monkeypatch, tmp_path / "zwei", {"Spielx": antwort})
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and out.startswith("Wieder: ticket-42")
    neu = [z for z in out.splitlines() if z.startswith("Spiele-Wissen")]
    ordner = (tmp_path / "zwei" / "ablage" / "Spielx" / NR).resolve()
    assert neu == ["Spiele-Wissen: ks-projekt.json in %s nicht lesbar" % ordner]
    assert [z for z in out.splitlines() if z not in neu] == ohne


def test_spiele_zeile_einmal_bei_zwei_werkstuecken_und_ohne_gh(welt, monkeypatch, tmp_path, capsys):
    _spiel_welt(welt, monkeypatch, tmp_path, {"Spielx": '{"spiel": true}', "Spiely": '{"spiel": true}'})
    welt.gh_fehler = "zeit"
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and "Ticket nicht lesbar (#42)" in out
    assert out.splitlines().count(SPIEL_ZEILE) == 1


@pytest.mark.parametrize("antwort", ['{"test": "x"}', None, "{kaputt"])
def test_spiele_zeile_bei_marke_nur_im_arbeitsordner(welt, monkeypatch, tmp_path, capsys, antwort):
    """Neues Spiel: die Marke steht nur in der Datei des Arbeitsordners, `origin/main` traegt sie noch nicht."""
    _spiel_welt(welt, monkeypatch, tmp_path, {"Spielx": antwort})
    (tmp_path / "ablage" / "Spielx" / NR / "ks-projekt.json").write_text('{"spiel": true}', encoding="utf-8")
    rc, out = welt.lauf(capsys, "--kurz")
    assert rc == 0 and out.startswith("Wieder: ticket-42")
    assert [z for z in out.splitlines() if z.startswith("Spiele-Wissen")] == [SPIEL_ZEILE]
