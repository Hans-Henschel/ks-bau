"""Beispiel-Tests SYS-SCHLANK-01 L5: Beispiel-Vergleich in `ticket_sitzung landen`.

Echtes Git (Bare-origin + Klon + Ticket-Ordner) wie die L2b-Tests; `gh` und die Landungs-Funktion
laufen ueber den Fake aus test_schlank_w3_landen. Beispiele 1-4 laufen als Unterprozess (der echte
Aufruf), Beispiel 5 in-process, weil der Kommentar-Weg ueber die Naht `ts._gh` geht (kein Netz).
Beispiel-Nummern sind die des Bauauftrags W-SCHLANK-UMZUG-L5-1.
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

import test_schlank_w3_landen as _landen

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

welt = _landen.welt          # Fixture-Weitergabe (wie in test_ticket_sitzung.py)
tool, gh_state, git = _landen.tool, _landen.gh_state, _landen.git

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SKRIPTE))
import gate_vorflug as gv  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

PLAN = f"{_REL_VORHABEN}/bauplaene/BAUPLAN_L5PROBE.md"
TESTDATEI = "pruef/probe_check.py"
HANS = "2026-10-29 · Hans: Beispiele neu abgenommen"
BEISPIELE = ("1. **Gegeben** ein Ticket, **wenn** es landet, **dann** Vergleich.\n"
             "2. **Gegeben** ein Block, **wenn** er fehlt, **dann** Stopp.\n")


def schreibe(ordner, rel, text):
    pfad = Path(ordner) / rel
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(text.encode("utf-8"))      # LF, unabhaengig von autocrlf


def commit(ordner, nachricht):
    git(ordner, "add", "-A")
    git(ordner, "commit", "-m", nachricht)
    return git(ordner, "rev-parse", "HEAD").stdout.strip()


def plan_text(ordner, beispiele=BEISPIELE, test_inhalt="def test_x():\n    assert 1 == 1\n"):
    """Plan mit gueltig abgenommenem Block; die Test-Datei wird im Ordner mitgeschrieben."""
    schreibe(ordner, TESTDATEI, test_inhalt)
    ziffer_test, abw = gv._beispiel_test_datei_ziffer(TESTDATEI, str(ordner))
    assert abw is None
    entwurf = ("# L5-Probe\n\n### Beispiele zur Abnahme\n\n%s**Test:** %s · Prüfziffer %s\n"
               % (beispiele, TESTDATEI, ziffer_test))
    block = gv.beispiel_bloecke(entwurf, str(ordner))[0]
    return (entwurf + "**Abnahme:** Hans 2026-10-29 · ja · Prüfziffer %s\n" % block["abnahme_ziffer"],
            block["abnahme_ziffer"])


def papier_stubs(ordner):
    schreibe(ordner, "scripts/papier_check.py", "raise SystemExit(0)\n")
    schreibe(ordner, "scripts/docwacht_bauplan_waechter.py",
             "def docwacht_tor(pfade, moment, **kw):\n    return 'weiter', []\n")
    schreibe(ordner, "integrity_check.py", "print(' Summe: 0 WARN, 0 FAIL')\n")


def main_vorbereiten(w, mit_plan=False):
    """Pruefer-Attrappen (und optional den abgenommenen Plan) auf origin/main; Ticket zweigt danach ab."""
    git(w["klon"], "fetch", "origin")
    papier_stubs(w["klon"])
    ziffer = None
    if mit_plan:
        text, ziffer = plan_text(w["klon"])
        schreibe(w["klon"], PLAN, text)
    commit(w["klon"], "Pruefer-Attrappen")
    git(w["klon"], "push", "origin", "main")
    return ziffer


def ticket_ohne_arbeit(w, nr="42"):
    p = tool(w, "start", nr, "--kurz", "probe")
    assert p.returncode == 0, p.stderr
    return w["wt"] / nr


def kontra_vermerk(w, text):
    """#5625: neuer Bauplan braucht beim Landen einen Kontra-Kommentar am Ticket 42 (gh-Fake)."""
    import pruef_zeilen as pz
    body = pz.baue_kommentar(
        station="kontra", pruef_kennung="k1", fingerabdruck="a" * 64,
        plan_paare=[(PLAN, pz.inhalt_hash(text))], urteile=[("claude/m", "GO")],
        fundstelle="k.log", einwaende=[], fuellstand="10 % · test")
    s = (json.loads(w["state"].read_text(encoding="utf-8")) if w["state"].exists()
         else {"prs": [], "calls": [], "merges": []})
    s.setdefault("issues", {}).setdefault("42", {})["comments"] = [
        {"url": "https://github.com/o/r/issues/42#issuecomment-1", "body": body}]
    w["state"].write_text(json.dumps(s), encoding="utf-8")


def keine_antraege(w):
    s = gh_state(w) if w["state"].exists() else {"prs": [], "merges": []}
    return s["prs"] == [] and s["merges"] == []


