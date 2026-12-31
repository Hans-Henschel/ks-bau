"""Aenderungen an den Pruefungen brauchen beim Landen den Schalter `--pruefweg` und das Label `ks-pruefweg`.

Git ist echt (Wegwerf-Repo), `gh` und die uebrigen Lande-Schritte sind Attrappen. Wie GitHub und Mergify
wirklich antworten, faengt diese Datei nicht.
"""
import datetime
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT))
import rot_tor  # noqa: E402
import schliessen_gegenprobe  # noqa: E402
import ticket_sitzung as ts  # noqa: E402
import welle_merge as wm  # noqa: E402
from scripts import ks_burst  # noqa: E402
from test_ks_burst import FakeIO  # noqa: E402

NR = "42"
ZWEIG = "ticket/42-pruefweg"
GRUND = "Zeitgrenze im Pruef-Ablauf angepasst"
ABLAUF = ".github/workflows/pruefung.yml"
MERGIFY = """queue_rules:
  - name: default
    queue_conditions:
      - base = main
      - or:
          - label = ks-pruefweg
          - and:
              # Kommentar mit -files ~= zaehlt nicht
              - -files ~= ^\\.github/(workflows|actions)/
              - '-files ~= ^scripts/pruefer\\.py$'
"""


def _git(repo, *args):
    # H6: ohne Eingabe und mit Zeitgrenze.
    lauf = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    return lauf.stdout.strip()


def _schreiben(repo, pfad, text="x\n"):
    ziel = repo / pfad
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(text, encoding="utf-8", newline="\n")


def _commit(repo, text="stand"):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", text)
    return _git(repo, "rev-parse", "HEAD")


def _repo(ordner, mergify=MERGIFY):
    """`origin/main` traegt die Regel-Datei und je eine Pruef- und Normal-Datei; HEAD steht auf dem Zweig."""
    ordner.mkdir(parents=True)
    _git(ordner, "init", "-q", "-b", "main")
    for schluessel, wert in (("user.name", "t"), ("user.email", "t@example.invalid"), ("core.autocrlf", "false")):
        _git(ordner, "config", schluessel, wert)
    if mergify is not None:
        _schreiben(ordner, ".mergify.yml", mergify)
    _schreiben(ordner, ABLAUF, "alt\n")
    _schreiben(ordner, "scripts/pruefer.py", "alt\n" * 20)
    _schreiben(ordner, "scripts/normal.py", "alt\n")
    basis = _commit(ordner, "basis")
    _git(ordner, "update-ref", "refs/remotes/origin/main", basis)
    # `origin` ist das Repo selbst: ein Holen liest seinen Zweig `main`.
    _git(ordner, "remote", "add", "origin", str(ordner))
    _git(ordner, "checkout", "-q", "-b", ZWEIG)
    return ordner


def test_pruefweg_dateien(tmp_path):
    repo = _repo(tmp_path / "r")
    assert wm.pruefweg_dateien(str(repo), "HEAD") == []

    _schreiben(repo, "scripts/normal.py", "neu\n")
    assert wm.pruefweg_dateien(str(repo), _commit(repo)) == []

    _schreiben(repo, ABLAUF, "neu\n")
    assert wm.pruefweg_dateien(str(repo), _commit(repo)) == [ABLAUF]

    (repo / ABLAUF).unlink()
    assert wm.pruefweg_dateien(str(repo), _commit(repo)) == [ABLAUF]

    # Umbenennung hinaus: der alte Pfad zaehlt.
    _git(repo, "mv", "scripts/pruefer.py", "scripts/anders.py")
    assert wm.pruefweg_dateien(str(repo), _commit(repo)) == [ABLAUF, "scripts/pruefer.py"]

    # Es gilt die Regel von origin/main, nicht die im Zweig.
    _schreiben(repo, ".mergify.yml", "queue_rules: []\n")
    assert wm.pruefweg_dateien(str(repo), _commit(repo)) == [ABLAUF, "scripts/pruefer.py"]

    # Ein Check-Name mit `-files` im Wort ist kein Muster.
    riegel = "      - label = ks-pruefweg\n"
    anderer_name = riegel + "      - check-success = lint-files\n"
    # Ohne die Label-Bedingung sind `-files`-Zeilen eigene Regeln des Repos: keine Wirkung.
    eigene = "      - -files ~= ^\\.github/\n      - -files = a\n"
    for name, mergify in (("ohne_muster", "queue_rules: []\n"), ("check_name", anderer_name), ("ohne_datei", None),
                          ("eigene_regeln", eigene)):
        leer = _repo(tmp_path / name, mergify)
        _schreiben(leer, ABLAUF, "neu\n")
        assert wm.pruefweg_dateien(str(leer), _commit(leer)) == [], name

    for name, mergify in (("kaputt", "      - -files ~= ^(offen\n"), ("andere_form", "      - -files = a\n"),
                          ("leeres_muster", "      - -files ~=\n")):
        kaputt = _repo(tmp_path / name, riegel + mergify)
        with pytest.raises(wm.PruefwegUnlesbar, match="Muster"):
            wm.pruefweg_dateien(str(kaputt), "HEAD")

    # Ein Muster-Wert in eigenen Anfuehrungszeichen ist kein gueltiges Muster.
    for name, wert in (("doppelt", '"^x$"'), ("einfach", "'^x$'")):
        zeichen = _repo(tmp_path / name, riegel + "      - -files ~= %s\n" % wert)
        with pytest.raises(wm.PruefwegUnlesbar, match="Muster"):
            wm.pruefweg_dateien(str(zeichen), "HEAD")

    with pytest.raises(wm.PruefwegUnlesbar, match="diff"):
        wm.pruefweg_dateien(str(repo), "0" * 40)
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    with pytest.raises(wm.PruefwegUnlesbar, match="origin/main"):
        wm.pruefweg_dateien(str(repo), "HEAD")


