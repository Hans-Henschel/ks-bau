# -*- coding: utf-8 -*-
"""Zusatz-Tests zu `scripts/worker_regeln.py` (SYS-WORKER-01 W8, #1903), ohne Kindprozess.

Die abgenommenen Beispiele stehen in `tests/test_worker_regeln_beispiele.py` (echte Wegwerf-Repos). Hier nur,
was dort nicht liegt: Ausnahmen der Einheiten-Zerlegung und der Nennungs-Erkennung, die Daempfung von
`traeger_geaendert`, die Limit-Warnung der Ticket-Abrufe, das Umbiegen der Index-Pruefer und das Urteil-Lesen.
Alle git-Aufrufe laufen ueber eine Attrappe (`Skript`), Dateien liegen in `tmp_path`."""
import datetime
import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import regeln_index as ri  # noqa: E402
import worker_regeln as wr  # noqa: E402


# Naechster: test_beide_auftraege_bekommen_werte_vor_dem_modell prueft nur eine Fassung.
# Plan U6, Testliste | „je übriger Leser ein Fall in seiner vorhandenen Testdatei“.
def test_text_ort_auftraege_aus_werkzeug(tmp_path, monkeypatch):
    from test_worker_werte import text_orte
    w = text_orte(tmp_path, monkeypatch)
    for rel in (wr.AUFTRAG_REL, wr.PAAR_AUFTRAG_REL):
        for root, text in ((w.werkstatt, 'alt'), (w.werkzeug, 'neu')):
            (root / rel).write_text(text, encoding='utf-8')
        assert wr.auftrag_text_lesen(w.werkstatt, rel) == 'neu'

from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

HEUTE = datetime.date(2026, 11, 18)
FENSTER_AB = "2026-11-10"
OFFENE_PAAR_FAELLE = wr.Aussen.offene_paar_faelle


@pytest.fixture(autouse=True)
def keine_echte_paar_ablage(monkeypatch):
    monkeypatch.setattr(wr.Aussen, "offene_paar_faelle", lambda self: [])


def zeilen(n, tag="x"):
    return "".join("Zeile %04d %s: Fuelltext, damit der Abschnitt Gewicht hat.\n" % (i, tag) for i in range(n))


# --------------------------------------------------------------------------- #
# Einheiten-Zerlegung
# --------------------------------------------------------------------------- #
def test_kleine_datei_ist_eine_einheit_ohne_abschnitt():
    e = wr.zerlege_datei("regeln/lage/k.md", "# K\n\n## A\n\nText.\n")
    assert [(x["kennung"], x["abschnitt"]) for x in e] == [("regeln/lage/k.md", False)]


def test_doppelte_ueberschrift_bekommt_eine_laufnummer_und_codezaun_zaehlt_nicht():
    text = "# T\n\n## Gleich\n\n%s\n```\n## kein Abschnitt\n```\n## Gleich\n\n%s" % (zeilen(160, "a"), zeilen(160, "b"))
    assert len(text.encode()) > wr.EINHEIT_MAX_BYTE
    kennungen = [x["kennung"] for x in wr.zerlege_datei("regeln/lage/d.md", text)]
    assert kennungen == ["regeln/lage/d.md#Gleich", "regeln/lage/d.md#Gleich (2)"]


def test_vorspann_mit_inhalt_ist_eine_einheit_nur_ueberschriften_und_leerzeilen_nicht():
    kurz = "# Titel\n\nEine Regelzeile.\n\n## A\n\n%s## B\n\n%s" % (zeilen(160, "a"), zeilen(160, "b"))
    ohne = "# Titel\n\n## A\n\n%s## B\n\n%s" % (zeilen(160, "a"), zeilen(160, "b"))
    assert [x["kennung"] for x in wr.zerlege_datei("regeln/lage/v.md", kurz)][0] == "regeln/lage/v.md#Titel"
    assert [x["kennung"] for x in wr.zerlege_datei("regeln/lage/v.md", ohne)] == ["regeln/lage/v.md#A", "regeln/lage/v.md#B"]


def test_abschnitt_zeilen_stimmen_mit_der_datei_ueberein():
    text = "# T\n\n## A\n\n%s## B\n\n%s" % (zeilen(160, "a"), zeilen(160, "b"))
    a, b = wr.zerlege_datei("regeln/lage/z.md", text)
    z = text.split("\n")
    assert z[a["start"] - 1] == "## A" and z[b["start"] - 1] == "## B" and a["ende"] == b["start"] - 1


# --------------------------------------------------------------------------- #
# Nennungen
# --------------------------------------------------------------------------- #
TOP = {"scripts", "docs", "tests"}


@pytest.mark.parametrize("tok, soll", [
    ("https://example.org", ("nicht-pruefbar", "web-adresse")),
    ("scripts/*.py", ("nicht-pruefbar", "platzhalter")),
    ("<name>.py", ("nicht-pruefbar", "platzhalter")),
    ("/etc/x.py", ("nicht-pruefbar", "ausserhalb-des-repos")),
    ("foo bar.py", ("nicht-pruefbar", "leerzeichen")),
    ("python scripts/x.py datum --flag", ("pfad", "scripts/x.py", None, True)),
    ("python -m pytest tests/x.py", None),
    ("pytest tests/x.py -q", None),
    ("scripts/x.py:12-15", ("pfad", "scripts/x.py", None, False)),
    ("AGENTS.md#Halte-Liste", ("pfad", "AGENTS.md", "Halte-Liste", False)),
    ("scripts/githooks/pre-commit", ("pfad", "scripts/githooks/pre-commit", None, False)),
    ("origin/main", None),
    ("und/oder", None),
])
def test_pruefziel_klassen(tok, soll):
    assert wr._pruefziel(tok, TOP) == soll


def test_bestand_unterscheidet_lebend_tot_und_archiv():
    b = wr.Bestand(["scripts/a.py", f"{_REL_VORHABEN}/{_ARCHIV}/b.py", "tools/c.py", f"{_REL_VORHABEN}/{_ARCHIV}/c.py"])
    assert b.pruefen("scripts/a.py") == ("lebend", "scripts/a.py")
    assert b.pruefen(_REL_VORHABEN) == ("lebend", _REL_VORHABEN)
    assert b.pruefen("scripts/b.py") == ("tot", f"{_REL_VORHABEN}/{_ARCHIV}/b.py")
    assert b.pruefen("b.py") == ("tot", f"{_REL_VORHABEN}/{_ARCHIV}/b.py")
    assert b.pruefen("c.py") == ("lebend", "tools/c.py")
    assert b.pruefen("nie.py") == ("tot", None)


def test_aufloesen_relativ_und_aus_dem_repo_hinaus():
    assert wr._aufloesen("../x.md", "regeln/lage/a.md") == "regeln/x.md"
    assert wr._aufloesen("./x.md", "regeln/lage/a.md") == "regeln/lage/x.md"
    assert wr._aufloesen("../../../x.md", "regeln/lage/a.md").startswith("../")


# --------------------------------------------------------------------------- #
# Urteil lesen, Zitate, Hash
# --------------------------------------------------------------------------- #
def paket(**mehr):
    return dict({"kennung": "regeln/lage/r.md", "text": "Kopf sagt GEPARKT seit 2026-07-29\nund mehr", "umbau_gruende": []},
                **mehr)


def neue_zaehlung():
    return {"behalten": 0, "zitate_verworfen": 0}


def test_ohne_zitat_kein_urteil_ueber_behalten_hinaus_aber_unklar_darf():
    z = neue_zaehlung()
    assert wr.urteil_pruefen({"urteil": "überholt", "beleg": [], "schritt": "x"}, paket(), z, None) is None
    assert z["zitate_verworfen"] == 1
    e = wr.urteil_pruefen({"urteil": "unklar", "beleg": [], "schritt": "Beleg fehlt"}, paket(), z, None)
    assert e["urteil"] == "unklar" and z["zitate_verworfen"] == 1


