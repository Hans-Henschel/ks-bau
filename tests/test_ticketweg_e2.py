"""SYS-TICKETWEG-01 E2a (Ticket #677) - `ticket_sitzung.py landen` liest das Ticket:
`landen` schreibt in jedem Fall `Refs #<nr>` und schliesst nie (Halt 8, #1841); Wartetext ohne Marke -> Exit 2;
ein offener PR bekommt vor dem Einreihen den neuen Text.

Beispiele 1, 2, 3 und 8 des Bauplans (Karte E2a, Block Beispiele zur Abnahme) plus die
Erkennung am Text (echte Formen aus #481, #674, #678) und die lauten Fehlerwege.
Der Fake (`FAKE` in test_schlank_w3_landen) kennt dafuer `issue view`, `pr list` und
`pr edit --body-file`; Vorgabe von `issue view`: keine Marke, leerer Abschnitt, keine Kommentare.
Was der Fake NICHT beweist: das echte Offenbleiben des Tickets nach dem Merge
(GitHub-Verhalten von `Refs`), das Verhalten eines PR, der schon in der Merge-Warteschlange steht.
"""
import json
import sys

import pytest
from _gh_kommentar_seiten import seiten_gh  # #5423: rohe API-Attrappen auf Kopf/Einzelseiten.

from test_schlank_w3_beispiele import WURZEL
import test_schlank_w3_landen as _landen

welt = _landen.welt                                    # Fixture: gleicher Aufbau wie die Nachbar-Tests
integritaet_im_main = _landen.integritaet_im_main      # autouse: sauberer Integritaets-Checker in main
tool, ticket, gh_state = _landen.tool, _landen.ticket, _landen.gh_state

sys.path.insert(0, str(WURZEL / "scripts"))
import ticket_sitzung as ts  # noqa: E402

MARKE = "wartet-auf-hans"

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="nutzt die Git-Welt aus test_schlank_w3_landen (Wegwerf-Repos mit lokalem Bare-origin) und startet ticket_sitzung.py landen als Kindprozess; Ordner, Zweig und Remote gibt es nur in einem echten git",
    zustaendig="SYS-SCHLANK-01",
)


def state_setzen(w, **werte):
    s = gh_state(w) if w["state"].exists() else {"prs": [], "calls": [], "merges": []}
    s.update(werte)
    w["state"].write_text(json.dumps(s), encoding="utf-8")


def issue_setzen(w, nr="42", **felder):
    s = gh_state(w) if w["state"].exists() else {"prs": [], "calls": [], "merges": []}
    s.setdefault("issues", {}).setdefault(nr, {}).update(felder)
    w["state"].write_text(json.dumps(s), encoding="utf-8")


def aufrufe(w, *anfang):
    return [c for c in gh_state(w)["calls"] if c[:len(anfang)] == list(anfang)]


# --- Beispiele 1 bis 3 ----------------------------------------------------------------------

def test_1_marke_gesetzt_antrag_traegt_refs_statt_closes(welt):
    w = welt
    ticket(w)
    issue_setzen(w, labels=[{"name": MARKE}])
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert s["merges"] == [1]
    assert s["prs"][0]["body"].startswith("Refs #42\n")
    assert "Closes #42" not in s["prs"][0]["body"]
    assert MARKE in p.stdout and "Refs" in p.stdout        # die Ausgabe nennt es
    assert "Option für Hans" not in p.stdout               # Marke = Ticket nicht fertig, keine Option


def test_2_ohne_marke_und_ohne_wartetext_gibt_refs_und_nennt_die_option(welt):
    w = welt
    ticket(w)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    body = gh_state(w)["prs"][0]["body"]
    assert body.startswith("Refs #42\n") and "Closes" not in body
    assert "Option für Hans: Ticket schließen und archivieren" not in p.stdout   # E7.10e: Delegator schliesst
    assert not aufrufe(w, "issue", "close")


