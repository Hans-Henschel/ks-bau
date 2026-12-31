"""Beim Landen braucht jede geaenderte Ziel-Karte eine belegte Freigabe-Zeile.

Git ist echt (Wegwerf-Repo, `origin` ist das Repo selbst), die Kommentar-Lesung ist eine Attrappe, die uebrigen
Tore der Pruefreihe sind ersetzt. Wie GitHub wirklich antwortet, faengt diese Datei nicht.
"""
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
PFADE = (str(ROOT / "scripts"), str(ROOT / "scripts" / "hooks"))
# H4: der Suchpfad gilt nur fuer den Import und je Test, danach steht er wie vorher.
with pytest.MonkeyPatch.context() as _patch:
    for _pfad in PFADE:
        _patch.syspath_prepend(_pfad)
    import einordnung_waechter as waechter
    import halte_tafel
    import ticket_sitzung as ts


@pytest.fixture(autouse=True)
def _suchpfad(monkeypatch):
    for pfad in PFADE:
        monkeypatch.syspath_prepend(pfad)


NR = "915"
ZWEIG = "ticket/915-karte"
ORDNER = "docs/vorhaben/sys/915-plan/"
PLAN = ORDNER + "BAUPLAN_X.md"
ARCHIV = "_archive/vorhaben/BAUPLAN_X.md"
WORT = "Die Karte ist so abgenommen"
# Fuellt Plan-Dateien, damit Git einen Umzug mit geaenderter Karte als umbenannt erkennt.
FUELLUNG = "".join("\nAbsatz %d bleibt beim Umzug stehen.\n" % i for i in range(8))


def _git(repo, *args):
    # H6: ohne Eingabe und mit Zeitgrenze.
    lauf = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    return lauf.stdout.strip()


def _schreiben(repo, pfad, text):
    ziel = repo / pfad
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(text, encoding="utf-8", newline="\n")


def _commit(repo, text="stand"):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", text)


def _plan(*zeilen):
    return "# Plan\n\n## Ziel-Karte\n\n%s\n\n## Andere\n\nx\n" % "\n".join(zeilen)


def _go(text, nummer=NR, kommentar="1"):
    return ("Ziel-Karten-Go: 2026-12-30 sha:%s „%s“ https://github.com/Hans-Henschel/kalter-stern/issues/%s"
            "#issuecomment-%s" % (waechter.ziel_karte_abdruck(text), WORT, nummer, kommentar))


VORLAGE = []


@pytest.fixture(scope="module", autouse=True)
def _vorlage(tmp_path_factory):
    """Das leere Repo einmal anlegen; je Fall wird es nur kopiert (Laufzeit)."""
    ordner = tmp_path_factory.mktemp("vorlage")
    _git(ordner, "init", "-q", "-b", ZWEIG, "--template=")
    with open(ordner / ".git" / "config", "a", encoding="utf-8", newline="\n") as datei:
        datei.write('[user]\n\tname = t\n\temail = t@example.invalid\n[core]\n\tautocrlf = false\n'
                    '[remote "origin"]\n\turl = .\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n')
    VORLAGE[:] = [ordner]


def _repo(ordner, dateien):
    """Ticket-Zweig mit einem Basis-Commit, auf den `origin/main` zeigt."""
    shutil.copytree(VORLAGE[0], ordner)
    for pfad, text in dateien.items():
        _schreiben(ordner, pfad, text)
    _commit(ordner, "basis")
    _git(ordner, "update-ref", "refs/remotes/origin/main", "HEAD")
    return ordner