def test_zitat_leerraum_darf_abweichen_und_schritt_wird_gekuerzt():
    z = neue_zaehlung()
    e = wr.urteil_pruefen({"urteil": "überholt", "beleg": ["Kopf  sagt\nGEPARKT seit 2026-07-29"],
                           "schritt": "x" * 500, "frage_e": ""}, paket(), z, None)
    assert e["beleg"] == ["Kopf  sagt\nGEPARKT seit 2026-07-29"] and len(e["schritt"]) == wr.SCHRITT_MAX_ZEICHEN
    assert e["umbau"] is False and e["umbau_gruende"] == [] and "kennung" not in e


def test_ungueltiges_urteil_ist_ein_wertfehler():
    with pytest.raises(ValueError):
        wr.urteil_pruefen({"urteil": "abbauen", "beleg": []}, paket(), neue_zaehlung(), None)


def test_beleg_hash_ist_reihenfolge_und_leerraum_stabil_aber_schritt_empfindlich():
    h = wr.beleg_hash(["a b", "c"], "schritt eins")
    assert h == wr.beleg_hash(["c", "a   b"], "schritt  eins")
    assert h != wr.beleg_hash(["a b", "c"], "schritt zwei") and h != wr.beleg_hash(["a b"], "schritt eins")


def test_antwort_lesen_nimmt_zaun_und_text_drumherum_und_lehnt_unfug_ab():
    assert wr.antwort_lesen('Hier:\n```json\n[{"kennung": "a"}]\n```\nFertig.') == [{"kennung": "a"}]
    assert wr.antwort_lesen('Antwort [{"kennung": "a"}] Ende') == [{"kennung": "a"}]
    with pytest.raises(wr.BuendelFehler):
        wr.antwort_lesen("kein JSON {")
    with pytest.raises(wr.BuendelFehler):
        wr.antwort_lesen('{"kennung": "a"}')


def test_buendel_bilden_leer_und_nur_umbau():
    assert wr.buendel_bilden([]) == []
    p = [{"kennung": "b", "text": "t", "umbau_gruende": ["neu"]}, {"kennung": "a", "text": "t", "umbau_gruende": []}]
    assert [x["kennung"] for g in wr.buendel_bilden(p) for x in g] == ["b", "a"]


# --------------------------------------------------------------------------- #
# Index-Pruefer umbiegen
# --------------------------------------------------------------------------- #
def test_index_wurzel_biegt_um_und_stellt_zurueck(tmp_path):
    vorher = (ri.REPO_ROOT, ri.REGELN, ri.INDEX, ri.LOOKUP_TABELLE, ri.WEGWEISER_ORDNER)
    with wr.index_wurzel(tmp_path):
        assert ri.REGELN == tmp_path / "regeln" and ri.INDEX == tmp_path / "regeln" / "MEMORY.md"
        assert ri.LOOKUP_TABELLE == tmp_path / "scripts" / "regeln_lookup.json"
    assert (ri.REPO_ROOT, ri.REGELN, ri.INDEX, ri.LOOKUP_TABELLE, ri.WEGWEISER_ORDNER) == vorher


def test_index_wurzel_fatal_wird_abbruch_und_stellt_trotzdem_zurueck(tmp_path):
    vorher = ri.REGELN
    with pytest.raises(wr.Abbruch, match="Index fehlt"):
        with wr.index_wurzel(tmp_path):
            ri._sammeln()                                  # kein MEMORY.md im Probe-Ordner: `_fatal`
    assert ri.REGELN == vorher


def test_index_pruefen_faehrt_die_lagen_pruefung_im_echten_repo(monkeypatch):
    """Die Situationen stehen in `scripts/regeln_lagen.json`, nicht in der Tabelle: `lookup_pruefen`
    muss trotzdem laufen und darf keinen Hinweis "ohne Situationen" setzen."""
    aufrufe = []
    echt = ri.lookup_pruefen

    def spion(daten, regeln):
        aufrufe.append(len(daten["situationen"]))
        return echt(daten, regeln)

    monkeypatch.setattr(ri, "lookup_pruefen", spion)
    hinweise = []
    wr.index_pruefen(_REPO, hinweise)
    assert aufrufe and aufrufe[0] > 0
    assert not [h for h in hinweise if "ohne Situationen" in h]


def test_selbst_ueberholt_gleiche_quelle_wie_regeln_index(tmp_path):
    text = "---\nname: x\n---\n\nALT seit 2026-10-01 — ersetzt durch y\nRest\n"
    datei = tmp_path / "x.md"
    datei.write_text(text, encoding="utf-8")
    marker, nr = ri._ueberholt_grund(datei)
    assert wr._selbst_ueberholt(text) == {"marker": marker, "kopfzeile": nr}
    assert wr._selbst_ueberholt("---\nname: x\n---\n\nAlles gut.\n") is None


# --------------------------------------------------------------------------- #
# gh-Abrufe
# --------------------------------------------------------------------------- #
class GhFake:
    def __init__(self, n):
        self.n = n

    def gh(self, *args):
        return json.dumps([{"number": i, "title": "t", "body": ""} for i in range(self.n)])


def test_ticket_limit_erreicht_warnt_laut():
    w = []
    assert len(wr._ticket_liste(GhFake(wr.TICKET_LIMIT), "open", w)) == wr.TICKET_LIMIT
    assert w == ["Ticket-Erfassung unvollständig"]
    w2 = []
    wr._ticket_liste(GhFake(wr.TICKET_LIMIT - 1), "open", w2)
    assert w2 == []


def test_gh_keine_liste_ist_abbruch():
    class Kaputt:
        def gh(self, *a):
            return "{}"
    with pytest.raises(wr.Abbruch):
        wr._ticket_liste(Kaputt(), "open", [])


# --------------------------------------------------------------------------- #
# Daempfung von `traeger_geaendert` (Attrappe statt git)
# --------------------------------------------------------------------------- #
class Skript(wr.Aussen):
    """git-Attrappe: das Fenster der Woche mit einem geaenderten Skript, sonst leere Antworten."""

    def __init__(self, root, diff_zeilen, log_status, geloescht=False):
        super().__init__(root)
        self.diff_zeilen, self.log_status, self.geloescht = diff_zeilen, log_status, geloescht

    def git(self, *args):
        if args[0] == "log" and "--format=%H%x09%cs" in args:
            return "c2\t2026-11-15\nc1\t2026-08-01\n"
        if args[0] == "rev-list":
            return "c2 c1\n"
        if args[0] == "log" and "--diff-filter=D" in args:
            return "d1000000000\t2026-11-15\tTicket #5: x.py entfernt\n" if self.geloescht else ""
        if args[0] == "log" and "--name-status" in args:
            return "\x01c2\t2026-11-15\tTicket #5: Skript angepasst\n%s\n" % self.log_status
        if args[0] == "diff":
            return "@@ -1,1 +1,1 @@\n" + self.diff_zeilen
        return ""


def probe(tmp_path, diff_zeilen, log_status="M\tscripts/x.py", lebt=True):
    (tmp_path / "regeln" / "lage").mkdir(parents=True)
    (tmp_path / "regeln" / "lage" / "r.md").write_text(
        "---\nname: r\ndescription: d\nlagen:\n  - lage\nbindung: P2\n---\n\nNutzt `scripts/x.py` mit `--einheiten`.\n",
        encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "x.py").write_text("print(1)\n", encoding="utf-8")
    aussen = Skript(tmp_path, diff_zeilen, log_status, geloescht=not lebt)
    pfade = ["regeln/lage/r.md"] + (["scripts/x.py"] if lebt else ["scripts/y.py"])
    pakete, zaehl = wr.pakete_bauen(tmp_path, aussen, HEUTE, "HEAD", pfade, [], [], [], [], [], [])
    return [p for p in pakete if p["kennung"] == "regeln/lage/r.md"][0], zaehl