def test_3_letzter_kommentar_wartet_ohne_marke_haelt_mit_exit_2(welt):
    w = welt
    ticket(w)
    issue_setzen(w, comments=[{"body": "Wartet auf Hans: Ziel-Abnahme", "createdAt": "2026-10-30T10:00:00Z"}])
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"] == [] and s["merges"] == []                # nichts gelandet
    assert not aufrufe(w, "pr", "create")
    # beide Auswege stehen in der Meldung
    assert "Marke" in p.stderr and MARKE in p.stderr
    assert "bereinig" in p.stderr
    assert "Ziel-Abnahme" in p.stderr                          # nennt, was gefunden wurde


# --- Beispiel 8: offener PR ----------------------------------------------------------------

def offener_pr(w, body="Refs #42\n\nalter Text aus der gescheiterten Landung\n"):
    state_setzen(w, prs=[{"number": 1, "state": "OPEN", "isDraft": False, "mergeable": "UNKNOWN",
                          "headRefName": "ticket/42-probe", "labels": [], "body": body,
                          "title": "alt"}])


def test_8_offener_pr_wird_vor_dem_einreihen_nachgezogen(welt):
    w = welt
    ticket(w)
    offener_pr(w)
    issue_setzen(w, labels=[{"name": MARKE}])
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert len(s["prs"]) == 1                                  # kein zweiter PR
    assert s["prs"][0]["body"].startswith("Refs #42\n")
    assert "alter Text" not in s["prs"][0]["body"]
    # Reihenfolge: erst Nachziehen, dann Einreihen
    namen = [" ".join(c[:2]) + (" body" if "--body-file" in c else "") for c in s["calls"]]
    assert namen.index("pr edit body") < namen.index("pr comment")


def test_8_nachziehen_scheitert_exit_2_nichts_eingereiht(welt):
    w = welt
    ticket(w)
    offener_pr(w)
    issue_setzen(w, labels=[{"name": MARKE}])
    state_setzen(w, pr_edit_fehler=True)
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    s = gh_state(w)
    assert s["merges"] == [] and not aufrufe(w, "pr", "comment")   # nicht eingereiht
    assert "alter Text" in s["prs"][0]["body"]                    # kein stiller Rueckfall
    assert "ABBRUCH" in p.stderr


def test_8_pr_liste_nicht_lesbar_exit_2_nichts_eingereiht(welt):
    w = welt
    ticket(w)
    offener_pr(w)
    state_setzen(w, pr_list_fehler=True)
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert gh_state(w)["merges"] == [] and not aufrufe(w, "pr", "comment")
    assert "ABBRUCH" in p.stderr


def test_ohne_offenen_pr_legt_pr_landen_an(welt):
    w = welt
    ticket(w)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert not [c for c in aufrufe(w, "pr", "edit") if "--body-file" in c]   # leere Liste: nichts nachzuziehen
    assert len(aufrufe(w, "pr", "create")) == 1


# --- lauter Fehlerweg bei Ticket-Lesen -----------------------------------------------------

def test_ticket_nicht_lesbar_exit_2_kein_rueckfall(welt):
    w = welt
    ticket(w)
    state_setzen(w, issue_fehler=True)
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"] == [] and s["merges"] == []
    assert "ABBRUCH" in p.stderr


def test_ticket_antwort_unlesbar_exit_2(welt):
    w = welt
    ticket(w)
    state_setzen(w, issue_roh="das ist kein JSON")
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert gh_state(w)["prs"] == []
    assert "ABBRUCH" in p.stderr


def test_marke_und_wartetext_zusammen_schliessen_nicht(welt):
    # Die Marke gewinnt: kein Halt, Refs.
    w = welt
    ticket(w)
    issue_setzen(w, labels=[{"name": MARKE}],
                 comments=[{"body": "Wartet auf Hans: Ziel-Abnahme", "createdAt": "x"}])
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["prs"][0]["body"].startswith("Refs #42\n")


# --- offene Unter-Tickets (#721) -----------------------------------------------------------

def unter(*staende):
    return {"nodes": [{"number": 100 + i, "state": s} for i, s in enumerate(staende)],
            "totalCount": len(staende)}