def _kommentare(monkeypatch, *fassungen, nummer=NR, lesbar=True):
    """Die Kommentar-Lesung: der Kommentar traegt Wortlaut und Kennung der genannten Fassungen."""
    gerufen = []

    def gh(args, zeit, eingabe=None):
        gerufen.append(args[1])
        if not lesbar:
            return None, "gh ohne Antwort"
        body = "\n".join("„%s“ sha:%s" % (WORT, waechter.ziel_karte_abdruck(f)) for f in fassungen)
        url = "https://api.github.com/repos/Hans-Henschel/kalter-stern/issues/" + nummer
        return "%s\nMEMBER\n%s\n" % (url, body), None

    monkeypatch.setattr(halte_tafel, "_gh", gh)
    return gerufen


def _reihe(monkeypatch, repo, nur_pruefen=True):
    """Die echte Pruefreihe; Ergebnis ist der Text aller Maengel."""
    for name, wert in (("_uebergabe_lesen", ("uebergabe", None)), ("_beispiele_pruefen", (0, "ok")),
                       ("_audit_kommentare_lesen", []), ("_audit_funde_maengel", []), ("_offene_marken_maengel", []),
                       ("_beispiele_manifest", []), ("_landen_vermerke", []), ("_landen_sichtung", None),
                       ("_landen_park_hinweis", []), ("_werkzeug_in_kalter_stern", (None, None, ""))):
        monkeypatch.setattr(ts, name, lambda *a, _w=wert, **k: _w)
    monkeypatch.setattr(ts, "_papiere_form", lambda *a, **k: iter(()))
    monkeypatch.setattr(ts, "_gitleaks_pruefen", lambda *a, **k: iter(()))
    args = SimpleNamespace(beispiele_hans_go=None, tests=None, tafel_gilt=False, nur_pruefen=nur_pruefen, nr=NR,
                           worktrees_dir=None)
    stand = {"fremd": False, "lage_rc": 0, "kommentare": []}
    reihe = ts._pruefreihe(args, repo, ZWEIG, NR, repo, stand, nur_pruefen=nur_pruefen)
    return "\n".join(t for t in reihe if t is not ts.FORM_ENDE and t)


def test_geaenderte_karte_ohne_freigabe_haelt_an(tmp_path, monkeypatch, capsys):
    repo = _repo(tmp_path / "papier", {PLAN: _plan("- Ziel alt"), "docs/ohne.md": "# ohne Karte\n"})
    neu = _plan("- Ziel neu")
    _schreiben(repo, PLAN, neu)
    _schreiben(repo, "docs/ohne.md", "# ohne Karte, geaendert\n")
    _commit(repo)
    gerufen = _kommentare(monkeypatch)
    mangel = _reihe(monkeypatch, repo)
    kennung = "sha:" + waechter.ziel_karte_abdruck(neu)
    assert PLAN in mangel and kennung in mangel and "docs/ohne.md" not in mangel
    assert "Ziel-Karten-Go: <JJJJ-MM-TT> %s „<Hans-Wortlaut>“ <Kommentar-Link>" % kennung in mangel
    assert "ursprünglichen Kommentar" in mangel and gerufen == []

    # Auch auf der Papier-Seite (`landen --papier`).
    code = tmp_path / "code"
    code.mkdir()
    for name, wert in (("_landeordner_suchen", code), ("papier_ordner_von", repo), ("_ist_ks_bau_ordner", True),
                       ("_seitenstand", "OFFEN"), ("_landeordner_pruefen", ZWEIG), ("_uncommittet", []),
                       ("_pr_text", "Refs"), ("_pr_text_begrenzen", "Refs"), ("_ersatz_landen", [])):
        monkeypatch.setattr(ts, name, lambda *a, _w=wert, **k: _w)
    monkeypatch.setattr(ts, "_ticket_lage", lambda wm, o, nr, stand: (stand.update(projekt=None), (False, 0))[1])
    args = SimpleNamespace(nr=NR, beispiele_hans_go=None, nur_pruefen=True, tests=None, papier=True, zustand=[],
                           worktrees_dir=None, tafel_gilt=False, pruefweg=None)
    capsys.readouterr()
    assert ts._cmd_landen(args, {}) == 2
    aus = capsys.readouterr().out
    assert PLAN in aus and kennung in aus