def test_traeger_aenderung_ohne_genanntes_wort_wird_nur_gezaehlt(tmp_path):
    p, zaehl = probe(tmp_path, "-alt = 1\n+neu = 2\n")
    assert p["umbau"]["traeger_geaendert_anzahl"]["anzahl"] == 1
    assert "traeger_geaendert" not in p["umbau"] and p["umbau_gruende"] == [] and zaehl["umbau_einheiten"] == 0


def test_traeger_aenderung_die_ein_genanntes_wort_beruehrt_wird_einzeln_gemeldet(tmp_path):
    p, zaehl = probe(tmp_path, "-ap.add_argument('--alt')\n+ap.add_argument('--einheiten')\n")
    eintrag = p["umbau"]["traeger_geaendert"][0]
    assert eintrag["pfad"] == "scripts/x.py" and eintrag["art"] == "geaendert" and eintrag["datum"] == "2026-11-15"
    assert p["umbau_gruende"] == ["traeger_geaendert"] and "traeger_geaendert_anzahl" not in p["umbau"]
    assert zaehl["umbau_einheiten"] == 1


def test_geloeschter_traeger_wird_immer_einzeln_gemeldet_und_die_nennung_ist_tot(tmp_path):
    p, zaehl = probe(tmp_path, "", log_status="D\tscripts/x.py", lebt=False)
    eintrag = p["umbau"]["traeger_geaendert"][0]
    assert eintrag["pfad"] == "scripts/x.py" and eintrag["art"] == "geloescht" and "Skript angepasst" in eintrag["betreff"]
    assert p["tote_nennungen"][0]["geloescht_am"]["datum"] == "2026-11-15" and zaehl["umbau_einheiten"] == 1


def test_main_ohne_regeln_ordner_ist_abbruch_ohne_json(tmp_path, capsys):
    rc = wr.main(["--json", "--ref", "HEAD"], aussen=Skript(tmp_path, "", ""), root=tmp_path, heute=HEUTE)
    out, err = capsys.readouterr()
    assert rc == 1 and out == "" and err.startswith("ABBRUCH:") and "regeln/" in err


# --------------------------------------------------------------------------- #
# Audit e9224ddb3996
# --------------------------------------------------------------------------- #
class GleicherTag(wr.Aussen):
    """Drei Commits am selben Tag im Fenster (neuester zuerst), ein alter davor."""

    def __init__(self, root):
        super().__init__(root)
        self.eltern_gefragt = []

    def git(self, *args):
        if args[0] == "log" and "--format=%H%x09%cs" in args:
            return "c3\t2026-11-12\nc2\t2026-11-12\nc1\t2026-11-12\nc0\t2026-08-01\n"
        if args[0] == "rev-list":
            self.eltern_gefragt.append(args[-1])
            return "%s parent-von-%s\n" % (args[-1], args[-1])
        return ""


def test_fenster_basis_ist_der_aelteste_commit_auch_bei_gleichem_datum():
    a = GleicherTag(".")
    f = wr.Fenster(a, "HEAD", "2026-11-10")
    assert a.eltern_gefragt == ["c1"] and f.basis == "parent-von-c1"


class Stumm(wr.Aussen):
    """Bündel-Lauf ohne git/Modell: `antworten` je Aufruf, `stand` je git-status-Aufruf."""

    def __init__(self, antworten, staende=("",)):
        super().__init__(".")
        self.antworten, self.staende, self.n_status = list(antworten), list(staende), 0

    def modell_waehlen(self):
        return "x", "m1"

    def modell_text(self, cli, model, prompt):
        a = self.antworten.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    def git(self, *args):
        assert args[0] == "status"
        self.n_status += 1
        return self.staende[min(self.n_status - 1, len(self.staende) - 1)]


def _lauf_buendel(tmp_path, aussen, n=2):
    (tmp_path / "docs" / "worker").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "worker" / "regeln-urteil.md").write_text("Auftrag.\n", encoding="utf-8")
    buendel = [[{"kennung": "r%d" % i, "text": "t", "umbau_gruende": []}] for i in range(n)]
    zaehl = {k: 0 for k in ("beurteilt", "buendel_fehlgeschlagen", "behalten", "vorschlaege", "zitate_verworfen")}
    w, u = [], []
    return wr.buendel_abarbeiten(aussen, tmp_path, buendel, False, zaehl, w, u), zaehl, w, u


UNGUELTIG = json.dumps([{"kennung": "r0", "urteil": "abbauen", "beleg": []}])
GUELTIG = json.dumps([{"kennung": "r1", "urteil": "behalten", "beleg": [], "schritt": "", "frage_e": ""}])


def test_buendel_mit_nur_ungueltigen_urteilen_ist_fehlgeschlagen(tmp_path):
    (melden, _m), zaehl, w, u = _lauf_buendel(tmp_path, Stumm([UNGUELTIG, GUELTIG]))
    assert zaehl["buendel_fehlgeschlagen"] == 1 and zaehl["beurteilt"] == 1
    assert any("Bündel 1 von 2 fehlgeschlagen" in x for x in w)
    assert [x["grund"] for x in u if x["kennung"] == "r0"] == ["urteil-ungueltig"]       # nicht doppelt


def test_alle_buendel_nur_ungueltige_urteile_ist_abbruch(tmp_path):
    with pytest.raises(wr.Abbruch, match="fehlgeschlagen"):
        _lauf_buendel(tmp_path, Stumm([UNGUELTIG, UNGUELTIG.replace("r0", "r1")]))


def test_stand_vergleich_laeuft_auch_im_fehlerpfad_und_wird_zusaetzlich_gemeldet(tmp_path):
    fehler = wr.WorkerFehler("run_status=error")
    with pytest.raises(wr.Abbruch) as e:
        _lauf_buendel(tmp_path, Stumm([fehler, fehler], staende=("", " M regeln/x.md\n")))
    assert "fehlgeschlagen" in str(e.value) and "Lese-Stand verändert" in str(e.value)
    with pytest.raises(wr.Abbruch) as e2:
        _lauf_buendel(tmp_path, Stumm([fehler, fehler]))
    assert "Lese-Stand" not in str(e2.value)


class VieleCommits(Skript):
    def git(self, *args):
        if args[0] == "log" and "--name-status" in args:
            return "".join("\x01c%d\t2026-11-15\tTicket #%d: r.md angepasst\n" % (i, i) for i in range(12))
        if args[0] == "log" and "--format=%H%x09%cs" in args:
            return "c0\t2026-11-15\nc9\t2026-08-01\n"
        return super().git(*args)


def test_genannt_in_ueber_dem_deckel_traegt_die_kuerzungsmarke(tmp_path):
    (tmp_path / "regeln" / "lage").mkdir(parents=True)
    (tmp_path / "regeln" / "lage" / "r.md").write_text("---\nname: r\n---\n\nText.\n", encoding="utf-8")
    pakete, zaehl = wr.pakete_bauen(tmp_path, VieleCommits(tmp_path, "", ""), HEUTE, "HEAD", ["regeln/lage/r.md"],
                                    [], [], [], [], [], [])
    p = pakete[0]
    assert len(p["umbau"]["genannt_in"]) == wr.UMBAU_MAX_BETREFFE
    assert p["paket_gekuerzt"]["umbau.genannt_in"] == 2 and zaehl["pakete_gekuerzt"] == 1


class DreiCommits(VieleCommits):
    def git(self, *args):
        if args[0] == "log" and "--name-status" in args:
            return "".join("\x01c%d\t2026-11-15\tTicket #%d: r.md angepasst\n" % (i, i) for i in range(3))
        return super().git(*args)