def test_721_offenes_unterticket_gibt_refs_und_nennt_es(welt):
    w = welt
    ticket(w)
    issue_setzen(w, subIssues=unter("CLOSED", "OPEN"))
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    body = gh_state(w)["prs"][0]["body"]
    assert body.startswith("Refs #42\n") and "Closes" not in body
    assert "#101" in p.stdout and "#100" not in p.stdout and "Refs" in p.stdout
    assert "Option für Hans" not in p.stdout               # offenes Unter-Ticket = nicht fertig, keine Option


def test_721_alle_unter_tickets_zu_gibt_refs_und_option(welt):
    w = welt
    ticket(w)
    issue_setzen(w, subIssues=unter("CLOSED", "CLOSED"))
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["prs"][0]["body"].startswith("Refs #42\n")
    assert "Option für Hans: Ticket schließen und archivieren" not in p.stdout


def test_721_subissues_fehlt_oder_leer_gibt_refs(welt):
    w = welt
    ticket(w)
    issue_setzen(w, subIssues={"nodes": [], "totalCount": 0})
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["prs"][0]["body"].startswith("Refs #42\n")


def test_721_wartetext_und_offenes_unterticket_haelt_mit_exit_2(welt):
    w = welt
    ticket(w)
    issue_setzen(w, subIssues=unter("OPEN"),
                 comments=[{"body": "Wartet auf Hans: Ziel-Abnahme", "createdAt": "2026-10-30T10:00:00Z"}])
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"] == [] and s["merges"] == []
    assert "ABBRUCH" in p.stderr and MARKE in p.stderr


@pytest.mark.parametrize("kaputt", [
    "kein Objekt",
    {"nodes": "x"},
    {"nodes": ["x"]},
    {"nodes": [{"number": 1}]},
    [], False, 0, "",
    {"nodes": False},
    {"nodes": [{"number": 1, "state": "UNKNOWN"}]},
])
def test_721_unbrauchbares_subissues_exit_2_kein_pr(welt, kaputt):
    w = welt
    ticket(w)
    issue_setzen(w, subIssues=kaputt)
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"] == [] and s["merges"] == []
    assert "ABBRUCH" in p.stderr and "nichts gelandet" in p.stderr


def test_721_marke_und_unbrauchbares_subissues_haelt_mit_exit_2(welt):
    w = welt
    ticket(w)
    issue_setzen(w, labels=[{"name": MARKE}], subIssues=[])
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"] == [] and s["merges"] == []
    assert "ABBRUCH" in p.stderr


# --- Erkennung am Text (rein, ohne Fake) ---------------------------------------------------

def kommentar(text):
    return [{"body": text, "createdAt": "2026-10-30T10:00:00Z"}]


@pytest.mark.parametrize("body", [
    "## Wartet auf Hans\r\n\r\nFreier Text ohne Zeilenform, der etwas verlangt.\r\n",      # #678
    "## Wartet auf Hans\n<!-- Nichts -->\nDie Abnahme des Ziels\n",
    "## Ziel\nx\n## Wartet auf Hans\nZiel-Abnahme\n## Weiteres\nNichts\n",
])
def test_abschnitt_mit_text_haelt_an(body):
    assert ts._wartet_fund(body, []) is not None


@pytest.mark.parametrize("body", [
    "## Wartet auf Hans\r\n\r\nNichts. Start der Ticket-Sitzung durch Hans.\r\n",
    "## Wartet auf Hans\n\nNichts offen (geparkt in #12)\n",
    "## Wartet auf Hans\r\n\r\n---\r\nUmzug Schritt 4 verlangt noch eine Pruefung\r\n",    # nur Fuss-Block
    "## Wartet auf Hans\n<!-- Hans-Sache eintragen -->\n\n",
    "## Wartet auf Hans\r\nnichts\r\nEine zweite Zeile mit Inhalt\r\n",                   # Text beginnt mit Nichts
    "## Wartet auf Hans\n\n## Weiteres\nIrgendein Text\n",
    "## Ziel\nEin Text, der \"Wartet auf Hans\" nur erwaehnt\n",
    "",
    None,
])
def test_abschnitt_leer_oder_nichts_geht_durch(body):
    assert ts._wartet_fund(body, []) is None