def test_eine_passende_zeile_genuegt(tmp_path, monkeypatch):
    repo = _repo(tmp_path / "r", {PLAN: _plan("- Ziel alt")})
    zwischen, ende = _plan("- Ziel Zwischenstand"), _plan("- Ziel Endfassung")
    _schreiben(repo, PLAN, _plan("- Ziel Endfassung", _go(zwischen)))
    _commit(repo)
    gerufen = _kommentare(monkeypatch, zwischen, ende)
    assert PLAN in _reihe(monkeypatch, repo) and gerufen == []

    _schreiben(repo, PLAN, _plan("- Ziel Endfassung", _go(zwischen), _go(ende, kommentar="2")))
    _commit(repo)
    assert _reihe(monkeypatch, repo) == ""
    assert [g.rsplit("/", 1)[1] for g in gerufen] == ["2"]

    # Die Freigabe braucht alle Bedingungen: ein Kommentar an einem fremden Ticket belegt nicht.
    _kommentare(monkeypatch, ende, nummer="916")
    _schreiben(repo, PLAN, _plan("- Ziel Endfassung", _go(ende, nummer="916")))
    _commit(repo)
    assert "Ticket" in _reihe(monkeypatch, repo)


# (alter Linktext, neuer Linktext, frei?); der Plan zieht dabei nicht um.
LINKS = {
    "gleiches_dokument": ("[A](a.md#x)", "[A](../../sys/915-plan/a.md#x)", True),
    "gleicher_name_anderer_ordner": ("[A](a.md)", "[A](../anders/a.md)", False),
    "mitgezogenes_ziel": ("[B](b.md)", "[B](neu/b.md)", True),
    "totes_ziel_vorher": ("[A](fehlt.md)", "[A](../915-plan/fehlt.md)", False),
    "totes_ziel_nachher": ("[A](a.md)", "[A](fehlt.md)", False),
    "anderer_anker": ("[A](a.md#x)", "[A](../915-plan/a.md#y)", False),
    "anderer_dateiname": ("[A](a.md)", "[A](c.md)", False),
    "mehr_links": ("[A](a.md)", "[A](a.md) [A](a.md)", False),
    "netz_adresse": ("[N](https://example.invalid/a)", "[N](https://example.invalid/b)", False),
    "referenz_definition": ("[r]: a.md", "[r]: ../915-plan/a.md", True),
}


@pytest.mark.parametrize("fall", sorted(LINKS))
def test_link_vergleich(tmp_path, monkeypatch, fall):
    alt, neu, frei = LINKS[fall]
    repo = _repo(tmp_path / "r", {PLAN: _plan("- Ziel", alt), ORDNER + "a.md": "a\n", ORDNER + "c.md": "c\n",
                                  ORDNER + "b.md": "ein Dokument\nmit drei\nZeilen\n",
                                  "docs/vorhaben/sys/anders/a.md": "anderes\n"})
    if fall == "mitgezogenes_ziel":
        (repo / ORDNER / "neu").mkdir()
        _git(repo, "mv", ORDNER + "b.md", ORDNER + "neu/b.md")
    _schreiben(repo, PLAN, _plan("- Ziel", neu))
    _commit(repo)
    _kommentare(monkeypatch)
    # Nur der Pruefschritt selbst; seine Einbindung in die Pruefreihe halten die anderen Faelle.
    mangel = "\n".join(ts._karten_freigabe(repo, ZWEIG))
    assert (mangel == "") is frei, mangel