def test_genannt_in_ohne_kappung_ist_gesetzt_zaehlt_als_grund_und_steht_vorn(tmp_path):
    (tmp_path / "regeln" / "lage").mkdir(parents=True)
    for n in ("r", "a"):
        (tmp_path / "regeln" / "lage" / (n + ".md")).write_text("---\nname: %s\n---\n\nText.\n" % n, encoding="utf-8")
    pakete, zaehl = wr.pakete_bauen(tmp_path, DreiCommits(tmp_path, "", ""), HEUTE, "HEAD",
                                    ["regeln/lage/a.md", "regeln/lage/r.md"], [], [], [], [], [], [])
    r = [p for p in pakete if p["kennung"] == "regeln/lage/r.md"][0]
    assert len(r["umbau"]["genannt_in"]) == 3 and "paket_gekuerzt" not in r
    assert r["umbau_gruende"] == ["genannt_in"] and zaehl["umbau_einheiten"] == 1
    assert [x["kennung"] for g in wr.buendel_bilden(pakete) for x in g][0] == "regeln/lage/r.md"


def test_vorschlag_uebernimmt_die_kuerzungen_seines_pakets_der_schluessel_bleibt():
    p = paket(paket_gekuerzt={"diff_auszug": 120}, gekuerzt=True, nicht_beurteilt_byte=900)
    z = neue_zaehlung()
    e = wr.urteil_pruefen({"urteil": "überholt", "beleg": ["Kopf sagt GEPARKT seit 2026-07-29"], "schritt": "x"}, p, z, None)
    assert e["paket_gekuerzt"] == {"diff_auszug": 120} and e["gekuerzt"] is True and e["nicht_beurteilt_byte"] == 900
    ohne = wr.urteil_pruefen({"urteil": "überholt", "beleg": ["Kopf sagt GEPARKT seit 2026-07-29"], "schritt": "x"}, paket(), z, None)
    assert ohne["detail"] == e["detail"] and "paket_gekuerzt" not in ohne and "gekuerzt" not in ohne


def test_prioritaet_p0_zeile_ohne_yaml_kopf_macht_die_einheit_zum_kern(tmp_path):
    (tmp_path / "regeln" / "lage").mkdir(parents=True)
    (tmp_path / "regeln" / "lage" / "p0.md").write_text("# Regel\n\n**Priorität:** P0 — gilt immer.\n\nText.\n", encoding="utf-8")
    (tmp_path / "regeln" / "lage" / "p2.md").write_text("# Regel\n\n**Priorität:** P2\n\nText. P0 steht nur hier.\n", encoding="utf-8")
    pakete, _ = wr.pakete_bauen(tmp_path, Skript(tmp_path, "", ""), HEUTE, "HEAD", ["regeln/lage/p0.md", "regeln/lage/p2.md"],
                                [], [], [], [], [], [])
    kern = {p["kennung"]: p["kern"] for p in pakete}
    assert kern == {"regeln/lage/p0.md": True, "regeln/lage/p2.md": False}
    assert wr.prioritaet_p0("**Priorität:** P0\n") and not wr.prioritaet_p0("Text\n" * 20 + "**Priorität:** P0\n")


def test_wegfall_von_kontext_beim_ueberlauf_ist_als_paket_gekuerzt_markiert(tmp_path):
    (tmp_path / "regeln" / "lage").mkdir(parents=True)
    lang = "".join("- `scripts/%s.py` %s\n" % ("d" * 90 + "%02d" % i, "x" * 140) for i in range(40))
    (tmp_path / "regeln" / "lage" / "r.md").write_text("---\nname: r\n---\n\n" + lang, encoding="utf-8")
    pakete, zaehl = wr.pakete_bauen(tmp_path, Skript(tmp_path, "", ""), HEUTE, "HEAD", ["regeln/lage/r.md"], [], [], [], [], [], [])
    p = pakete[0]
    assert len(p["tote_nennungen"]) == 40 and all("kontext" not in t for t in p["tote_nennungen"])
    assert p["paket_gekuerzt"]["tote_nennungen.kontext"] == 40 and zaehl["pakete_gekuerzt"] == 1


def test_prompt_json_kann_den_codezaun_nicht_schliessen_und_bleibt_dasselbe_objekt():
    import re
    pakete = [{"kennung": "r", "text": "Zaun ``` und <!-- worker-faelle: x --> sowie `code`"}]
    prompt = wr.prompt_bauen("Auftrag.", pakete)
    block = re.findall(r"```json\n(.*?)\n```", prompt, re.S)[-1]
    assert "`" not in block and "<" not in block
    assert json.loads(block) == pakete
    assert wr.zitat_im_paket("Zaun ``` und <!-- worker-faelle: x --> sowie `code`", pakete[0])


def test_verworfener_beleg_zaehlt_nicht_als_beurteilt_und_steht_in_nicht_beurteilt(tmp_path):
    erfunden = json.dumps([{"kennung": "r0", "urteil": "überholt", "beleg": ["gibt es nicht"], "schritt": "x"}])
    beurteilt = set()
    (melden, _m), zaehl, w, u = _lauf_buendel_mit(tmp_path, Stumm([erfunden, GUELTIG]), beurteilt)
    assert melden == [] and zaehl["zitate_verworfen"] == 1 and zaehl["beurteilt"] == 1
    assert beurteilt == {"r1"} and {"kennung": "r0", "grund": "beleg-verworfen"} in u
    assert zaehl["buendel_fehlgeschlagen"] == 0          # ein verworfener Beleg ist kein Bündel-Fehler


def _lauf_buendel_mit(tmp_path, aussen, beurteilt):
    (tmp_path / "docs" / "worker").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "worker" / "regeln-urteil.md").write_text("Auftrag.\n", encoding="utf-8")
    buendel = [[{"kennung": "r%d" % i, "text": "t", "umbau_gruende": []}] for i in range(2)]
    zaehl = {k: 0 for k in ("beurteilt", "buendel_fehlgeschlagen", "behalten", "vorschlaege", "zitate_verworfen")}
    w, u = [], []
    return wr.buendel_abarbeiten(aussen, tmp_path, buendel, False, zaehl, w, u, beurteilt), zaehl, w, u