def test_abschnitt_endet_an_naechster_ueberschrift_und_am_fuss_block():
    body = "## Wartet auf Hans\nNichts\n## Anderes\nWartet auf Hans: kein Kommentar, nur Abschnitt\n---\nFuss"
    assert ts._wartet_fund(body, []) is None


@pytest.mark.parametrize("text", [
    "Wartet auf Hans: Ziel-Abnahme",
    "**Wartet auf Hans:** Ziel-Abnahme (Form von #481)",
    "Stand\n\nwartet auf hans: Entscheidung zum Weg\n",
    "Text davor\r\n**Wartet auf Hans**: Abnahme\r\n",
])
def test_letzter_kommentar_mit_wartezeile_haelt_an(text):
    assert ts._wartet_fund(None, kommentar(text)) is not None


@pytest.mark.parametrize("text", [
    "Wartet auf Hans: Nichts",                                   # Form von #674
    "**Wartet auf Hans:** Nichts. Alles abgenommen.",
    "Einfach ein Kommentar ohne die Zeile",
    "Hans wartet nicht, wir warten auf Hans-Antwort im Text",
    "",
])
def test_letzter_kommentar_ohne_wartezeile_oder_mit_nichts_geht_durch(text):
    assert ts._wartet_fund(None, kommentar(text)) is None


def test_fremder_kommentar_verdeckt_keine_offene_stand_zeile():
    alt = {"body": "Wartet auf Hans: alte Sache", "createdAt": "1"}
    neu = {"body": "Nur ein Zwischenstand", "createdAt": "2"}
    assert ts._wartet_fund(None, [alt, neu])[1] == "alte Sache"
    assert ts._wartet_fund(None, [neu, alt]) is not None


def test_kommentare_oder_body_fehlen_ist_kein_fehler():
    assert ts._wartet_fund(None, None) is None
    assert ts._wartet_fund(None, [{"createdAt": "1"}]) is None


def test_pr_text_ohne_vorlage_kein_minimal_rueckfall(tmp_path):
    with pytest.raises(ValueError, match="Vorlage erforderlich"):
        ts._pr_text(tmp_path, "42")


@pytest.mark.parametrize("ticket_repo, kopf", [
    ("", "Refs #42\n"),                                                       # normal, Marke, Aktivierung, --papier
    ("Hans-Henschel/kalter-stern", "Refs Hans-Henschel/kalter-stern#42\n"),   # Fremd-Weg
])
# W-HT-7 (#1871): vormals test_pr_text_kopfzeile_ist_immer_refs; Closes nur bei Schalter abschluss=aus.
def test_pr_text_kopfzeile_ist_standard_refs(monkeypatch, tmp_path, ticket_repo, kopf):
    """Beispiel 1 (#1841) unter W-HT-7: ohne Schalter nie `Closes`; `Closes` nur bei `abschluss="aus"`."""
    import types
    monkeypatch.setattr(ts, "git", lambda *a, **k: types.SimpleNamespace(stdout=""))
    monkeypatch.setattr(ts.halte_tafel, "_gh", seiten_gh(lambda args, zeit, eingabe=None: ("[[]]", None), kommentar_api=True))  # #5423  # kein echter gh-Zugriff
    text = ts._pr_text(tmp_path, "42", uebergabe="## Was und warum\nx\n", ticket_repo=ticket_repo)
    assert text.startswith(kopf) and "Closes" not in text
    for stellung in ("an", "semi"):
        assert ts._pr_text(tmp_path, "42", uebergabe="## Was und warum\nx\n", ticket_repo=ticket_repo,
                           abschluss=stellung).startswith(kopf)
    aus = ts._pr_text(tmp_path, "42", uebergabe="## Was und warum\nx\n", ticket_repo=ticket_repo, abschluss="aus")
    assert aus.startswith(kopf.replace("Refs", "Closes", 1))
    with pytest.raises(TypeError):
        ts._pr_text(tmp_path, "42", schliessen=True, uebergabe="x")