# --- Beispiel 1: kein Bauplan im Ticket ---------------------------------------------------------

def test_l5_beispiel1_ohne_bauplan_hinweis_und_weiter(welt):
    w = welt
    main_vorbereiten(w)
    ordner = ticket_ohne_arbeit(w)
    schreibe(ordner, "b.txt", "b\n")
    schreibe(ordner, f"{_REL_VORHABEN}/memos/MEMO_ANDERES.md", "# anderes Papier\n")
    commit(ordner, "Code und anderes Papier")
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "kein Beispiel-Vergleich möglich" in p.stdout and "kein Plan-Papier" in p.stdout
    assert p.stdout.index("kein Beispiel-Vergleich") < p.stdout.index("[landen]")
    assert gh_state(w)["merges"] == [1]


# --- Beispiel 2: Bauplan mit unveraendert passendem Block ----------------------------------------

def test_l5_beispiel2_passender_block_gruen_mit_zahl_und_ziffern(welt):
    w = welt
    main_vorbereiten(w)
    ordner = ticket_ohne_arbeit(w)
    text, ziffer = plan_text(ordner)
    schreibe(ordner, PLAN, text)
    commit(ordner, "Plan mit Abnahme")
    kontra_vermerk(w, text)
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "🟢 1 Papier(e)" in p.stdout and ziffer in p.stdout
    assert p.stdout.index("🟢 1 Papier(e)") < p.stdout.index("[landen]")
    assert gh_state(w)["merges"] == [1]