def test_verschobene_und_verschwundene_karten(tmp_path, monkeypatch):
    alt = _plan("- Ziel alt", "[A](a.md)") + FUELLUNG
    basis = {PLAN: alt, ORDNER + "a.md": "a\n"}
    umzug = _plan("- Ziel alt", "[A](../../docs/vorhaben/sys/915-plan/a.md)") + FUELLUNG
    anders = _plan("- Ziel neu")
    gerufen = _kommentare(monkeypatch, anders)

    def fall(name, dateien, weg=True):
        repo = _repo(tmp_path / name, basis)
        if weg:
            (repo / PLAN).unlink()
        for pfad, text in dateien.items():
            _schreiben(repo, pfad, text)
        _commit(repo)
        return _reihe(monkeypatch, repo)

    assert fall("reiner_umzug", {ARCHIV: umzug}) == ""
    # Zeichengleicher relativer Link, der am neuen Ort woandershin zeigt.
    assert ARCHIV in fall("link_woanders", {ARCHIV: alt, "_archive/vorhaben/a.md": "fremd\n"})
    assert "verschwunden" in fall("geloescht", {})
    assert ARCHIV in fall("umzug_mit_aenderung", {ARCHIV: anders + FUELLUNG})
    assert gerufen == []
    assert fall("umzug_mit_freigabe", {ARCHIV: _plan("- Ziel neu", _go(anders)) + FUELLUNG}) == ""
    # Wegschieben und am alten Pfad neu anlegen.
    mangel = fall("neu_am_alten_pfad", {ARCHIV: umzug, PLAN: anders}, weg=False)
    assert PLAN in mangel and ARCHIV not in mangel
    assert "verschwunden" in fall("karte_entfernt", {PLAN: "# Plan ohne Karte\n"}, weg=False)
    assert len(gerufen) == 1


def test_neuer_plan_ist_frei(tmp_path, monkeypatch):
    repo = _repo(tmp_path / "r", {PLAN: _plan("- Ziel alt"), "docs/leer.md": "# ohne Karte\n"})
    _schreiben(repo, ORDNER + "BAUPLAN_NEU.md", _plan("- Entwurf"))
    _schreiben(repo, "docs/leer.md", _plan("- erste Karte"))
    _commit(repo)
    gerufen = _kommentare(monkeypatch)
    assert _reihe(monkeypatch, repo) == "" and gerufen == []


def test_nach_rebase_erneut_geprueft(tmp_path, monkeypatch):
    mitte = ["- %d" % i for i in range(8)]
    repo = _repo(tmp_path / "r", {PLAN: _plan("- oben alt", *mitte, "- unten alt")})
    _git(repo, "branch", "main")
    zweig = _plan("- oben neu", *mitte, "- unten alt")
    _schreiben(repo, PLAN, _plan("- oben neu", _go(zweig), *mitte, "- unten alt"))
    _commit(repo)
    _git(repo, "checkout", "-q", "main")
    _schreiben(repo, PLAN, _plan("- oben alt", *mitte, "- unten neu"))
    _commit(repo, "main weiter")
    _git(repo, "checkout", "-q", ZWEIG)
    _kommentare(monkeypatch, zweig)
    assert _reihe(monkeypatch, repo) == ""
    mangel = _reihe(monkeypatch, repo, nur_pruefen=False)
    assert PLAN in mangel and "Freigabe" in mangel


def test_kommentar_nicht_lesbar_haelt_an(tmp_path, monkeypatch):
    repo = _repo(tmp_path / "r", {PLAN: _plan("- Ziel alt")})
    neu = _plan("- Ziel neu")
    _schreiben(repo, PLAN, _plan("- Ziel neu", _go(neu)))
    _commit(repo)
    _kommentare(monkeypatch, neu, lesbar=False)
    mangel = _reihe(monkeypatch, repo)
    assert PLAN in mangel and "später erneut landen" in mangel
    assert "neu vorlegen" not in mangel and WORT not in mangel

    # Ohne Vergleichsbasis wird ebenfalls angehalten.
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    assert "nicht prüfbar" in _reihe(monkeypatch, repo)