def _kopf_antwort(kopf):
    if kopf is None:
        return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502: Bad Gateway")
    return SimpleNamespace(returncode=0, stdout=json.dumps({"headRefOid": kopf, "state": "OPEN"}), stderr="")


class Welt:
    """Echter `_cmd_landen` und echtes `_pr_landen_mit_vortest`; `spur` haelt die Wirkungen nach aussen."""

    def __init__(self, tmp_path, monkeypatch, *, pruefdatei=True):
        self.spur = []
        self.vortest_grund = self.label_grund = self.einreihen_grund = self.label_weg_grund = ""
        self.ausgang = ("merged", "ok")
        # Antworten auf die Kopf-Abfrage des Antrags, der Reihe nach; None = Fehler; leer = HEAD.
        self.koepfe = []
        self.kommentar_ok = True
        self.beim_vortest = lambda: None
        self.repo = _repo(tmp_path / "code")
        _schreiben(self.repo, ABLAUF if pruefdatei else "scripts/normal.py", "neu\n")
        _commit(self.repo)
        mp = monkeypatch.setattr
        mp(ts, "basis", lambda a: tmp_path)
        mp(ts, "_ablage", lambda: tmp_path / "ablage")
        mp(ts, "_landeordner_suchen", lambda *a: self.repo)
        mp(ts, "_landeordner_pruefen", lambda *a: ZWEIG)
        mp(ts, "_ist_ks_bau_ordner", lambda *a: False)
        mp(ts, "_ticket_lage", lambda *a: (False, 0))

        def reihe(args, ordner, zweig, nr, steuer, stand, **kw):
            stand.update(konflikt=False, zaehler=0, uebergabe="Uebergabe", audit_funde=[])
            yield ts.FORM_ENDE

        mp(ts, "_pruefreihe", reihe)
        mp(ts, "_landestand_mangel", lambda *a: (None, False))
        mp(ts, "_pr_text", lambda *a: "Refs #42")
        mp(ts, "_pr_text_begrenzen", lambda text, *a, **k: text)
        mp(ts, "_pr_lesen", lambda *a: None)
        mp(ts, "_offene_prs_nachziehen", lambda *a: 0)
        mp(ts, "_hauptordner", lambda *a: self.repo)
        mp(ts, "_issue_kommentar", self._kommentar)
        for name in ("_papiere_landen", "_abschluss_baustein", "_folge_uebersehen_schreiben", "_merge_nachlese",
                     "_fund_einordnungen_schreiben", "_sitzungs_verbrauch", "_ersatz_kommentare",
                     "_praxis_nach_landung", "_aktivierung_abnehmen"):
            mp(ts, name, lambda *a, **k: None)
        mp(ts, "_ersatz_landen", lambda *a, **k: [])
        mp(ts, "_zustand_landen", lambda *a: [])
        mp(ts, "_landen_zeile", lambda *a, **k: "Landung")
        mp(rot_tor, "rot_tor_pruefen", lambda *a: (0, "ok"))
        mp(wm, "_haupt_kern_schalter", lambda *a: "")
        mp(wm, "_vortest_vorpruefung", self._vortest)
        mp(wm, "_pr_einreihen", self._einreihen)
        mp(wm, "labels_setzen", self._labels)
        mp(wm, "_vortest_ausreihen", lambda *a: self.spur.append(("ausreihen",)))
        mp(wm, "_warteschlange_abwarten", lambda *a, **k: self.ausgang)
        mp(wm, "pr_landen", self._pr_landen)
        mp(wm, "_gh", self._gh)

    def _gh(self, args, cwd):
        if args[:2] != ["pr", "view"] or args[-1] != "headRefOid,state":
            pytest.fail("unerwarteter gh-Aufruf: %r" % (args,))
        kopf = self.koepfe.pop(0) if self.koepfe else _git(self.repo, "rev-parse", "HEAD")
        return _kopf_antwort(kopf)

    def _kommentar(self, nr, text, **kw):
        if text != "Landung":
            self.spur.append(("kommentar", nr, text))
        return self.kommentar_ok

    def _vortest(self, repo, nummer, kopf):
        self.spur.append(("vortest",))
        self.beim_vortest()
        return self.vortest_grund

    def _labels(self, repo, nummer, add=(), entfernen=(), *, gh=None):
        self.spur.append(("label", tuple(add)) if add else ("label_weg", tuple(entfernen)))
        return self.label_weg_grund if entfernen and self.label_weg_grund else self.label_grund

    def _einreihen(self, repo, nummer, kopf, gh=None):
        self.spur.append(("einreihen",))
        return self.einreihen_grund

    def _pr_landen(self, repo, hauptordner, zweig, commit, **kw):
        self.spur.append(("push",))
        grund = wm._pr_einreihen(repo, "7", commit)
        if grund:
            return wm.PrLandung("BLOCKED", grund, "7")
        ende, ende_grund = wm._warteschlange_abwarten(repo, "7", commit)
        if ende != "merged":
            return wm.PrLandung("BLOCKED", ende_grund, "7", merge_gestartet=True)
        return wm.PrLandung("LANDED", "ok", "7")

    def landen(self, pruefweg=None, probe=False):
        args = SimpleNamespace(nr=NR, beispiele_hans_go=None, nur_pruefen=probe, tests=None, papier=False,
                               worktrees_dir=None, pruefweg=pruefweg)
        return ts._cmd_landen(args, {})

    def arten(self):
        return [eintrag[0] for eintrag in self.spur]