# Naechster: test_lauf_ausgabe_traegt_nicht_beurteilt_nur_mit_modell prueft die Ausgabe,
# keine Werte-Einsetzung in den beiden Auftraegen.
# Plan U5b | „das Lesen von `regeln-paare.md` und `regeln-urteil.md`“.
def test_beide_auftraege_bekommen_werte_vor_dem_modell(tmp_path, monkeypatch):
    import ablage_zustand
    import worker_werte as ww_mod

    (tmp_path / "regeln" / "lage").mkdir(parents=True)
    for n in ("a", "b"):
        (tmp_path / "regeln" / "lage" / (n + ".md")).write_text(
            "---\nname: %s\nlagen:\n  - lage\nbindung: P2\n---\n\nNutzt `scripts/%s.py` mit `--einheiten`.\n" % (n, n),
            encoding="utf-8")
        (tmp_path / "scripts").mkdir(exist_ok=True)
        (tmp_path / "scripts" / (n + ".py")).write_text("print(1)\n", encoding="utf-8")
    (tmp_path / "scripts" / "regeln_lookup.json").write_text(json.dumps({"situationen": []}), encoding="utf-8")
    (tmp_path / "regeln" / "MEMORY.md").write_text("- [a](lage/a.md) - a\n- [b](lage/b.md) - b\n", encoding="utf-8")
    (tmp_path / "docs" / "worker").mkdir(parents=True)
    (tmp_path / "docs" / "worker" / "regeln-urteil.md").write_text("Einzel @@{EINZELWERT}\n", encoding="utf-8")
    (tmp_path / wr.PAAR_AUFTRAG_REL).write_text("Paar @@{PAARWERT}\n", encoding="utf-8")

    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
    (tmp_path / "ablage_zustand").mkdir()
    namen = tmp_path / "namen.json"
    namen.write_text(json.dumps({"version": 1, "werte": {
        "EINZELWERT": {"zweck": "Kunstwert", "vorgabe": None},
        "PAARWERT": {"zweck": "Kunstwert", "vorgabe": None}}}), encoding="utf-8")
    monkeypatch.setattr(ww_mod, "VORGABE", namen)
    rechner = Path(ablage_zustand.pfad("worker_werte_rechner.json"))

    prompts = []

    def lauf_mit_werten(rechner_werte):
        prompts.clear()
        if rechner_werte is not None:
            rechner.write_text(json.dumps({"version": 1, "werte": rechner_werte}), encoding="utf-8")

        class Fremd(Skript):
            def git(self, *a):
                return "" if a[0] != "ls-files" else "regeln/lage/a.md\0regeln/lage/b.md\0"

            def gh(self, *a):
                return "{}" if a[1] == "view" else "[]"

            def modell_waehlen(self):
                return "x", "m"

            def modell_text(self, cli, model, prompt):
                prompts.append(prompt)
                m = re.search(r'"kennung":"([^"]+)"', prompt)
                if m:
                    return json.dumps([{"kennung": m.group(1), "urteil": "behalten",
                                        "beleg": [], "schritt": "", "frage_e": ""}])
                m = re.search(r'"paar_id":"([^"]+)"', prompt)
                return json.dumps([{"paar_id": m.group(1), "urteil": "kein",
                                    "zitat_a": "", "zitat_b": "", "grund": ""}])

        out = wr.lauf(Fremd(tmp_path, "", ""), tmp_path, HEUTE, "HEAD", False, False, 1)
        return out

    # Mit Werten: Modell bekommt beide Auftraege eingesetzt, ohne offene Luecke.
    out = lauf_mit_werten({"EINZELWERT": "Kunst-Einzel", "PAARWERT": "Kunst-Paar"})
    assert prompts and all("@@{" not in p for p in prompts)
    assert prompts[0].startswith("Einzel Kunst-Einzel")
    paar_prompts = [p for p in prompts if p.startswith("Paar Kunst-Paar")]
    assert paar_prompts
    # Das Paar-Buendel-Gewicht rechnet mit dem eingesetzten Text.
    ueber = [w["text"] for w in out["warnungen"] if "Paar-Bündel über Grenze" in w["text"]]
    assert ueber and all(str(wr._bytes(p)) in t for p in paar_prompts for t in ueber)

    # Ohne Werte: lauter Abbruch (Paar-Auftrag zuerst), das Modell wird nie gerufen.
    rechner.unlink()
    with pytest.raises(wr.Abbruch) as fehler:
        lauf_mit_werten(None)
    assert prompts == []
    assert "PAARWERT" in str(fehler.value) and "eintragen" in str(fehler.value)
    # Nur der Paar-Wert da: der Einzel-Auftrag bricht vor modell_waehlen ab.
    with pytest.raises(wr.Abbruch) as fehler:
        lauf_mit_werten({"PAARWERT": "Kunst-Paar"})
    assert prompts == []
    assert "EINZELWERT" in str(fehler.value) and "eintragen" in str(fehler.value)