def test_probelauf_nennt_mangel_und_schreibt_nichts(tmp_path, monkeypatch):
    repo = _repo(tmp_path / "r", {PLAN: _plan("- Ziel alt")})
    _schreiben(repo, PLAN, _plan("- Ziel neu"))
    _commit(repo)
    _kommentare(monkeypatch)
    for name in ("_issue_kommentar", "_halt_labels"):
        monkeypatch.setattr(ts, name, lambda *a, **k: pytest.fail("Probelauf schreibt"))
    echt, gesehen = ts.git, []

    def git(*args, **kw):
        gesehen.append(args[0])
        return echt(*args, **kw)

    monkeypatch.setattr(ts, "git", git)
    vorher = _git(repo, "rev-parse", "HEAD"), _git(repo, "status", "--porcelain")
    mangel = _reihe(monkeypatch, repo)
    assert PLAN in mangel and WORT not in mangel and "neuen Kommentar" not in mangel
    assert not {"add", "commit", "fetch", "rebase", "push", "reset", "checkout", "merge"} & set(gesehen)
    assert (_git(repo, "rev-parse", "HEAD"), _git(repo, "status", "--porcelain")) == vorher


def test_nur_plan_orte_zaehlen(tmp_path, monkeypatch):
    andere = ["regeln/a/regel.md", "tests/fixtures/PLAN_X.md", "docs/tech/scripts/x.md"]
    basis = {pfad: _plan("- Beispiel alt") for pfad in andere}
    basis.update({PLAN: _plan("- Ziel alt"), ARCHIV: _plan("- Archiv alt")})
    repo = _repo(tmp_path / "r", basis)
    for pfad in andere[:2]:
        _schreiben(repo, pfad, _plan("- Beispiel neu"))
    (repo / andere[2]).unlink()
    _commit(repo)
    gerufen = _kommentare(monkeypatch)
    assert _reihe(monkeypatch, repo) == ""

    _schreiben(repo, ARCHIV, _plan("- Archiv neu"))
    _commit(repo)
    assert ARCHIV in _reihe(monkeypatch, repo)

    # Als neuer Ort einer umgezogenen Karte zaehlt jede `.md`, neu angelegt oder schon vorhanden.
    _schreiben(repo, ARCHIV, basis[ARCHIV])
    (repo / PLAN).unlink()
    for ort in ("docs/neu.md", andere[0]):
        _schreiben(repo, ort, _plan("- Ziel alt"))
        _commit(repo)
        assert _reihe(monkeypatch, repo) == "", ort
        _git(repo, "checkout", "-q", "refs/remotes/origin/main", "--", andere[0])
        (repo / "docs/neu.md").unlink(missing_ok=True)
        _commit(repo, "zurueck")
    # Eine geaenderte Karte an einem vorhandenen Ort gilt nicht als Umzug.
    _schreiben(repo, andere[0], _plan("- Ziel neu"))
    (repo / PLAN).unlink(missing_ok=True)
    _commit(repo)
    mangel = _reihe(monkeypatch, repo)
    assert PLAN in mangel and "verschwunden" in mangel, mangel
    _git(repo, "checkout", "-q", "refs/remotes/origin/main", "--", andere[0])
    _commit(repo, "zurueck")
    # Von Git als umbenannt gemeldet und geaendert: die Freigabe wird am neuen Ort verlangt.
    _schreiben(repo, "docs/neu.md", _plan("- Ziel neu"))
    _commit(repo)
    mangel = _reihe(monkeypatch, repo)
    assert "docs/neu.md" in mangel and "sha:" in mangel, mangel
    assert gerufen == []


def _nach(repo, alt, neu):
    (repo / neu).parent.mkdir(parents=True, exist_ok=True)
    _git(repo, "mv", alt, neu)