@pytest.mark.parametrize("wurzel_aus_umgebung", [False, True])
def test_ohne_schalter_haelt_vor_dem_push(tmp_path, monkeypatch, capsys, wurzel_aus_umgebung):
    welt = Welt(tmp_path, monkeypatch)
    # H3/H4: beide CLI-Wurzel-Varianten gezielt setzen, unabhaengig von der aufrufenden Shell.
    if wurzel_aus_umgebung:
        monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path))
        befehl = 'landen 42 --worktrees-dir "%s" --pruefweg "<Grund>"' % tmp_path
    else:
        monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
        befehl = 'landen 42 --pruefweg "<Grund>"'
    assert welt.landen() == 2
    assert welt.spur == []
    err = capsys.readouterr().err
    assert ABLAUF in err and befehl in err

    # Unlesbare Regel: anhalten mit Grund, auch mit Schalter.
    _git(welt.repo, "update-ref", "-d", "refs/remotes/origin/main")
    for grund in (None, GRUND):
        assert welt.landen(pruefweg=grund) == 2
        assert welt.spur == []
        assert "origin/main" in capsys.readouterr().err


def test_mit_schalter_kommentar_vor_label(tmp_path, monkeypatch):
    welt = Welt(tmp_path, monkeypatch)
    assert welt.landen(pruefweg=GRUND) == 0
    assert welt.arten() == ["kommentar", "push", "vortest", "label", "einreihen"]
    _, nr, text = welt.spur[0]
    assert nr == NR and GRUND in text and ABLAUF in text
    assert welt.spur[3] == ("label", (wm.PRUEFWEG_LABEL,))

    for name, wert, erwartet in (
            ("kommentar_ok", False, ["kommentar"]),
            ("vortest_grund", "gescheitert", ["kommentar", "push", "vortest", "label_weg"]),
            ("label_grund", "gescheitert", ["kommentar", "push", "vortest", "label", "label_weg"])):
        welt.spur.clear()
        welt.kommentar_ok, welt.vortest_grund, welt.label_grund = True, "", ""
        setattr(welt, name, wert)
        assert welt.landen(pruefweg=GRUND) == 2, name
        assert welt.arten() == erwartet, name


def test_normaler_antrag_unveraendert(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch, pruefdatei=False)
    assert welt.landen() == 0
    assert welt.arten() == ["push", "vortest", "einreihen"]

    welt.spur.clear()
    assert welt.landen(pruefweg=GRUND) == 0
    assert welt.arten() == ["push", "vortest", "einreihen"]
    assert "kein Label" in capsys.readouterr().out


def test_grund_leer_oder_platzhalter(tmp_path, monkeypatch, capsys):
    for i, pruefdatei in enumerate((True, False)):
        welt = Welt(tmp_path / str(i), monkeypatch, pruefdatei=pruefdatei)
        for grund in ("", "  ", "<Grund>", " <Grund> "):
            for probe in (False, True):
                assert welt.landen(pruefweg=grund, probe=probe) == 2, (grund, probe)
                assert welt.spur == []
                assert "--pruefweg" in capsys.readouterr().err