def test_aktivierung_gibt_refs_nimmt_beide_marken_ab_ticket_bleibt_offen(welt):
    """Beispiel 3 (#1841), Bau-System-Weg: `wartet-auf-hans` + genau `grund:aktivierung`."""
    w = welt
    ticket(w)
    issue_setzen(w, labels=[{"name": MARKE}, {"name": "grund:aktivierung"}],
                 body="## Wartet auf Hans\nNur die Aktivierung der Warteschlange\n")
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["prs"][0]["body"].startswith("Refs #42\n")
    assert "schliesst das" not in p.stdout and not aufrufe(w, "issue", "close")
    assert "Marken wartet-auf-hans und grund:aktivierung an Ticket #42 abgenommen." in p.stdout
    assert "Option für Hans: Ticket schließen und archivieren" not in p.stdout


# --- E2b: Uebergabe (Beispiele 4 und 8, Randfaelle) ---------------------------

def uebergabe_text(inhalt="keine", leer=None):
    return "".join("## %s\n%s\n\n" % (kopf, "" if kopf == leer else inhalt)
                   for kopf in ts.UEBERGABE_PFLICHT_ABSCHNITTE)


def test_e2b_pflicht_abschnitte_wortgleich_zur_vorlage():
    import re
    vorlage = (WURZEL / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    abschnitte = tuple(re.findall(r"^## (.+)$", vorlage, re.MULTILINE))
    # Bedingte Abschnitte (Dauerwissen, Plan E-2) stehen in der Vorlage, sind aber keine festen Pflichten.
    assert ts.UEBERGABE_BEDINGTE_ABSCHNITTE == ("Dauerwissen",)
    assert tuple(a for a in abschnitte if a not in ts.UEBERGABE_BEDINGTE_ABSCHNITTE) == ts.UEBERGABE_PFLICHT_ABSCHNITTE
    assert set(abschnitte) == set(ts.UEBERGABE_PFLICHT_ABSCHNITTE) | set(ts.UEBERGABE_BEDINGTE_ABSCHNITTE)
    # #3236 E9.4: Pruef-Funde ist die zehnte Pflicht; Reihenfolge/Exaktheit bleiben geprueft.
    assert len(ts.UEBERGABE_PFLICHT_ABSCHNITTE) == 10


def test_e2b_beispiel4_leere_modelle_exit2_ausfuellen_landet(welt):
    # V1: echter CLI-Weg wie E2a; Parser-Randfaelle unten in-process.
    ordner = ticket(welt)
    pfad = ordner / "Uebergabe.md"
    pfad.write_text(uebergabe_text(leer="Modelle je Rolle"), encoding="utf-8")
    p = tool(welt, "landen", "42")
    assert p.returncode == 2 and "Modelle je Rolle" in p.stderr and str(pfad) in p.stderr
    assert gh_state(welt)["prs"] == []
    pfad.write_text(uebergabe_text(inhalt="- Bau: GO"), encoding="utf-8")
    p = tool(welt, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(welt)["merges"] == [1]


@pytest.mark.parametrize("inhalt", ["keine", "KEINE", "KeInE", "- Bau: GO"])
def test_e2b_inhalt_und_crlf_bleiben_unveraendert(tmp_path, monkeypatch, inhalt):
    monkeypatch.setattr(ts, "_exclude_pfad", lambda o: tmp_path / "exclude")
    text = uebergabe_text(inhalt).replace("\n", "\r\n")
    (tmp_path / "Uebergabe.md").write_bytes(text.encode("utf-8"))
    assert ts._uebergabe_lesen(tmp_path) == (text, None)


@pytest.mark.parametrize("inhalt", [
    "", " \t", "- rein:\n- Bau:  ", "* Audit:\n+ Quelle:",
    "- [ ] Konflikt geloest\n- [x] fertig\n- [X] auch fertig",
    "<!-- einzeilig -->", "<!-- mehrzeilig\n## Fake\nInhalt\n-->",
    "<!-- Kommentar -->\n- rein:\n- [ ] offen",
])
def test_e2b_alle_leeren_abschnitte_gemeinsam(tmp_path, monkeypatch, inhalt):
    monkeypatch.setattr(ts, "_exclude_pfad", lambda o: tmp_path / "exclude")
    (tmp_path / "Uebergabe.md").write_text(uebergabe_text(inhalt), encoding="utf-8")
    text, meldung = ts._uebergabe_lesen(tmp_path)
    assert text is None and str(tmp_path / "Uebergabe.md") in meldung
    assert all(kopf in meldung for kopf in ts.UEBERGABE_PFLICHT_ABSCHNITTE)


def test_e2b_fehlende_ueberschrift_und_abschnittsende(tmp_path, monkeypatch):
    monkeypatch.setattr(ts, "_exclude_pfad", lambda o: tmp_path / "exclude")
    text = uebergabe_text(leer="Modelle je Rolle").replace("## Werkzeug-Funde\nkeine\n", "")
    text = text.replace("## Kontext-Füllstand", "## Zusatz\nkein Modell\n## Kontext-Füllstand")
    (tmp_path / "Uebergabe.md").write_text(text, encoding="utf-8")
    _, meldung = ts._uebergabe_lesen(tmp_path)
    assert "Werkzeug-Funde" in meldung and "Modelle je Rolle" in meldung


def test_e2b_fehlende_datei_anlage_exclude_und_zweiter_lauf(welt):
    # V1: echte CLI-Laeufe pruefen Anlage und Wiederholung samt PR.
    ordner = ticket(welt)
    pfad = ordner / "Uebergabe.md"
    pfad.unlink()
    exclude = welt["klon"] / ".git" / "info" / "exclude"
    exclude.write_text("# erhalten\n/Auftrag.md", encoding="utf-8")
    p = tool(welt, "landen", "42")
    assert p.returncode == 2 and str(pfad) in p.stderr
    vorlage = (ordner / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    assert pfad.read_text(encoding="utf-8") == "".join(vorlage.splitlines(keepends=True)[1:])
    assert exclude.read_text(encoding="utf-8") == "# erhalten\n/Auftrag.md\n/Uebergabe.md\n"
    assert gh_state(welt)["prs"] == []
    pfad.write_text(uebergabe_text(), encoding="utf-8")
    p = tool(welt, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert exclude.read_text(encoding="utf-8").count("/Uebergabe.md") == 1
    assert "Uebergabe.md" not in _landen.git(ordner, "ls-tree", "-r", "--name-only", "HEAD").stdout.splitlines()


def test_e2b_fehlende_vorlage_exit2_ohne_dateianlage(welt):
    ordner = ticket(welt)
    (ordner / "Uebergabe.md").unlink()
    _landen.git(ordner, "rm", ".github/pull_request_template.md")
    _landen.git(ordner, "commit", "-m", "Vorlage fehlt")
    p = tool(welt, "landen", "42")
    assert p.returncode == 2 and "Vorlage erforderlich" in p.stderr
    assert not (ordner / "Uebergabe.md").exists() and gh_state(welt)["prs"] == []


def test_e2b_ticket_dann_uebergabe_vor_fetch_und_rebase(welt, monkeypatch, capsys):
    ordner = ticket(welt)
    (ordner / "Uebergabe.md").write_text(uebergabe_text(leer="Modelle je Rolle"), encoding="utf-8")
    monkeypatch.chdir(welt["klon"])
    folge = []
    echt_git, echt_lesen = ts.git, ts._uebergabe_lesen

    def git(*args, **kwargs):
        assert args[0] not in ("fetch", "rebase")
        return echt_git(*args, **kwargs)

    def lage(*args):
        folge.append("ticket")
        return True, 0

    def lesen(*args):
        folge.append("uebergabe")
        return echt_lesen(*args)

    monkeypatch.setattr(ts, "git", git)
    monkeypatch.setattr(ts, "_ticket_lage", lage)
    monkeypatch.setattr(ts, "_uebergabe_lesen", lesen)
    assert ts.main(["landen", "42", "--worktrees-dir", str(welt["wt"])]) == 2
    assert folge == ["ticket", "uebergabe"] and "Modelle je Rolle" in capsys.readouterr().err


def test_e2b_beispiel8_offener_pr_bekommt_uebergabe(welt):
    # V1: echter CLI-Weg bis zum Fake-GitHub wie Beispiel 8 oben.
    ordner = ticket(welt)
    text = uebergabe_text("Sitzungsinhalt bleibt **unveraendert**.")
    (ordner / "Uebergabe.md").write_text(text, encoding="utf-8")
    offener_pr(welt)
    issue_setzen(welt, labels=[{"name": MARKE}])
    p = tool(welt, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    body = gh_state(welt)["prs"][0]["body"]
    assert body == "Refs #42\nOffene Halte-Zeilen: 0\n\n" + text.replace("## Was und warum\n", "## Was und warum\n- Ticket-Arbeit\n", 1)
    calls = gh_state(welt)["calls"]
    edit = next(i for i, c in enumerate(calls) if c[:2] == ["pr", "edit"] and "--body-file" in c)
    einreihen = next(i for i, c in enumerate(calls) if c[:2] == ["pr", "comment"])
    assert edit < einreihen


# --- W-HT-3: PR-Zeile "Offene Halte-Zeilen" (R2: nur Information, nie ein Tor) --------------------

def _protokoll(kid, url, schluessel="h4"):
    kopf = "## Halt-Protokoll 2026-11-13 (ticket-42) \u2014 %s \u00b7 semi" % schluessel
    return {"id": kid, "created_at": "2026-11-13T10:00:0%sZ" % kid, "body": kopf + "\nFrage: f\n", "html_url": url}


def _abhaken(kid, zeile):
    kopf = "## Halt-Abhaken 2026-11-13 (ticket-42) \u2014 Zeile %s \u00b7 abgehakt" % zeile
    return {"id": kid, "created_at": "2026-11-13T11:00:0%sZ" % kid, "body": kopf, "html_url": "u"}


def _pr_text_mit(monkeypatch, tmp_path, kommentare, ticket_repo=""):
    """Kommentare im Roh-Format der GitHub-API; gelesen wird ueber die echte `_kommentare_lesen`-Aufbereitung."""
    import types
    monkeypatch.setattr(ts, "git", lambda *a, **k: types.SimpleNamespace(stdout=""))
    monkeypatch.setattr(ts.halte_tafel, "_gh",
                        seiten_gh(lambda args, zeit, eingabe=None: (json.dumps([kommentare]), None), kommentar_api=True))  # #5423
    return ts._pr_text(tmp_path, "42", uebergabe="## Was und warum\nx\n", ticket_repo=ticket_repo)


def test_pr_text_halte_zeilen_null(monkeypatch, tmp_path):
    text = _pr_text_mit(monkeypatch, tmp_path, [])
    assert text.startswith("Refs #42\nOffene Halte-Zeilen: 0\n\n## Was und warum")
    assert "R\u00fcckholweg" not in text


def test_pr_text_halte_zeilen_zwei_mit_links_und_abgehakte_zaehlen_nicht(monkeypatch, tmp_path):
    k = [_protokoll("1", "https://github.com/o/r/issues/42#issuecomment-1"),
         _protokoll("2", "https://github.com/o/r/issues/42#issuecomment-2", "h5"),
         _protokoll("3", "https://github.com/o/r/issues/42#issuecomment-3", "h7"),
         _abhaken("4", "3")]
    text = _pr_text_mit(monkeypatch, tmp_path, k)
    assert text.startswith("Refs #42\nOffene Halte-Zeilen: 2\n")
    assert "- https://github.com/o/r/issues/42#issuecomment-1\n" in text
    assert "- https://github.com/o/r/issues/42#issuecomment-2\n" in text
    assert "issuecomment-3" not in text
    assert "R\u00fcckg\u00e4ngig-Antrag (Revert) im Zweig des Tickets" in text


def test_pr_text_halte_zeilen_nicht_lesbar_kein_abbruch_keine_null(monkeypatch, tmp_path, capsys):
    import types
    monkeypatch.setattr(ts, "git", lambda *a, **k: types.SimpleNamespace(stdout=""))
    monkeypatch.setattr(ts.halte_tafel, "_gh",
                        lambda args, zeit, eingabe=None: (None, "gh ohne Antwort nach 8 s"))
    text = ts._pr_text(tmp_path, "42", uebergabe="## Was und warum\nx\n")
    assert text.startswith("Refs #42\nOffene Halte-Zeilen: nicht lesbar (gh ohne Antwort nach 8 s)\n")
    assert "Halte-Zeilen: 0" not in text
    assert "WARNUNG Halte-Zeilen" in capsys.readouterr().err


def test_pr_text_halte_zeile_ohne_html_url_ist_nicht_lesbar_kein_leerer_link(monkeypatch, tmp_path, capsys):
    k = [_protokoll("1", "https://github.com/o/r/issues/42#issuecomment-1")]
    del k[0]["html_url"]
    text = _pr_text_mit(monkeypatch, tmp_path, k)
    assert text.startswith("Refs #42\nOffene Halte-Zeilen: nicht lesbar (")
    assert "html_url" in text.splitlines()[1] and "Kommentar 0" in text.splitlines()[1]
    assert "Halte-Zeilen: 1" not in text and "- \n" not in text
    assert "WARNUNG Halte-Zeilen" in capsys.readouterr().err


@pytest.mark.parametrize("feld", ["id", "created_at", "body"])
def test_pr_text_halte_zeile_ohne_pflichtfeld_ist_nicht_lesbar(monkeypatch, tmp_path, feld):
    k = [_protokoll("1", "https://github.com/o/r/issues/42#issuecomment-1")]
    del k[0][feld]
    text = _pr_text_mit(monkeypatch, tmp_path, k)
    assert text.startswith("Refs #42\nOffene Halte-Zeilen: nicht lesbar (") and feld in text.splitlines()[1]


def test_pr_text_halte_zeilen_fremdrepo_liest_dessen_ticket(monkeypatch, tmp_path):
    import types
    gesehen = []
    monkeypatch.setattr(ts, "git", lambda *a, **k: types.SimpleNamespace(stdout=""))
    monkeypatch.setattr(ts.halte_tafel, "_gh",
                        seiten_gh(lambda args, zeit, eingabe=None: (gesehen.append(args[1]) or "[[]]", None), kommentar_api=True))  # #5423
    ts._pr_text(tmp_path, "42", uebergabe="## Was und warum\nx\n", ticket_repo="Hans-Henschel/kalter-stern")
    # #5423: kleine Kommentar-Lesung ohne Kopf; der eine Aufruf bleibt im fremden Repo.
    assert gesehen == ["repos/Hans-Henschel/kalter-stern/issues/42/comments?per_page=100"]


def test_landen_mit_offener_halte_zeile_landet_und_nennt_sie_im_pr(welt):
    w = welt
    ticket(w)
    issue_setzen(w, labels=[{"name": MARKE}])
    state_setzen(w, ticket_kommentare=[_protokoll("1", "https://github.com/o/r/issues/42#issuecomment-1")])
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert s["merges"] == [1]
    assert s["prs"][0]["body"].startswith("Refs #42\nOffene Halte-Zeilen: 1\n- https://github.com/o/r/issues/42#issuecomment-1\n")


def test_landen_mit_nicht_lesbaren_kommentaren_landet_trotzdem(welt):
    w = welt
    ticket(w)
    issue_setzen(w, labels=[{"name": MARKE}])
    state_setzen(w, ticket_kommentare_fehler=True)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert s["merges"] == [1]
    assert "Offene Halte-Zeilen: nicht lesbar (" in s["prs"][0]["body"]
    assert "WARNUNG Halte-Zeilen" in p.stderr

# W2 #3189: entfernte bzw. umbenannte Test-IDs sind im Commit per Test-entfernt abgemeldet (E3 Leser, E4 Halt-Spur, E2 dauerhafter Beleg).