def test_link_auf_mitgezogenen_ordner(tmp_path, monkeypatch):
    ziel = "_archive/vorhaben/915-plan/"
    belege = {"belege/a.txt": "erster Beleg\n", "belege/unter/b.txt": "zweiter Beleg\n"}
    basis = {PLAN: _plan("- Ziel", "[Belege](belege/)")}
    basis.update({ORDNER + name: text for name, text in belege.items()})
    _kommentare(monkeypatch)

    def fall(name, orte, plan=ziel + "BAUPLAN_X.md", link="belege/"):
        repo = _repo(tmp_path / name, basis)
        for datei, ort in orte.items():
            if ort is None:
                (repo / ORDNER / datei).unlink()
            else:
                _nach(repo, ORDNER + datei, ort)
        if plan != PLAN:
            _nach(repo, PLAN, plan)
        _schreiben(repo, plan, _plan("- Ziel", "[Belege](%s)" % link))
        _commit(repo)
        return "\n".join(ts._karten_freigabe(repo, ZWEIG))

    ganz = {datei: ziel + datei for datei in belege}
    assert fall("mitgezogen", ganz) == ""
    neu = {datei: ORDNER + "neu/" + datei.split("/", 1)[1] for datei in belege}
    assert fall("umbenannt", neu, plan=PLAN, link="neu/") == ""
    for name, abweichung in (("zurueck", ORDNER + "belege/unter/b.txt"), ("woanders", ziel + "belege/b.txt"),
                             ("geloescht", None)):
        orte = dict(ganz, **{"belege/unter/b.txt": abweichung})
        if name == "zurueck":
            del orte["belege/unter/b.txt"]
        assert "Freigabe" in fall(name, orte), name


def test_nachgezogene_pfadnennung(tmp_path, monkeypatch):
    b_alt, b_neu = "docs/vorhaben/sys/916-b/BAUPLAN_B.md", "_archive/vorhaben/916-b/BAUPLAN_B.md"
    andere = "docs/vorhaben/sys/917-c/BAUPLAN_C.md"

    def karte(pfad, zusatz=""):
        return _plan("- Siehe `%s` und %s:3%s" % (pfad, pfad, zusatz))

    basis = {PLAN: karte(b_alt), b_alt: "# B\n\nein Dokument\nmit drei Zeilen\n", andere: "# C\n"}
    _kommentare(monkeypatch)

    def fall(name, text, plan=PLAN):
        repo = _repo(tmp_path / name, basis)
        _nach(repo, b_alt, b_neu)
        if plan != PLAN:
            _nach(repo, PLAN, plan)
        _schreiben(repo, plan, text)
        _commit(repo)
        return "\n".join(ts._karten_freigabe(repo, ZWEIG))

    assert fall("nachgezogen", karte(b_neu)) == ""
    assert fall("mit_umzug", karte(b_neu), plan=ARCHIV) == ""
    assert "Freigabe" in fall("anderes_dokument", karte(andere))
    assert "Freigabe" in fall("text_dazu", karte(b_neu, " und mehr"))
    assert "Freigabe" in fall("text_dazu_mit_umzug", karte(b_neu, " und mehr"), plan=ARCHIV)


def test_neuer_plan_ersetzt_keine_verschwundene_karte(tmp_path, monkeypatch):
    repo = _repo(tmp_path / "r", {PLAN: _plan("- Ziel alt") + FUELLUNG})
    anderer = "# Ganz anderer Plan\n\n## Ziel-Karte\n\n- Vorhaben B\n\n## Weg\n\nb\n"
    (repo / PLAN).unlink()
    _schreiben(repo, ORDNER + "BAUPLAN_NEU.md",
               anderer.replace("- Vorhaben B", "- Vorhaben B\n" + _go(anderer)))
    _commit(repo)
    gerufen = _kommentare(monkeypatch, anderer)
    mangel = _reihe(monkeypatch, repo)
    assert PLAN in mangel and "verschwunden" in mangel and "getrennt landen" in mangel, mangel
    assert gerufen == []