def test_l5_geaendert_und_zurueckgesetzt_zaehlt_das_papier_trotz_leerem_netto_diff(welt):
    w = welt
    main_vorbereiten(w, mit_plan=True)
    ordner = ticket_ohne_arbeit(w)
    original = (ordner / PLAN).read_bytes()
    schreibe(ordner, PLAN, original.decode("utf-8") + "\nZusatz\n")
    commit(ordner, "Plan angefasst")
    (ordner / PLAN).write_bytes(original)
    commit(ordner, "Plan zurueck")
    assert git(ordner, "diff", "--name-only", "origin/main...HEAD").stdout.strip() == ""
    p = tool(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "🟢 1 Papier(e)" in p.stdout, "Manifest muss das berührte Papier trotz leerem Netto-Diff führen"


# --- Beispiel 3: Beispiel-Zeile oder Test-Datei geaendert ---------------------------------------

@pytest.mark.parametrize("aendern", ["beispiel_zeile", "test_datei"])
def test_l5_beispiel3_abweichende_ziffer_bricht_mit_exit2_hans_go_hilft_nicht(welt, aendern):
    w = welt
    main_vorbereiten(w)
    ordner = ticket_ohne_arbeit(w)
    text, ziffer = plan_text(ordner)
    schreibe(ordner, PLAN, text)
    commit(ordner, "Plan mit Abnahme")
    if aendern == "beispiel_zeile":
        schreibe(ordner, PLAN, text.replace("dann** Vergleich", "dann** ANDERER Vergleich"))
    else:
        schreibe(ordner, TESTDATEI, "def test_x():\n    assert 1 == 2\n")
    commit(ordner, "nach der Abnahme veraendert")
    main_vorher = git(w["klon"], "rev-parse", "origin/main").stdout
    for extra in ((), ("--beispiele-hans-go", HANS)):
        p = tool(w, "landen", "42", *extra)
        assert p.returncode == 2, p.stdout + p.stderr
        assert PLAN in p.stdout and ziffer in p.stdout and "gerechnet" in p.stdout
        assert "Beispiel-Vergleich nicht bestanden" in p.stderr and "landen 42" in p.stderr
        assert keine_antraege(w)
        git(w["klon"], "fetch", "origin")
        assert git(w["klon"], "rev-parse", "origin/main").stdout == main_vorher


# --- Beispiel 4: Block entfernt/ersetzt ---------------------------------------------------------

def _block_entfernen(ordner):
    schreibe(ordner, PLAN, "# L5-Probe\n\nOhne Beispiel-Block.\n")
    return commit(ordner, "Block entfernt")


def test_l5_beispiel4_entfernter_block_der_an_der_basis_stand_bricht_ab(welt):
    w = welt
    ziffer = main_vorbereiten(w, mit_plan=True)
    ordner = ticket_ohne_arbeit(w)
    _block_entfernen(ordner)
    basis = git(ordner, "merge-base", "origin/main", "HEAD").stdout.strip()
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert PLAN in p.stdout and ("Block mit Ziffer %s fehlt" % ziffer) in p.stdout
    assert basis in p.stdout, "letzter Commit, der die Ziffer trug, muss genannt sein"
    assert "Beispiel-Vergleich nicht bestanden" in p.stderr
    assert keine_antraege(w)


def test_l5_beispiel4_block_nur_in_einem_ticket_commit_gilt_ebenfalls(welt):
    w = welt
    main_vorbereiten(w)
    ordner = ticket_ohne_arbeit(w)
    text, ziffer = plan_text(ordner)
    schreibe(ordner, PLAN, text)
    mit_block = commit(ordner, "Plan mit Abnahme")
    _block_entfernen(ordner)
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert ("Block mit Ziffer %s fehlt" % ziffer) in p.stdout and mit_block in p.stdout
    assert keine_antraege(w)


def test_l5_im_ticket_geloeschtes_papier_ist_fehlender_block(welt):
    w = welt
    ziffer = main_vorbereiten(w, mit_plan=True)
    ordner = ticket_ohne_arbeit(w)
    git(ordner, "rm", "-q", PLAN)
    git(ordner, "commit", "-m", "Plan geloescht")
    p = tool(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert PLAN in p.stdout and ("Block mit Ziffer %s fehlt" % ziffer) in p.stdout
    assert keine_antraege(w)


# --- Beispiel 5: Hans-Go + Kommentar am Ticket (in-process, Naht ts._gh) ---------------------------

def _modul():
    spec = importlib.util.spec_from_file_location("ticket_sitzung_l5_test", SKRIPTE / "ticket_sitzung.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class KommentarGh:
    def __init__(self, fehler=None):
        self.fehler, self.aufrufe = fehler, []

    def __call__(self, *args):
        self.aufrufe.append(args)
        if self.fehler:
            sys.exit("ABBRUCH: `gh issue comment` fehlgeschlagen: %s Nichts angelegt." % self.fehler)
        return ""


def _landen_inproc(w, monkeypatch, gh, *extra):
    monkeypatch.chdir(w["klon"])
    for k in ("KS_GH_BIN", "KS_FAKE_GH_STATE", "KS_TAFEL_ROOT", "GIT_EDITOR"):
        monkeypatch.setenv(k, w["env"][k])
    ts = _modul()
    monkeypatch.setattr(ts, "_gh", gh)
    monkeypatch.setattr(ts, "_board_abgleich", lambda: None)      # Board-Abgleich (#970) ist hier nicht Gegenstand
    return ts.main(["landen", "42", "--worktrees-dir", str(w["wt"]), *extra])


def _ersetzter_block(w):
    ziffer = main_vorbereiten(w, mit_plan=True)
    ordner = ticket_ohne_arbeit(w)
    _block_entfernen(ordner)
    return ziffer


def test_l5_beispiel5_hans_go_schreibt_kommentar_und_landet(welt, monkeypatch, capsys):
    w = welt
    ziffer = _ersetzter_block(w)
    gh = KommentarGh()
    rc = _landen_inproc(w, monkeypatch, gh, "--beispiele-hans-go", HANS)
    ausgabe = capsys.readouterr()
    assert rc == 0, ausgabe.out + ausgabe.err
    # Seit E7.10e ruft landen keine Schließen-Option (#1841) mehr auf, also auch kein `gh repo view`.
    kommentare = [x for x in gh.aufrufe if x[:2] == ("issue", "comment")]
    telemetrie = [x for x in kommentare if "LANDE-TELEMETRIE" in x[4]]
    go = [x for x in kommentare if "LANDE-TELEMETRIE" not in x[4]]
    assert len(go) == 1 and len(telemetrie) == 1 and len(kommentare) == 2
    assert [x for x in gh.aufrufe if x not in kommentare] == []
    a = go[0]
    assert a[:3] == ("issue", "comment", "42") and a[3] == "--body"
    assert HANS in a[4] and ziffer in a[4] and PLAN in a[4]
    assert telemetrie[0][:3] == ("issue", "comment", "42") and telemetrie[0][3] == "--body"
    assert gh_state(w)["merges"] == [1]


def test_l5_beispiel5_kommentar_nicht_schreibbar_bricht_mit_exit2_ab(welt, monkeypatch, capsys):
    w = welt
    _ersetzter_block(w)
    rc = _landen_inproc(w, monkeypatch, KommentarGh(fehler="HTTP 502"), "--beispiele-hans-go", HANS)
    ausgabe = capsys.readouterr()
    assert rc == 2, ausgabe.out + ausgabe.err
    assert "Kommentar am Ticket #42 nicht geschrieben" in ausgabe.err and "HTTP 502" in ausgabe.err
    assert "Beispiel-Vergleich nicht bestanden" in ausgabe.err
    assert keine_antraege(w)


def test_l5_beispiel5_ohne_hans_go_kein_kommentar(welt, monkeypatch, capsys):
    w = welt
    _ersetzter_block(w)
    gh = KommentarGh()
    rc = _landen_inproc(w, monkeypatch, gh)
    capsys.readouterr()
    assert rc == 2 and gh.aufrufe == []
    assert keine_antraege(w)