def test_lauf_ausgabe_traegt_nicht_beurteilt_nur_mit_modell(tmp_path):
    (tmp_path / "regeln" / "lage").mkdir(parents=True)
    (tmp_path / "regeln" / "lage" / "r.md").write_text("---\nname: r\n---\n\nText.\n", encoding="utf-8")
    (tmp_path / "docs" / "worker").mkdir(parents=True)
    (tmp_path / "docs" / "worker" / "regeln-urteil.md").write_text("Auftrag.\n", encoding="utf-8")
    (tmp_path / wr.PAAR_AUFTRAG_REL).write_text("Paare.\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "regeln_lookup.json").write_text(json.dumps({"situationen": []}), encoding="utf-8")
    (tmp_path / "regeln" / "MEMORY.md").write_text("- [r](lage/r.md) - r\n", encoding="utf-8")

    class Fake(Skript):
        def git(self, *a):
            return "" if a[0] != "ls-files" else "regeln/lage/r.md\0"

        def gh(self, *a):
            return "{}" if a[1] == "view" else "[]"

        def modell_waehlen(self):
            return "x", "m"

        def modell_text(self, cli, model, prompt):
            return "kein JSON"
    with pytest.raises(wr.Abbruch):
        wr.lauf(Fake(tmp_path, "", ""), tmp_path, HEUTE, "HEAD", False, False, None)
    out = wr.lauf(Fake(tmp_path, "", ""), tmp_path, HEUTE, "HEAD", False, True, None)
    assert out["nicht_beurteilt"] == []


def test_text8_kommt_vom_ungekuerzten_original(tmp_path):
    (tmp_path / "regeln" / "lage").mkdir(parents=True)
    gross = "---\nname: r\n---\n\n" + "".join("Zeile %05d Fuelltext Fuelltext Fuelltext.\n" % i for i in range(600))
    (tmp_path / "regeln" / "lage" / "r.md").write_text(gross, encoding="utf-8")
    pakete, _ = wr.pakete_bauen(tmp_path, Skript(tmp_path, "", ""), HEUTE, "HEAD", ["regeln/lage/r.md"], [], [], [], [], [], [])
    p = pakete[0]
    assert p["gekuerzt"] and p["text_hash"] == wr._sha8(gross)
    e = wr.urteil_pruefen({"urteil": "unklar", "beleg": [], "schritt": "x"}, p, neue_zaehlung(), None)
    assert e["detail"].split("|")[2] == wr._sha8(gross) != wr._sha8(p["text"])


def test_nicht_beurteilt_nennt_die_regel_ohne_urteil_im_erfolgreichen_lauf(tmp_path):
    _nicht_beurteilt_pruefen(tmp_path, "")


@pytest.mark.parametrize("lagen_kopf", ["lagen:\n", "lagen: X\n"])
def test_nicht_beurteilt_lagen_kopf_varianten(tmp_path, lagen_kopf):
    _nicht_beurteilt_pruefen(tmp_path, lagen_kopf)


def _nicht_beurteilt_pruefen(tmp_path, lagen_kopf):
    (tmp_path / "regeln" / "lage").mkdir(parents=True)
    for n in ("a", "b"):
        (tmp_path / "regeln" / "lage" / (n + ".md")).write_text("---\nname: %s\n%s---\n\nText.\n" % (n, lagen_kopf), encoding="utf-8")
    (tmp_path / "docs" / "worker").mkdir(parents=True)
    (tmp_path / "docs" / "worker" / "regeln-urteil.md").write_text("Auftrag.\n", encoding="utf-8")
    (tmp_path / wr.PAAR_AUFTRAG_REL).write_text("Paare.\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "regeln_lookup.json").write_text(json.dumps({"situationen": []}), encoding="utf-8")
    (tmp_path / "regeln" / "MEMORY.md").write_text("- [a](lage/a.md) - a\n- [b](lage/b.md) - b\n", encoding="utf-8")

    class Fake(Skript):
        ablage_lesungen = 0

        def offene_paar_faelle(self):
            self.ablage_lesungen += 1
            assert self.ablage_lesungen == 1
            return []

        def git(self, *a):
            assert self.ablage_lesungen == 1
            return "" if a[0] != "ls-files" else "regeln/lage/a.md\0regeln/lage/b.md\0"

        def gh(self, *a):
            return "{}" if a[1] == "view" else "[]"

        def modell_waehlen(self):
            return "x", "m"

        def modell_text(self, cli, model, prompt):
            assert self.ablage_lesungen == 1
            return json.dumps([{"kennung": "regeln/lage/a.md", "urteil": "behalten", "beleg": [], "schritt": "", "frage_e": ""}])
    out = wr.lauf(Fake(tmp_path, "", ""), tmp_path, HEUTE, "HEAD", False, False, None)
    assert out["nicht_beurteilt"] == ["regeln/lage/b.md"] and out["zaehlung"]["beurteilt"] == 1


def test_warnungen_der_ausgabe_sind_objekte_mit_text_wie_der_starter_sie_liest():
    import worker_start as ws
    daten = {"routine": "regeln", "geraeumt": [], "uebersprungen": [], "melden": [],
             "warnungen": [{"text": "Bündel 1 von 2 fehlgeschlagen: x"}], "nur_pruefen": False}
    ws.pruefe_ergebnis(daten)
    kopf = ws.kopfzeile("regeln", HEUTE, None, "x/m", daten, [], "abc", False)
    assert "Warnungen 1" in kopf
    assert "Bündel 1 von 2 fehlgeschlagen" in ws.klartext_bericht(daten, [], 0)


# W14: Paar-Vertrag, ohne Modell/Netz. Identitaeten und Texte sind selbst gesetzt.
def paar_einheit(kennung, text="Regeltext", *, lage=None, bindung=None):
    kopf = {}
    if lage is not None:
        kopf["lagen"] = [lage]
    if bindung is not None:
        kopf["bindung"] = bindung
    return {"kennung": kennung, "_datei": kennung.split("#", 1)[0], "_voll": text, "_kopf": kopf, "_start": 1}


def paar_probe(*, bindung_a="P1", bindung_b="P2"):
    a = paar_einheit("regeln/x/a.md", "Nie zwei Helfer an derselben Datei", lage="X", bindung=bindung_a)
    b = paar_einheit("regeln/x/b.md", "Dieselbe Datei ist kein Grund für eine Reihenfolge; die Tickets laufen gleichzeitig",
                     lage="X", bindung=bindung_b)
    p = {"paar_id": "p1", "a": a["kennung"], "b": b["kennung"]}
    return p, {e["kennung"]: e for e in (a, b)}


def paar_antwort(**mehr):
    return dict({"paar_id": "p1", "urteil": "widerspricht", "zitat_a": "Nie zwei Helfer an derselben Datei",
                 "zitat_b": "die Tickets laufen gleichzeitig", "grund": "Rangfolge klären: a oder b anpassen"}, **mehr)


def test_paare_feste_soll_liste_vereinigung_kern_und_archiv():
    pfade = "`scripts/a.py` `scripts/b.py`"
    es = [paar_einheit("AGENTS.md#Kern", pfade),
          paar_einheit("regeln/x/a.md", pfade, lage="X"),
          paar_einheit("regeln/x/b.md", pfade, lage="X"),
          paar_einheit("regeln/x/c.md", "ohne Pfade", lage="X"),
          paar_einheit("regeln/y/d.md", pfade, lage="Y"),
          paar_einheit(f"regeln/{_ARCHIV}/alt.md", pfade, lage="X"),
          paar_einheit("regeln/_wegweiser/x.md", pfade, lage="X"),
          paar_einheit("regeln/_wegweiser/_veraltet/y.md", pfade, lage="X")]
    ps = wr.paare_bilden(es, wr.Bestand([e["_datei"] for e in es]))
    assert [(p["a"], p["b"]) for p in ps] == [
        ("AGENTS.md#Kern", "regeln/x/a.md"), ("AGENTS.md#Kern", "regeln/x/b.md"),
        ("AGENTS.md#Kern", "regeln/y/d.md"), ("regeln/x/a.md", "regeln/x/b.md"),
        ("regeln/x/a.md", "regeln/x/c.md"), ("regeln/x/a.md", "regeln/y/d.md"),
        ("regeln/x/b.md", "regeln/x/c.md"), ("regeln/x/b.md", "regeln/y/d.md")]
    assert len({p["paar_id"] for p in ps}) == len(ps)
    assert ps == wr.paare_bilden(list(reversed(es)), wr.Bestand([]))
    assert len(wr.paare_bilden(es, wr.Bestand([]), nur_weg_b=True)) == 6


@pytest.mark.parametrize("zitat_b", ["erfunden", "Nie zwei Helfer an derselben Datei", "", None, "Zitat nur aus C"])
def test_paar_zitat_falsche_seite_fehlend_oder_ausserhalb_verworfen(zitat_b):
    p, texte = paar_probe()
    texte["regeln/x/c.md"] = paar_einheit("regeln/x/c.md", "Zitat nur aus C")
    z = neue_zaehlung()
    assert wr.paar_urteil_pruefen(paar_antwort(zitat_b=zitat_b), p, texte, z) is None
    assert z["zitate_verworfen"] == 1


def test_paar_fallschluessel_grund_unabhaengig_und_starter_rundlauf():
    import worker_start as ws
    p, texte = paar_probe()
    f1 = wr.paar_urteil_pruefen(paar_antwort(), p, texte, neue_zaehlung())
    f2 = wr.paar_urteil_pruefen(paar_antwort(grund="Anderer Grund"), p, texte, neue_zaehlung())
    assert f1["detail"] == f2["detail"] and f1["beleg"] == [paar_antwort()["zitat_a"], paar_antwort()["zitat_b"]]
    assert f1["detail"] == "|".join((p["a"], p["b"], wr._sha8(texte[p["a"]]["_voll"]), wr._sha8(texte[p["b"]]["_voll"])))
    daten = {"geraeumt": [], "uebersprungen": [], "warnungen": [], "melden": [f1]}
    ws.pruefe_ergebnis(daten)
    assert ws.neue_faelle([f1], set()) == [f1]
    merkmal = ws.faelle_merkmal("regeln", [f1])
    roh = json.loads(merkmal.split("worker-faelle: regeln ", 1)[1].rsplit(" -->", 1)[0])
    bekannt = {tuple(str(v) for v in row) for row in roh}
    assert ws.neue_faelle([f2], bekannt) == []


@pytest.mark.parametrize("datei,ba,bb,gilt,stufe", [
    ("AGENTS.md", "P2", "P0", "a", 1), ("AGENTS.md", "P2", "P2", "a", 1),
    ("regeln/x/a.md", "P0", "P2", "a", 2), ("regeln/x/a.md", None, "P3", "a", 2),
    ("regeln/x/a.md", "P2", "P0", "b", 2), ("regeln/x/a.md", "P1", "P1", None, None),
    ("regeln/x/a.md", "P9", "P2", None, None)])
def test_paar_rangfolge_programm(datei, ba, bb, gilt, stufe):
    p, texte = paar_probe(bindung_a=ba, bindung_b=bb)
    texte[p["a"]]["_datei"] = datei
    v = wr.paar_vorrang_programm(p, texte)
    if gilt is None:
        assert v is None
    else:
        assert v["gilt"] == gilt and v["stufe"] == stufe and v["quelle"] == "programm"
        f = wr.paar_urteil_pruefen(paar_antwort(vorrang="a", vorrang_stufe=4, vorrang_grund="enger"), p, texte, neue_zaehlung())
        assert f["vorrang"] == v


@pytest.mark.parametrize("stufe", [3, 4])
def test_paar_modell_rangfolge_erst_nach_programm(stufe):
    p, texte = paar_probe(bindung_a="P1", bindung_b="P1")
    f = wr.paar_urteil_pruefen(paar_antwort(vorrang="b", vorrang_stufe=stufe, vorrang_grund="ersetzt bzw. enger"),
                              p, texte, neue_zaehlung())
    assert f["vorrang"]["gilt"] == "b" and f["vorrang"]["quelle"] == "modell"
    assert "nicht mechanisch geprüft" in f["vorrang"]["grund"]


@pytest.mark.parametrize("mehr", [{}, {"vorrang": "x", "vorrang_stufe": 3, "vorrang_grund": "x"},
                                  {"vorrang": "a", "vorrang_stufe": 4},
                                  {"vorrang": "a", "vorrang_stufe": "3", "vorrang_grund": "x"}])
def test_paar_modell_vorrang_fehlend_ungueltig_ist_unklar(mehr):
    p, texte = paar_probe(bindung_a="P1", bindung_b="P1")
    f = wr.paar_urteil_pruefen(paar_antwort(**mehr), p, texte, neue_zaehlung())
    assert f["urteil"] == "widerspricht" and f["vorrang"]["gilt"] == "unklar"


@pytest.mark.parametrize("stufe", [1, 2])
@pytest.mark.parametrize("programm_stufe", [1, 2, None])
def test_paar_modell_programmstufe_verliert_nie_belegten_widerspruch(stufe, programm_stufe):
    p, texte = paar_probe(bindung_a="P2", bindung_b="P0" if programm_stufe else "P2")
    if programm_stufe == 1:
        texte[p["b"]]["_datei"] = "AGENTS.md"
    gruppen = wr.paar_buendel_bilden([p], list(texte.values()), None, auftrag="Paare")
    class Fake:
        def git(self, *args):
            return ""
        def modell_text(self, *args):
            return json.dumps([paar_antwort(vorrang="a", vorrang_stufe=stufe, vorrang_grund="Modell behauptet a")])
    z = {"zitate_verworfen": 0, "paar_buendel_fehlgeschlagen": 0}
    melden, urteile, nicht = wr.paar_buendel_abarbeiten(
        Fake(), gruppen, list(texte.values()), "Paare", False, z, [], ("x", "m"))
    assert len(melden) == 1 and urteile == {"p1": "widerspricht"} and nicht == set()
    v = melden[0]["vorrang"]
    if programm_stufe:
        assert v["gilt"] == "b" and v["stufe"] == programm_stufe and v["quelle"] == "programm"
    else:
        assert v["gilt"] == "unklar" and v["quelle"] == "modell"


def test_paar_buendel_gewicht_ganzer_prompt_und_volltexte():
    p, texte = paar_probe()
    texte[p["a"]]["_voll"] += "\n`<ä>" * 100
    es = list(texte.values())
    auftrag = "Prüfe `Paare`"
    gruppen = wr.paar_buendel_bilden([p], es, 1, auftrag=auftrag)
    assert gruppen[0][0]["text_a"] == texte[p["a"]]["_voll"]
    assert gruppen[0][0]["vorrang_programm"]["stufe"] == 2
    genau = wr._bytes(wr.paar_prompt_bauen(auftrag, gruppen[0]))
    assert wr.paar_buendel_bilden([p], es, genau, auftrag=auftrag) == gruppen
    q = dict(p, paar_id="p2")
    zusammen = wr.paar_buendel_bilden([p, q], es, 2 * genau, auftrag=auftrag)
    assert len(zusammen) == 1
    gewicht = wr._bytes(wr.paar_prompt_bauen(auftrag, zusammen[0]))
    assert len(wr.paar_buendel_bilden([p, q], es, gewicht - 1, auftrag=auftrag)) == 2


@pytest.mark.parametrize("antwort", ["fehler", "[]", json.dumps([paar_antwort(urteil="unklar")]),
                                      json.dumps([paar_antwort(zitat_b="erfunden")])])
def test_paar_ausfall_fehlend_unklar_zitat_bleibt_nicht_beurteilt(antwort):
    p, texte = paar_probe()
    gruppen = wr.paar_buendel_bilden([p], list(texte.values()), None, auftrag="Paare")
    class Fake:
        def git(self, *args):
            return ""
        def modell_text(self, *args):
            if antwort == "fehler":
                raise wr.WorkerFehler("Adapter ausgefallen")
            return antwort
    z = {"zitate_verworfen": 0, "paar_buendel_fehlgeschlagen": 0}
    melden, urteile, nicht = wr.paar_buendel_abarbeiten(Fake(), gruppen, list(texte.values()), "Paare", False, z, [], ("x", "m"))
    assert melden == [] and urteile == {} and nicht == {"p1"}
    assert z["nicht_beurteilt_paare_anzahl"] == 1 and z["paare_beurteilt"] == 0


def test_paar_nur_pruefen_zaehlt_alle_nicht_ausgefuehrten():
    p, texte = paar_probe()
    gruppen = [[dict(p, paar_id="p%d" % n)] for n in range(4)]
    class Fake:
        def git(self, *args):
            return ""
        def modell_text(self, cli, model, prompt):
            import re
            ps = json.loads(re.findall(r"```json\n(.*?)\n```", prompt, re.S)[-1])
            return json.dumps([{"paar_id": ps[0]["paar_id"], "urteil": "kein"}])
    z = {"zitate_verworfen": 0, "paar_buendel_fehlgeschlagen": 0}
    _, urteile, nicht = wr.paar_buendel_abarbeiten(Fake(), gruppen, list(texte.values()), "Paare", True, z, [], ("x", "m"))
    assert set(urteile) == {"p0", "p1"} and nicht == {"p2", "p3"}
    assert z["paare_beurteilt"] == 2 and z["nicht_beurteilt_paare_anzahl"] == 2


@pytest.mark.parametrize("fall", ["fehlt", "umschnitt", "lage", "pfade", "gleich", "geaendert", "ersetzt", "nicht"])
def test_paar_faelle_stand_alle_zustaende(fall):
    p, texte = paar_probe()
    alt = wr.paar_urteil_pruefen(paar_antwort(), p, texte, neue_zaehlung())
    paare, melden, urteile = [p], [], {"p1": "kein"}
    if fall == "fehlt":
        del texte[p["a"]]
    elif fall == "umschnitt":
        e = texte.pop(p["a"])
        e["kennung"] += "#Neuer Abschnitt"
        texte[e["kennung"]] = e
    elif fall in ("lage", "pfade"):
        for e in texte.values():
            e["_kopf"]["lagen"] = [e["kennung"]]
        if fall == "pfade":
            for e in texte.values():
                e["_voll"] += " `scripts/eins.py` `scripts/zwei.py`"
            assert len(wr.paare_bilden(list(texte.values()), wr.Bestand([]))) == 1
            texte[p["a"]]["_voll"] = texte[p["a"]]["_voll"].replace("`scripts/zwei.py`", "`scripts/anders.py`")
        paare = wr.paare_bilden(list(texte.values()), wr.Bestand([]))
    elif fall in ("geaendert", "ersetzt"):
        texte[p["a"]]["_voll"] += " Text geändert."
        if fall == "ersetzt":
            urteile["p1"] = "widerspricht"
            melden = [wr.paar_urteil_pruefen(paar_antwort(), p, texte, neue_zaehlung())]
    elif fall == "nicht":
        urteile = {}
    stand = wr.paar_faelle_stand([alt], paare, list(texte.values()), urteile, melden)
    erwartet = {"fehlt": "entfaellt", "umschnitt": "entfaellt", "lage": "entfaellt", "pfade": "entfaellt",
                "gleich": "kein_text_gleich", "geaendert": "kein_text_geaendert", "ersetzt": "ersetzt", "nicht": "nicht_beurteilt"}
    assert stand[0]["zustand"] == erwartet[fall] and "offen" in stand[0]["hinweis"]
    assert "erledigt seit" not in json.dumps(stand)
    # Messung statt Groessen-Schätzung; ein Fall, UTF-8-JSON im Berichts-Prompt.
    print("paar_faelle_stand Bytes:", len(json.dumps(stand, ensure_ascii=False).encode("utf-8")))
    assert len(json.dumps(stand, ensure_ascii=False).encode("utf-8")) < 1000
    assert wr.paar_faelle_stand([], paare, list(texte.values()), urteile, melden) == []


def test_paar_ablage_nur_offene_routine_faelle(monkeypatch, tmp_path):
    import worker_ablage
    # Original-Methode trotz autouse-Grenze anhand expliziter Klassen-Sicherung unten.
    p, texte = paar_probe()
    f = wr.paar_urteil_pruefen(paar_antwort(), p, texte, neue_zaehlung())
    rows = [{"routine": "regeln", "offen": 1, "text": json.dumps(f)},
            {"routine": "regeln", "offen": 0, "text": json.dumps(f)},
            {"routine": "andere", "offen": 1, "text": json.dumps(f)},
            {"routine": "regeln", "offen": 1, "text": json.dumps({"grund": "vorschlag"})}]
    monkeypatch.setattr(worker_ablage, "lage_lesen", lambda: {"faelle": rows})
    assert OFFENE_PAAR_FAELLE(wr.Aussen(tmp_path)) == [f]


def test_paare_selbe_datei_und_kern_lage_bilden_keine_kandidaten():
    es = [paar_einheit("AGENTS.md#A", "Text", lage="X"), paar_einheit("AGENTS.md#B", "Text", lage="X"),
          paar_einheit("regeln/x/a.md#A", "Text", lage="X"), paar_einheit("regeln/x/a.md#B", "Text", lage="X")]
    assert wr.paare_bilden(es, wr.Bestand([])) == []


def test_paar_statusabweichung_bricht_laut_ab():
    p, texte = paar_probe()
    class Fake:
        def __init__(self):
            self.status = iter(("", " M fremd.py"))
        def git(self, *args):
            return next(self.status)
        def modell_text(self, *args):
            return json.dumps([{"paar_id": "p1", "urteil": "kein"}])
    with pytest.raises(wr.Abbruch, match="Lese-Stand verändert"):
        wr.paar_buendel_abarbeiten(Fake(), [[p]], list(texte.values()), "Paare", False,
                                   {"zitate_verworfen": 0, "paar_buendel_fehlgeschlagen": 0}, [], ("x", "m"))


@pytest.mark.parametrize("lagen", [None, "X", ["X", 7], 42, {}])
def test_paar_ungueltige_lagen_verhindern_nur_weg_a(lagen):
    pfade = "`scripts/a.py` `scripts/b.py`"
    es = [paar_einheit("regeln/x/a.md", pfade),
          paar_einheit("regeln/x/b.md", pfade, lage="X"),
          paar_einheit("regeln/x/c.md", "Ohne gemeinsame Pfade", lage="X")]
    es[0]["_kopf"]["lagen"] = lagen
    assert [(p["a"], p["b"]) for p in wr.paare_bilden(es, wr.Bestand([]))] == [
        (es[0]["kennung"], es[1]["kennung"]), (es[1]["kennung"], es[2]["kennung"])]


def test_paar_ungueltige_antworten_keine_warnliste_pro_paar():
    p, texte = paar_probe()
    gruppen = [[dict(p, paar_id="p%d" % n) for n in range(100)]]
    class Fake:
        def git(self, *args):
            return ""
        def modell_text(self, *args):
            return json.dumps([paar_antwort(paar_id="p%d" % n, urteil="unklar" if n % 2 else "ungueltig")
                               for n in range(100)] + [{"paar_id": "ausserhalb"}])
    z, warnungen = {"zitate_verworfen": 0, "paar_buendel_fehlgeschlagen": 0}, []
    melden, urteile, nicht = wr.paar_buendel_abarbeiten(
        Fake(), gruppen, list(texte.values()), "Paare", False, z, warnungen, ("x", "m"))
    assert melden == [] and urteile == {} and len(nicht) == 100
    assert z["nicht_beurteilt_paare_anzahl"] == 100 and warnungen == []


@pytest.mark.parametrize("fehler", [wr.WorkerFehler("Ablage nicht lesbar"),
                                    sqlite3.OperationalError("database is locked"),
                                    json.JSONDecodeError("Fall-Text defekt", "x", 0), KeyError("grund")])
def test_ablage_fehler_vor_jeder_modell_arbeit(tmp_path, capsys, fehler):
    (tmp_path / "regeln").mkdir()
    class Fake:
        aufrufe = []
        def offene_paar_faelle(self):
            self.aufrufe.append("ablage")
            raise fehler
        def git(self, *args):
            self.aufrufe.append("git")
            pytest.fail("Ablage muss vor der restlichen Arbeit lesbar sein")
        def modell_text(self, *args):
            self.aufrufe.append("modell")
            pytest.fail("Kein Modell-Aufruf bei defekter Pflichtquelle")
    fake = Fake()
    assert wr.main(["--json"], aussen=fake, root=tmp_path, heute=HEUTE) == 1
    out = capsys.readouterr()
    assert out.out == "" and "ABBRUCH:" in out.err and fake.aufrufe == ["ablage"]


def test_klartext_paar_zeigt_beide_seiten_vor_vorrang():
    p, texte = paar_probe()
    fall = wr.paar_urteil_pruefen(paar_antwort(), p, texte, neue_zaehlung())
    z = dict.fromkeys(("einheiten_gesamt", "buendel", "beurteilt", "vorschlaege", "zitate_verworfen",
                       "paare", "paar_buendel", "paare_beurteilt", "nicht_beurteilt_paare_anzahl", "einheiten_ohne_paar"), 0)
    text = wr.klartext({"nur_pruefen": False, "zaehlung": z, "melden": [fall], "paar_faelle_stand": [], "warnungen": []})
    assert "a: %s / b: %s" % (p["a"], p["b"]) in text
    assert "Vorrang: a" in text


@pytest.mark.parametrize("antwort", [[], [{"paar_id": "unbekannt", "urteil": "kein"}]])
def test_paar_buendel_ohne_zuordenbares_urteil_meldet_ausfall(antwort):
    p, texte = paar_probe()
    class Fake:
        def git(self, *args):
            return ""
        def modell_text(self, *args):
            return json.dumps(antwort)
    z, warnungen = {"zitate_verworfen": 0, "paar_buendel_fehlgeschlagen": 0}, []
    melden, urteile, nicht = wr.paar_buendel_abarbeiten(
        Fake(), [[p]], list(texte.values()), "Paare", False, z, warnungen, ("x", "m"))
    assert melden == [] and urteile == {} and nicht == {p["paar_id"]}
    assert z["paar_buendel_fehlgeschlagen"] == 1
    assert z["nicht_beurteilt_paare_anzahl"] == 1
    assert warnungen == ["Paar-Bündel 1 fehlgeschlagen: keine zuordenbaren Paar-Urteile"]


def test_ort_archiv_name_aus_wurzeln(monkeypatch):
    """Faengt: Bestand oder Eingang erkennen das Archiv an einem eigenen Literal statt an `wurzeln.ARCHIV_ORDNER`."""
    monkeypatch.setattr(wr.wurzeln, "ARCHIV_ORDNER", "_probe_archiv")
    bestand = wr.Bestand(["_probe_archiv/alt/x.md"])
    assert bestand.pruefen("x.md") == ("tot", "_probe_archiv/alt/x.md")

    class Aussen:
        def git(self, *args):
            return """_probe_archiv/alt/x.md
regeln/a.md
"""

    zahlen, stellen = wr.Historie(Aussen(), bestand).eingang("nadel", "ausser.md")
    assert sum(zahlen.values()) == 1 and stellen["regeln"] == ["regeln/a.md"]


def test_ort_eingang_wegwerf_name_aus_wurzeln(monkeypatch):
    """Faengt: der Eingang erkennt den Wegwerf-Ort an einem eigenen Literal statt an `wurzeln.RUNTIME_ORDNER`."""
    monkeypatch.setattr(wr.wurzeln, "RUNTIME_ORDNER", "_probe_runtime")

    class Aussen:
        def git(self, *args):
            return """_probe_runtime/alt.md
regeln/a.md
"""

    _, stellen = wr.Historie(Aussen(), wr.Bestand([])).eingang("nadel", "ausser.md")
    assert [p for liste in stellen.values() for p in liste] == ["regeln/a.md"]