def test_stark_geaenderter_umzug_mit_freigabe(tmp_path, monkeypatch):
    karte = _plan("- Ziel neu")
    neu_gefasst = "".join("\nNeu gefasster Schritt %d.\n" % i for i in range(8))
    frei = karte.replace("- Ziel neu", "- Ziel neu\n" + _go(karte)) + neu_gefasst
    zweiter = "docs/vorhaben/sys/918-d/BAUPLAN_X.md"
    gerufen = _kommentare(monkeypatch, karte)

    def fall(name, dateien, basis=None, umzug=None):
        repo = _repo(tmp_path / name, {PLAN: _plan("- Ziel alt") + FUELLUNG, **(basis or {})})
        (repo / PLAN).unlink()
        if umzug:
            _nach(repo, umzug, ARCHIV)
        for pfad, text in dateien.items():
            _schreiben(repo, pfad, text)
        _commit(repo)
        # Voraussetzung: Git meldet den Plan nicht als umbenannt.
        assert PLAN not in _git(repo, "diff", "--name-status", "-M", "--diff-filter=R", "origin/main", "HEAD")
        return _reihe(monkeypatch, repo)

    assert fall("belegt", {ARCHIV: frei}) == ""
    assert len(gerufen) == 1
    mangel = fall("ohne_freigabe", {ARCHIV: karte + neu_gefasst})
    assert ARCHIV in mangel and "neue Go-Zeile" in mangel, mangel
    assert "verschwunden" in fall("zwei_orte", {ARCHIV: frei, zweiter: frei})
    # Ein Ort, den Git einem anderen Plan zuordnet, bleibt bei diesem.
    anderer = _plan("- Anderes Ziel") + "".join("\nEigener Absatz %d.\n" % i for i in range(12))
    mangel = fall("vergeben", {ARCHIV: anderer.replace("Anderes Ziel", "Anderes Ziel, neu")},
                  basis={zweiter: anderer}, umzug=zweiter)
    assert PLAN + " · Karte verschwunden" in mangel, mangel
    assert len(gerufen) == 1


def test_umzug_mit_neuer_go_zeile_wird_geprueft(tmp_path, monkeypatch):
    karte = _plan("- Ziel")
    alte, neue = _go(karte), _go(karte, kommentar="2")
    basis = {PLAN: _plan("- Ziel", alte) + FUELLUNG}
    gerufen = _kommentare(monkeypatch, karte)

    def fall(name, *zeilen):
        repo = _repo(tmp_path / name, basis)
        (repo / PLAN).unlink()
        _schreiben(repo, ARCHIV, _plan("- Ziel", *zeilen) + FUELLUNG)
        _commit(repo)
        return _reihe(monkeypatch, repo)

    assert fall("unveraendert", alte) == "" and gerufen == []
    unbelegt = neue.replace("sha:" + waechter.ziel_karte_abdruck(karte), "sha:000000000000")
    assert ARCHIV in fall("unbelegt", alte, unbelegt) and gerufen == []
    for name, zeilen in (("entfallen", ()), ("ersetzt", (neue,))):
        mangel = fall(name, *zeilen)
        assert ARCHIV in mangel and "Go-Zeile beim Umzug entfallen" in mangel, mangel
    assert gerufen == []
    assert fall("belegt", alte, neue) == ""
    assert [g.rsplit("/", 1)[1] for g in gerufen] == ["2"]


def test_leerzeilen_am_rand_sind_keine_aenderung(tmp_path, monkeypatch):
    karte = _plan("- Ziel")
    go = _go(karte)
    repo = _repo(tmp_path / "r", {PLAN: _plan("- Ziel", go)})
    gerufen = _kommentare(monkeypatch)
    for zeilen in (("", "- Ziel", go, ""), ("- Ziel", "", go), ("- Ziel", go, "", "")):
        _schreiben(repo, PLAN, _plan(*zeilen))
        _commit(repo)
        assert _reihe(monkeypatch, repo) == "", zeilen
    assert gerufen == []