def test_probelauf_schreibt_nichts(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    echt = wm._git
    gesehen = []

    def git(args, cwd=None):
        gesehen.append(args[0])
        return echt(args, cwd)

    monkeypatch.setattr(wm, "_git", git)
    assert welt.landen(probe=True) == 2
    assert ABLAUF in capsys.readouterr().out
    assert welt.landen(pruefweg=GRUND, probe=True) == 0
    assert "würde Grund an #42 schreiben und `ks-pruefweg` setzen" in capsys.readouterr().out
    assert welt.spur == []
    schreibend = {"add", "branch", "checkout", "commit", "fetch", "merge", "pull", "push", "rebase", "reset",
                  "stash", "switch", "tag", "update-ref", "worktree"}
    assert gesehen and not schreibend & set(gesehen)


def test_altes_label_nicht_abnehmbar_haelt_an(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    alte = [wm.PRUEFWEG_LABEL]
    monkeypatch.setattr(ts, "_pr_lesen", lambda *a: {"number": "7", "labels": alte})

    def labels(repo, nummer, add=(), entfernen=(), *, gh=None):
        welt.spur.append(("label", tuple(add)))
        return "abgelehnt" if entfernen else ""

    monkeypatch.setattr(wm, "labels_setzen", labels)
    assert welt.landen(pruefweg=GRUND) == 2
    assert "push" not in welt.arten()
    err = capsys.readouterr().err
    assert wm.PRUEFWEG_LABEL in err and "abgelehnt" in err

    # Andere alte Labels: Warnung, das Landen laeuft weiter.
    alte[:] = ["grund:alt"]
    welt.spur.clear()
    assert welt.landen(pruefweg=GRUND) == 0
    assert "push" in welt.arten()
    assert "WARNUNG Labels" in capsys.readouterr().err


def test_notweg_setzt_label_ohne_vortest(tmp_path, monkeypatch):
    echt = wm._vortest_vorpruefung
    welt = Welt(tmp_path, monkeypatch)
    monkeypatch.setattr(wm, "_vortest_vorpruefung", echt)
    monkeypatch.setattr(wm, "_vortest_pflicht", lambda *a: True)
    monkeypatch.setattr(wm, "_vortest_schalter", lambda *a: ("aus", ""))
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: pytest.fail("Vortest im Notweg ausgewertet"))
    assert welt.landen(pruefweg=GRUND) == 0
    assert welt.arten() == ["kommentar", "push", "label", "label", "einreihen"]
    assert [e[1] for e in welt.spur if e[0] == "label"] == [(wm.NOTWEG_LABEL,), (wm.PRUEFWEG_LABEL,)]


def test_label_nur_mit_grund(tmp_path, monkeypatch):
    welt = Welt(tmp_path / "a", monkeypatch)
    repo = str(welt.repo)
    for grund in (None, "", "  ", wm.PRUEFWEG_PLATZHALTER):
        assert wm.pruefweg_freigeben(repo, "7", "HEAD", grund), grund
    assert "diff" in wm.pruefweg_freigeben(repo, "7", "0" * 40, GRUND)
    assert welt.spur == []

    # Ohne betroffene Datei am Commit: kein Label, kein Mangel.
    assert wm.pruefweg_freigeben(repo, "7", "HEAD~1", GRUND) == ""
    assert welt.spur == []

    assert wm.pruefweg_freigeben(repo, "7", "HEAD", GRUND) == ""
    assert welt.spur == [("label", (wm.PRUEFWEG_LABEL,))]

    # Ein Repo ohne die Regel bleibt unberuehrt: auch ein nicht erreichbares `origin` haelt nicht an.
    for name, mergify, leer in (("ohne_datei", None, True), ("ohne_regel", "queue_rules: []\n", True),
                                ("mit_regel", MERGIFY, False)):
        anderes = _repo(tmp_path / name, mergify)
        _git(anderes, "remote", "set-url", "origin", str(tmp_path / "fehlt"))
        assert (wm.pruefweg_freigeben(str(anderes), "7", "HEAD", None) == "") is leer, name


def _main_aendern(repo, ordner, muster):
    """Waehrend des Wartens bekommt `main` am Fern-Ort eine weitere `-files`-Zeile."""
    _git(repo, "clone", "-q", "-b", "main", str(repo), str(ordner))
    for schluessel, wert in (("user.name", "t"), ("user.email", "t@example.invalid"), ("core.autocrlf", "false")):
        _git(ordner, "config", schluessel, wert)
    _schreiben(ordner, ".mergify.yml", MERGIFY + "              - -files ~= %s\n" % muster)
    _commit(ordner, "neue Regel")
    _git(ordner, "push", "-q", "origin", "main")


def test_main_waehrend_des_wartens_geaendert(tmp_path, monkeypatch, capsys):
    # Ohne Schalter und mit Schalter ohne Treffer beim ersten Urteil: am Ticket steht kein Grund.
    for name, grund in (("ohne", None), ("mit", GRUND)):
        welt = Welt(tmp_path / name, monkeypatch, pruefdatei=False)
        welt.beim_vortest = lambda: _main_aendern(welt.repo, tmp_path / name / "fremd", r"^scripts/normal\.py$")
        assert welt.landen(pruefweg=grund) == 2, name
        assert welt.arten() == ["push", "vortest"], name
        aus = capsys.readouterr().out
        assert "scripts/normal.py" in aus and "--pruefweg" in aus, name

    # Der Grund steht schon am Ticket: das Label folgt.
    welt = Welt(tmp_path / "vermerkt", monkeypatch)
    welt.beim_vortest = lambda: _main_aendern(welt.repo, tmp_path / "vermerkt" / "fremd", r"^scripts/normal\.py$")
    assert welt.landen(pruefweg=GRUND) == 0
    assert welt.arten() == ["kommentar", "push", "vortest", "label", "einreihen"]


def test_wiederholtes_landen_behaelt_das_label(tmp_path, monkeypatch):
    lesen = ts._pr_lesen
    welt = Welt(tmp_path / "a", monkeypatch)
    antrag = {"number": "7", "labels": [wm.PRUEFWEG_LABEL], "kopf": _git(welt.repo, "rev-parse", "HEAD")}
    monkeypatch.setattr(ts, "_pr_lesen", lambda *a: antrag)

    assert welt.landen(pruefweg=GRUND) == 0
    assert welt.arten() == ["kommentar", "push", "vortest", "label", "einreihen"]

    antrag["kopf"] = "0" * 40
    welt.spur.clear()
    assert welt.landen(pruefweg=GRUND) == 0
    assert welt.arten() == ["kommentar", "label_weg", "push", "vortest", "label", "einreihen"]

    # Gleicher Kopf, aber dieser Lauf hat keinen Grund am Ticket: das Label geht ab.
    normal = Welt(tmp_path / "b", monkeypatch, pruefdatei=False)
    antrag["kopf"] = _git(normal.repo, "rev-parse", "HEAD")
    monkeypatch.setattr(ts, "_pr_lesen", lambda *a: antrag)
    assert normal.landen(pruefweg=GRUND) == 0
    assert normal.arten() == ["label_weg", "push", "vortest", "einreihen"]

    # Der Kopf des Antrags kommt aus `gh pr view`.
    def gh(args, cwd):
        assert "headRefOid" in args[-1].split(",")
        return SimpleNamespace(returncode=0, stdout='{"number": 7, "state": "OPEN", "labels": [], "headRefOid": "abc"}')

    assert lesen(SimpleNamespace(_gh=gh), welt.repo, ZWEIG)["kopf"] == "abc"


def test_grund_kommentar_sperrt_das_schliessen_nicht(tmp_path, monkeypatch):
    welt = Welt(tmp_path, monkeypatch)
    assert welt.landen(pruefweg=GRUND) == 0
    grund_kommentar = welt.spur[0][2]
    stand = ("## Stand 2026-11-13 (ticket-42)\nFertig: landungsbereit.\nWartet auf Hans: Nichts\n"
             "Als Nächstes: `landen`\n")
    ticket = {"title": "T", "body": "", "labels": [], "state": "OPEN",
              "comments": [{"author": {"login": "x"}, "body": b, "createdAt": "2026-11-13T10:00:00Z"}
                           for b in (stand, grund_kommentar)]}
    assert schliessen_gegenprobe.gegenprobe(ticket, datetime.date(2026, 11, 16))[:2] == ("durch", "")


def test_burst_antrag_bekommt_das_label(tmp_path, monkeypatch):
    repo = _repo(tmp_path / "code", MERGIFY.replace("scripts/pruefer", r"\.mergify\.yml$|^scripts/pruefer"))
    _schreiben(repo, ".mergify.yml", "merge_queue:\n  max_parallel_checks: 2\n")
    kopf = _commit(repo, "burst")
    spur = []
    antwort = [""]

    class IO(FakeIO):
        def run(self, args, *, input=None):
            if args[:2] == ["git", "fetch"] and args[-1] == "refs/pull/1/head":
                spur.append("kopf geholt")
            if args[:3] == ["gh", "pr", "comment"]:
                spur.append("einreihen")
            if args[:3] == ["gh", "pr", "view"] and args[-1] == "number,headRefOid":
                return json.dumps({"number": 1, "headRefOid": kopf})
            return super().run(args, input=input)

    def labels(repo_, nummer, add=(), entfernen=(), *, gh=None):
        spur.append(("label", nummer, tuple(add)))
        return antwort[0]

    monkeypatch.setattr(ks_burst.welle_merge, "_vortest_vorpruefung", lambda *a: "")
    monkeypatch.setattr(ks_burst.welle_merge, "labels_setzen", labels)
    monkeypatch.setattr(ks_burst.welle_merge, "_gh", lambda args, cwd: _kopf_antwort(kopf))

    def offen():
        # Vorhandener Antrag: sein Kopf liegt nicht sicher oertlich vor.
        io = IO(weg="burst", root=repo)
        io.pr = True
        return io

    ks_burst.konfig_pr(offen(), ks_burst.BURST_N)
    assert spur == ["kopf geholt", ("label", "1", (wm.PRUEFWEG_LABEL,)), "einreihen"]

    # Scheitert das Label, endet der Lauf laut, ohne einzureihen und ohne zu warten.
    spur.clear()
    antwort[0] = "Label abgelehnt"
    with pytest.raises(ks_burst.BurstFehler, match="Label abgelehnt"):
        ks_burst.konfig_pr(offen(), ks_burst.BURST_N)
    assert "einreihen" not in spur


def test_burst_label_nur_fuer_die_eigene_aenderung(tmp_path, monkeypatch):
    ruhe = "merge_queue:\n  max_parallel_checks: 1\n" + MERGIFY.replace(
        "scripts/pruefer", r"\.mergify\.yml$|^scripts/pruefer")
    repo = _repo(tmp_path / "code", ruhe)
    basis = _git(repo, "rev-parse", "HEAD")
    umgestellt = ruhe.replace("max_parallel_checks: 1", "max_parallel_checks: 2")

    def antrag(name, dateien):
        _git(repo, "checkout", "-q", "-b", name, basis)
        for pfad, text in dateien.items():
            _schreiben(repo, pfad, text)
        return _commit(repo, name)

    nur_zeile = antrag("nur-zeile", {".mergify.yml": umgestellt})
    mit_datei = antrag("mit-datei", {".mergify.yml": umgestellt, ABLAUF: "neu\n"})
    mit_zeile = antrag("mit-zeile", {".mergify.yml": umgestellt + "# mehr\n"})
    # `main` laeuft nach der Antrags-Anlage weiter.
    _git(repo, "checkout", "-q", "main")
    _schreiben(repo, "scripts/normal.py", "weiter\n")
    _git(repo, "update-ref", "refs/remotes/origin/main", _commit(repo, "main weiter"))
    spur = []

    class IO(FakeIO):
        kopf = ""

        def run(self, args, *, input=None):
            # Die Antrags-Pruefung liest echtes Git; `main_stand` (Stand "aaa...") bleibt bei der Attrappe.
            if args[:2] == ["git", "merge-base"] or args[:3] == ["git", "--no-optional-locks", "diff"] or (
                    args[:2] == ["git", "show"] and not args[2].startswith("a" * 40)):
                echt = ["origin/main" if a == "a" * 40 else a for a in args[1:]]
                return ks_burst.IO().run(["git", "-C", str(repo), *echt])
            if args[:3] == ["gh", "pr", "comment"]:
                spur.append("einreihen")
            if args[:3] == ["gh", "pr", "view"] and args[-1] == "number,headRefOid":
                return json.dumps({"number": 1, "headRefOid": self.kopf})
            return super().run(args, input=input)

    monkeypatch.setattr(ks_burst.welle_merge, "_vortest_vorpruefung", lambda *a: spur.append("vortest") or "")
    monkeypatch.setattr(ks_burst.welle_merge, "labels_setzen", lambda *a, **k: spur.append("label") or "")

    monkeypatch.setattr(ks_burst.welle_merge, "_gh", lambda args, cwd: _kopf_antwort(nur_zeile))

    def offen(kopf):
        io = IO(weg="burst", root=repo)
        io.pr, io.kopf = True, kopf
        return io

    ks_burst.konfig_pr(offen(nur_zeile), ks_burst.BURST_N)
    assert spur == ["vortest", "label", "einreihen"]

    for kopf, datei in ((mit_datei, ABLAUF), (mit_zeile, ".mergify.yml")):
        spur.clear()
        with pytest.raises(ks_burst.BurstFehler, match="max_parallel_checks") as fehler:
            ks_burst.konfig_pr(offen(kopf), ks_burst.BURST_N)
        assert datei in str(fehler.value)
        assert spur == []


def test_antrag_nicht_lesbar_haelt_an(tmp_path, monkeypatch, capsys):
    lesen = ts._pr_lesen
    welt = Welt(tmp_path, monkeypatch)
    monkeypatch.setattr(ts, "_pr_lesen", lesen)
    antwort = []
    monkeypatch.setattr(wm, "_gh", lambda args, cwd: welt._gh(args, cwd) if args[-1] == "headRefOid,state"
                        else SimpleNamespace(returncode=antwort[0], stdout=antwort[1], stderr=antwort[2]))

    for rc, stdout, stderr, grund in ((1, "", "HTTP 502: Bad Gateway", "HTTP 502"),
                                      (0, "<html>", "", "kein JSON")):
        antwort[:] = [rc, stdout, stderr]
        assert welt.landen(pruefweg=GRUND) == 2, grund
        assert welt.spur == [], grund
        err = capsys.readouterr().err
        assert "nicht lesbar" in err and grund in err

        # Die Halt-Marken bleiben bei der Meldung, ohne Abbruch.
        ts._halt_labels(wm, welt.repo, ZWEIG, "test", 0)
        assert welt.spur == []
        assert "noch kein offener PR" in capsys.readouterr().err

    antwort[:] = [1, "", 'no pull requests found for branch "%s"' % ZWEIG]
    assert welt.landen(pruefweg=GRUND) == 0
    assert welt.arten() == ["kommentar", "push", "vortest", "label", "einreihen"]


def test_label_nur_am_geprueften_kopf(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    repo = str(welt.repo)
    kopf = _git(welt.repo, "rev-parse", "HEAD")
    fremd = "f" * 40
    setzen, ab = ("label", (wm.PRUEFWEG_LABEL,)), ("label_weg", (wm.PRUEFWEG_LABEL,))

    for name, koepfe, spur, grund in (
            ("vorher_anders", [fremd], [], fremd[:12]),
            ("vorher_unlesbar", [None], [], "HTTP 502"),
            ("nachher_anders", [kopf, fremd], [setzen, ab], fremd[:12]),
            ("nachher_unlesbar", [kopf, None], [setzen, ab], "HTTP 502")):
        welt.spur.clear()
        welt.koepfe = list(koepfe)
        assert grund in wm.pruefweg_freigeben(repo, "7", kopf, GRUND), name
        assert welt.spur == spur, name

    welt.spur.clear()
    assert wm.pruefweg_freigeben(repo, "7", kopf, GRUND) == ""
    assert welt.spur == [setzen]

    # Im Lande-Lauf: nicht einreihen.
    welt.spur.clear()
    welt.koepfe = [fremd]
    monkeypatch.setattr(wm, "_ls_remote_begrenzt", _fern(fremd))
    assert welt.landen(pruefweg=GRUND) == 2
    assert welt.arten() == ["kommentar", "push", "vortest", "label_weg"]
    assert fremd[:12] in capsys.readouterr().out


def test_label_faellt_nach_gescheiterter_landung(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    bis_einreihen = ["kommentar", "push", "vortest", "label", "einreihen"]
    ab = ("label_weg", (wm.PRUEFWEG_LABEL,))

    welt.einreihen_grund = "Einreihen gescheitert"
    assert welt.landen(pruefweg=GRUND) == 2
    assert welt.arten() == bis_einreihen + ["label_weg"] and welt.spur[-1] == ab

    # Aus der Schlange genommen: erst ausreihen, dann das Label abnehmen.
    welt.spur.clear()
    welt.einreihen_grund, welt.ausgang = "", ("raus", "Pruefung rot")
    assert welt.landen(pruefweg=GRUND) == 2
    assert welt.arten() == bis_einreihen + ["ausreihen", "label_weg"] and welt.spur[-1] == ab

    # Stand unbekannt: der Antrag bleibt in der Schlange, das Label auch.
    welt.spur.clear()
    welt.ausgang = ("unbekannt", "Abfrage gescheitert")
    assert welt.landen(pruefweg=GRUND) == 2
    assert welt.arten() == bis_einreihen

    # Scheitert das Abnehmen, steht das auf stderr.
    welt.spur.clear()
    welt.ausgang, welt.label_weg_grund = ("raus", "Pruefung rot"), "abgelehnt"
    capsys.readouterr()
    assert welt.landen(pruefweg=GRUND) == 2
    err = capsys.readouterr().err
    assert wm.PRUEFWEG_LABEL in err and "abgelehnt" in err

    # Label vom frueheren Lauf am selben Kopf, Abbruch vor dem Einreihen: es bleibt.
    welt.spur.clear()
    welt.label_weg_grund = ""
    kopf = _git(welt.repo, "rev-parse", "HEAD")
    monkeypatch.setattr(ts, "_pr_lesen", lambda *a: {"number": "7", "labels": [wm.PRUEFWEG_LABEL], "kopf": kopf})
    monkeypatch.setattr(wm, "pr_landen", lambda *a, **k: wm.PrLandung("BLOCKED", "Zweig-Push gescheitert"))
    assert welt.landen(pruefweg=GRUND) == 2
    assert "label_weg" not in welt.arten()


def _fern(sha):
    return lambda *a: SimpleNamespace(returncode=0, stdout=sha + "\trefs/heads/x\n", stderr="")


def test_freigabe_wartet_bei_abrufgrenze(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    kopf = _git(welt.repo, "rev-parse", "HEAD")
    takte, grenze = [], [2]
    monkeypatch.setattr(wm.time, "sleep", takte.append)

    def gh(args, cwd):
        if grenze[0]:
            grenze[0] -= 1
            return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 403: API rate limit exceeded")
        return _kopf_antwort(kopf)

    monkeypatch.setattr(wm, "_gh", gh)
    # Ohne eigenen gh-Aufrufer, wie `ks_burst.py` und das erste Einreihen.
    assert wm.pruefweg_freigeben(str(welt.repo), "7", kopf, GRUND) == ""
    assert takte == [wm.KS_LIMIT_TAKT_SECONDS] * 2 and welt.spur == [("label", (wm.PRUEFWEG_LABEL,))]
    assert "Abruflimit" in capsys.readouterr().out


def test_freigabe_wartet_auf_nachhinkenden_kopf(tmp_path, monkeypatch, capsys):
    welt = Welt(tmp_path, monkeypatch)
    takte = []
    monkeypatch.setattr(wm.time, "sleep", takte.append)
    alt = "f" * 40
    welt.koepfe = [alt, alt]
    assert welt.landen(pruefweg=GRUND) == 0
    assert welt.arten() == ["kommentar", "push", "vortest", "label", "einreihen"]
    assert takte == [wm.KS_GATE_TAKT_SECONDS] * 2
    assert "hinkt" in capsys.readouterr().out

    # Ist der Zweig auf GitHub nicht lesbar, endet das Warten mit Grund.
    welt.spur.clear()
    takte.clear()
    welt.koepfe = [alt] * wm.KS_GATE_FEHLABFRAGEN
    monkeypatch.setattr(wm, "_ls_remote_begrenzt",
                        lambda *a: SimpleNamespace(returncode=128, stdout="", stderr="kein Netz"))
    assert welt.landen(pruefweg=GRUND) == 2
    assert "einreihen" not in welt.arten() and len(takte) == wm.KS_GATE_FEHLABFRAGEN - 1
    assert "kein Netz" in capsys.readouterr().out


@pytest.mark.parametrize("stelle", ["kern_schalter", "lande_schritt", "vorpruefung", "lesefehler_nach_setzen"])
def test_wartender_antrag_behaelt_label_bei_oertlichem_fehler(tmp_path, monkeypatch, stelle):
    welt = Welt(tmp_path, monkeypatch)
    kopf = _git(welt.repo, "rev-parse", "HEAD")
    monkeypatch.setattr(ts, "_pr_lesen", lambda *a: {"number": "7", "labels": [wm.PRUEFWEG_LABEL], "kopf": kopf})
    if stelle == "kern_schalter":
        monkeypatch.setattr(wm, "_haupt_kern_schalter", lambda *a: "Kern-Schalter gesetzt")
    elif stelle == "lande_schritt":
        monkeypatch.setattr(wm, "pr_landen", lambda *a, **k: wm.PrLandung("BLOCKED", "Fetch gescheitert"))
    elif stelle == "vorpruefung":
        welt.vortest_grund = "Vortest nicht lesbar"
    else:
        welt.koepfe = [kopf, None]
    assert welt.landen(pruefweg=GRUND) == 2
    assert "label_weg" not in welt.arten()

    # Steht der Zweig auf GitHub inzwischen woanders, geht das Label ab.
    welt.spur.clear()
    if stelle == "lesefehler_nach_setzen":
        welt.koepfe = [kopf, None]
    monkeypatch.setattr(wm, "_ls_remote_begrenzt", _fern("f" * 40))
    assert welt.landen(pruefweg=GRUND) == 2
    assert "label_weg" in welt.arten()


def test_nachhinkender_kopf_endet_bei_geschlossenem_antrag(tmp_path, monkeypatch):
    welt = Welt(tmp_path, monkeypatch)
    kopf = _git(welt.repo, "rev-parse", "HEAD")
    takte, abfragen = [], []
    monkeypatch.setattr(wm.time, "sleep", takte.append)
    monkeypatch.setattr(wm, "_ls_remote_begrenzt", _fern(kopf))

    def gh(args, cwd):
        abfragen.append(args)
        assert len(abfragen) < 5, "Warten endet nicht"
        felder = {"headRefOid": "f" * 40, "state": "OPEN" if len(abfragen) == 1 else "CLOSED"}
        return SimpleNamespace(returncode=0, stdout=json.dumps({k: felder[k] for k in args[-1].split(",")}),
                               stderr="")

    monkeypatch.setattr(wm, "_gh", gh)
    grund = wm.pruefweg_freigeben(str(welt.repo), "7", kopf, GRUND, zweig=ZWEIG)
    assert "nicht mehr offen" in grund and "CLOSED" in grund
    assert len(takte) == 1 and welt.spur == []


@pytest.mark.parametrize("fall", ["schalter_zweig_unlesbar", "kopf_anders_zweig_unlesbar", "zweig_kurz_weiter"])
def test_label_bleibt_nur_bei_belegtem_zweig(tmp_path, monkeypatch, fall):
    welt = Welt(tmp_path, monkeypatch)
    kopf = _git(welt.repo, "rev-parse", "HEAD")
    fremd = "f" * 40
    monkeypatch.setattr(ts, "_pr_lesen", lambda *a: {"number": "7", "labels": [wm.PRUEFWEG_LABEL], "kopf": kopf})
    monkeypatch.setattr(wm.time, "sleep", lambda s: None)

    def unlesbar(*a):
        return SimpleNamespace(returncode=128, stdout="", stderr="kein Netz")

    if fall == "schalter_zweig_unlesbar":
        monkeypatch.setattr(wm, "_haupt_kern_schalter", lambda *a: "Kern-Schalter gesetzt")
        monkeypatch.setattr(wm, "_ls_remote_begrenzt", unlesbar)
    elif fall == "kopf_anders_zweig_unlesbar":
        welt.koepfe = [kopf] + [fremd] * wm.KS_GATE_FEHLABFRAGEN
        monkeypatch.setattr(wm, "_ls_remote_begrenzt", unlesbar)
    else:
        # Die Abfrage sieht den Zweig weitergezogen, jede spaetere wieder auf dem geprueften Commit.
        welt.koepfe = [kopf, fremd]
        antworten = [_fern(fremd)]
        monkeypatch.setattr(wm, "_ls_remote_begrenzt",
                            lambda *a: (antworten.pop() if antworten else _fern(kopf))())
    assert welt.landen(pruefweg=GRUND) == 2
    assert "label_weg" in welt.arten()


@pytest.mark.parametrize("behalten,koepfe,zustand,spur", [
    (False, ["soll", "fremd"], "OPEN", ["label", "label_weg"]),
    (True, ["soll", "fremd"], "OPEN", ["label", "label_weg"]),
    (True, ["fremd"], "OPEN", ["label_weg"]),
    (True, ["fremd"], "CLOSED", ["label_weg"]),
])
def test_label_faellt_sofort_bei_unbelegtem_kopf(tmp_path, monkeypatch, behalten, koepfe, zustand, spur):
    welt = Welt(tmp_path, monkeypatch)
    soll = _git(welt.repo, "rev-parse", "HEAD")
    antworten = [{"soll": soll, "fremd": "f" * 40}[name] for name in koepfe]
    takte = []
    monkeypatch.setattr(wm.time, "sleep", takte.append)
    monkeypatch.setattr(wm, "_ls_remote_begrenzt",
                        lambda *a: SimpleNamespace(returncode=128, stdout="", stderr="kein Netz"))

    def gh(args, cwd):
        antwort = {"headRefOid": antworten.pop(0), "state": zustand}
        return SimpleNamespace(returncode=0, stdout=json.dumps(antwort), stderr="")

    monkeypatch.setattr(wm, "_gh", gh)
    assert wm.pruefweg_freigeben(str(welt.repo), "7", soll, GRUND, zweig=ZWEIG, behalten=behalten)
    # Ohne weiteren Takt: das Label geht mit der ersten abweichenden Antwort ab.
    assert takte == [] and welt.arten() == spur
