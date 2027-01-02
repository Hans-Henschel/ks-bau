"""W-KSBAU-6 Etappe B'4.2/B'4.3: Papier-Ordner aufloesen, zwei Wurzeln im
Beispiel-Vergleich (Tests 34 bis 41 des Plans
`BAUPLAN_SYS-KSBAU-01_W-KSBAU-6.md`, Abschnitte B'4.2 und B'4.3).

Wegwerf-Git-Repos in `tmp_path` mit lokalem Bare-`origin`; kein Netz, kein
echtes `gh`. Testgrenzen: Wegwerf-Git faengt falschen Ordner, falsche Wurzel
und stilles Gruen durch eine alte Kopie, nicht das echte Zusammenspiel zweier
Klone auf einem anderen Rechner (B'4.6).
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="baut Wegwerf-Git-Repos mit lokalem Bare-origin und startet git als "
                         "Kindprozess; Ordner-, Manifest- und Test-Wurzel-Aufloesung ist nur an "
                         "echtem git belegbar",
    zustaendig="W-KSBAU-6 B'4.2/B'4.3",
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402
import beispiel_vergleich as bv  # noqa: E402
import brief_preflight as bp  # noqa: E402
import gate_vorflug as gv  # noqa: E402
import ticket_sitzung as ts  # noqa: E402

NR = "9201"
ZWEIG = "ticket/9201-x"
PAPIER = "docs/vorhaben/bau-system/9201/BAUPLAN_B4_Probe.md"
BSP = [
    "1. **Gegeben** ein neuer Test im Ticket-Ordner, **wenn** der Vergleich laeuft, **dann** gruen.",
    "2. **Gegeben** ein geaenderter Test, **wenn** der Vergleich laeuft, **dann** Stopp.",
]


# ---------------------------------------------------------------- Wegwerf-Git

def _git(root, *args):
    r = subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=NUL",
         "-c", "user.name=Example Fixture", "-c", "user.email=fixture@invalid", *args],
        cwd=str(root), capture_output=True, stdin=subprocess.DEVNULL, timeout=60,
        encoding="utf-8", errors="replace", **verborgen_kwargs())
    assert r.returncode == 0, r.stderr or r.stdout
    return r.stdout.strip()


def _schreibe(pfad, text):
    Path(pfad).parent.mkdir(parents=True, exist_ok=True)
    Path(pfad).write_bytes(text.encode("utf-8"))


def _init_repo(root, zweig=ZWEIG):
    """Repo mit main, gepushtem Bare-`origin` (origin/main) und Ticket-Zweig."""
    root.mkdir(parents=True)
    _git(root, "init", "--initial-branch", "main")
    _schreibe(root / "README.md", "start\n")
    _git(root, "add", "--", "README.md")
    _git(root, "commit", "-m", "Start")
    bare = root.parent / (root.name + "-origin.git")
    _git(root.parent, "init", "--bare", str(bare))
    _git(root, "remote", "add", "origin", str(bare))
    _git(root, "push", "origin", "main")
    _git(root, "fetch", "origin")
    if zweig:
        _git(root, "checkout", "-b", zweig)
    return root


def _testdatei(root, rel, inhalt):
    _schreibe(root / rel, inhalt)
    _git(root, "add", "--", rel)
    _git(root, "commit", "-m", "Test " + rel)


def _plan_text(test_rel, test_basis):
    """Plan mit gueltig abgenommenem Block; `**Test:**` relativ, Ziffern aus `test_basis`."""
    ziffer, abweichung = gv._beispiel_test_datei_ziffer(test_rel, str(test_basis))
    assert abweichung is None, abweichung
    entwurf = ("# Probe-Plan\n\n### Beispiele zur Abnahme\n\n" + "\n".join(BSP) + "\n"
               f"**Test:** {test_rel} · Prüfziffer {ziffer}\n")
    block = gv.beispiel_bloecke(entwurf, str(test_basis))[0]["abnahme_ziffer"]
    return entwurf + f"**Abnahme:** Hans 2026-12-17 · ja · Prüfziffer {block}\n"


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        monkeypatch.delenv(name, raising=False)
    basis = tmp_path.resolve()
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(basis))
    monkeypatch.setenv("KS_SYSTEM_ORT", str(basis))
    for name in ts.wurzeln.ENV_PAPIER_ROOT:
        monkeypatch.delenv(name, raising=False)
    return basis


def _paar(umgebung, monkeypatch, nr=NR):
    """Ticket-Ordner aus ks-bau (`<Basis>/<nr>`) und Papier-Ordner daneben."""
    # B'6.8: echte gemeinsame Git-Verzeichnisse statt Repo-Identitaets-Attrappe;
    # papier_basis prueft die Zugehoerigkeit beider Arbeitsbaeume.
    klon = _init_repo(umgebung / "ks-bau" / "_haupt", zweig=None)
    haupt = _init_repo(umgebung / "Bau_System", zweig=None)
    code = umgebung / nr
    papier = umgebung / "kalter-stern" / nr
    _git(klon, "worktree", "add", "-b", "ticket/%s-x" % nr, str(code))
    _git(haupt, "worktree", "add", "-b", "ticket/%s-x" % nr, str(papier))
    return code, papier


# ---------------------------------------------------------------- Test 34

def test_papier_ordner_von_je_repo_und_fehlt_laut(umgebung, monkeypatch):
    basis = umgebung
    code, papier = _paar(basis, monkeypatch)

    # (a) Ordner aus kalter-stern -> der Ordner selbst
    with monkeypatch.context() as patch:
        patch.setenv("KS_PAPIER_ROOT", str(basis / "unbrauchbar"))
        assert Path(ts.papier_ordner_von(papier)) == papier

    # (b) ks-bau-Ordner und vorhandener papier_pfad -> dieser Pfad
    assert Path(ts.papier_ordner_von(code)) == papier
    assert Path(ts.papier_ordner_von(code)) == Path(ts.papier_pfad("9201"))

    # (e) ersetzt durch Test 50 unten: papier_root gilt (Plan B'6.8/E19).

    # (c) ks-bau-Ordner ohne Papier-Ordner -> SystemExit mit Pfad, kein Rueckfall
    code_ohne = basis / "9202"
    _git(basis / "ks-bau/_haupt", "worktree", "add", "-b", "ticket/9202-x", str(code_ohne))
    with pytest.raises(SystemExit) as exc:
        ts.papier_ordner_von(code_ohne)
    # E11 liefert normierte Slash-Pfade; nur die Schreibweise normalisieren.
    assert ts.papier_pfad("9202").as_posix() in str(exc.value).replace("\\", "/")
    assert str(code_ohne) not in str(exc.value).replace(str(ts.papier_pfad("9202")), "")

    # (d) Papier-Ordner vorhanden, steht aber auf fremdem Zweig (main) -> SystemExit mit
    #     Pfad und gefundenem Zweig
    papier_main = basis / "kalter-stern/9204"
    _git(basis / "Bau_System", "checkout", "--detach")
    _git(basis / "Bau_System", "worktree", "add", str(papier_main), "main")
    code_9204 = basis / "9204"
    _git(basis / "ks-bau/_haupt", "worktree", "add", "-b", "ticket/9204-x", str(code_9204))
    code_ohne_zweig = basis / "9203"
    _git(basis / "ks-bau/_haupt", "checkout", "--detach")
    _git(basis / "ks-bau/_haupt", "worktree", "add", str(code_ohne_zweig), "main")
    with pytest.raises(SystemExit) as exc_d:
        ts.papier_ordner_von(code_9204)
    assert papier_main.as_posix() in str(exc_d.value).replace("\\", "/")
    assert "main" in str(exc_d.value)

    # (f) Ticket-Ordner ohne Ticket-Zweig -> SystemExit
    with pytest.raises(SystemExit):
        ts.papier_ordner_von(code_ohne_zweig)


@pytest.mark.parametrize("fall", ["a", "b", "c"])
def test_papier_ordner_von_geht_ueber_papier_basis_und_papier_root_gilt(
        umgebung, monkeypatch, fall):
    """50 (B'6.8/E19, Beispiel 17): papier_root gilt, Widerspruch endet laut.

    Faengt Pfad-/Zweig-/Repo-Logik und ignoriertes papier_root; nicht Orca,
    echte Landung/Transport oder andere Rechner. Vorhandener Test 34 prueft
    Standardort/Fehler, nicht den gueltigen abweichenden Umgebungswert.
    """
    code, papier = _paar(umgebung, monkeypatch)
    if fall == "a":
        assert Path(ts.papier_ordner_von(code)) == papier
        assert Path(ts.papier_ordner_von(code)) == Path(
            ts.wurzeln.papier_basis(workspace_root=str(code)))
    elif fall == "b":
        anders = umgebung / "anderer_papierort"
        _git(umgebung / "Bau_System", "worktree", "move", str(papier), str(anders))
        monkeypatch.setenv("KS_PAPIER_ROOT", str(anders))
        assert Path(ts.papier_ordner_von(code)) == anders
        assert Path(ts.papier_ordner_von(code)) == Path(
            ts.wurzeln.papier_basis(workspace_root=str(code)))
    else:
        unbrauchbar = umgebung / "unbrauchbar"
        unbrauchbar.mkdir()
        fremd = _init_repo(umgebung / "fremdes_repo")
        # Kein Repo, falscher Zweig im richtigen Repo, fremdes Repo auf
        # gleichnamigem Zweig und fehlender Pfad: alle muessen laut bleiben.
        _git(papier, "checkout", "-b", "ticket/9201-fremd")
        for ort in (unbrauchbar, papier, fremd, umgebung / "fehlt"):
            monkeypatch.setenv("KS_PAPIER_ROOT", str(ort))
            with pytest.raises(SystemExit) as exc:
                ts.papier_ordner_von(code)
            text = str(exc.value)
            assert "ABBRUCH:" in text and "KS_PAPIER_ROOT" in text
            assert ort.as_posix() in text.replace("\\", "/")
            # Plan Test 50 (c): Meldung nennt den erwarteten Papier-Ordner <Ablage>/kalter-stern/<nr>.
            erwartet = Path(ts.papier_pfad(NR)).as_posix()
            assert "kalter-stern/%s" % NR in erwartet
            assert erwartet in text.replace("\\", "/")


# ---------------------------------------------------------------- Test 35

def test_beispiele_pruefen_liest_bauplan_im_papier_ordner(umgebung, monkeypatch, capsys):
    code, papier = _paar(umgebung, monkeypatch)
    rel = "tests/test_neu_b4.py"
    _testdatei(code, rel, "def test_neu():\n    assert 1 == 1\n")
    plan = _plan_text(rel, code)
    _schreibe(papier / PAPIER, plan)
    _git(papier, "add", "--", PAPIER)
    _git(papier, "commit", "-m", "Plan im Papier-Ordner")
    ziffer = gv.beispiel_bloecke(plan, str(code))[0]["abnahme"]["eingetragen"]

    rc, text = ts._beispiele_pruefen(code, None, NR, schreiben=False)
    aus = capsys.readouterr()
    out = aus.out + aus.err
    assert rc == 0, out + text
    assert "kein Plan-Papier im Manifest" not in out, out
    assert ziffer in out, out


# ---------------------------------------------------------------- Test 36

def test_pruefreihe_manifest_je_rolle_unveraendert(umgebung, monkeypatch):
    code, papier = _paar(umgebung, monkeypatch)
    ordner_papier = ts.papier_ordner_von(code)
    assert Path(ordner_papier) == papier   # Aufrufer 2 bekommt den Papier-Ordner

    aufrufe = []
    marken = []
    monkeypatch.setattr(ts, "_beispiele_manifest",
                        lambda o, basis: aufrufe.append((Path(o), basis)) or ["docs/BAUPLAN_X.md"])
    monkeypatch.setattr(ts, "_beispiele_pruefen", lambda *a, **k: (0, ""))
    monkeypatch.setattr(ts, "_uebergabe_lesen", lambda *a, **k: ("", ""))
    monkeypatch.setattr(ts, "_papiere_form", lambda *a, **k: iter(()))
    monkeypatch.setattr(ts, "_gitleaks_pruefen", lambda *a, **k: iter(()))
    monkeypatch.setattr(ts, "_offene_marken_maengel",
                        lambda *a, **k: marken.append(a[2]) or [])
    monkeypatch.setattr(ts, "git", lambda *a, **k: SimpleNamespace(
        returncode=0, stdout="ba5e1234\n", stderr=""))
    args = SimpleNamespace(beispiele_hans_go=None, tafel_gilt=False, tests=[], worktrees_dir=None)

    def lauf(ordner, fremd):
        aufrufe.clear()
        marken.clear()
        stand = {"fremd": fremd, "lage_rc": 0, "kommentare": None}
        for stueck in ts._pruefreihe(args, ordner, ZWEIG, NR, code, stand):
            if stueck is ts.FORM_ENDE:
                break
        return list(aufrufe), list(marken)

    # Rolle papier (ordner = Papier-Ordner, Bau-System-Reihe): Manifest mit dem Papier-Ordner
    aufrufe_papier, marken_papier = lauf(ordner_papier, False)
    assert [o for o, _b in aufrufe_papier] == [papier], aufrufe_papier
    assert marken_papier == [["docs/BAUPLAN_X.md"]], marken_papier

    # Rolle code (Fremd-Verdrahtung): _beispiele_manifest wird in _pruefreihe nicht gerufen
    aufrufe_code, marken_code = lauf(code, True)
    assert aufrufe_code == [], aufrufe_code
    assert marken_code == [[]], marken_code


# ---------------------------------------------------------------- Test 37

def test_p19_plan_papiere_ticket_liest_papier_ordner_und_nimmt_plan_papier_dort(
        umgebung, monkeypatch):
    code, papier = _paar(umgebung, monkeypatch)
    plan = "# Probe-Plan\n\nohne Block\n"
    _schreibe(papier / PAPIER, plan)
    _git(papier, "add", "--", PAPIER)
    _git(papier, "commit", "-m", "Plan im Papier-Ordner")

    pfade, quelle, fehler = bp._p19_plan_papiere_ticket(str(code), [])
    assert fehler is None and pfade == [PAPIER], (pfade, quelle, fehler)

    # --plan-papier relativ zum Papier-Ordner ist gueltig
    genannte, gfehler = bp._p19_plan_papier_pruefen(str(code), [PAPIER])
    assert gfehler is None and len(genannte) == 1, (genannte, gfehler)
    pfade2, _q, fehler2 = bp._p19_plan_papiere_ticket(str(code), genannte)
    assert fehler2 is None and PAPIER in pfade2, (pfade2, fehler2)

    # --plan-papier im Ticket-Ordner ist ebenfalls gueltig
    ticket_rel = "docs/BAUPLAN_TICKET.md"
    _schreibe(code / ticket_rel, "# Ticket-Plan\n")
    genannte_t, gfehler_t = bp._p19_plan_papier_pruefen(str(code), [ticket_rel])
    assert gfehler_t is None and genannte_t, (genannte_t, gfehler_t)

    # Pfad ausserhalb beider Ordner endet laut
    _gen, aussen = bp._p19_plan_papier_pruefen(str(code), ["../woanders/BAUPLAN_X.md"])
    assert aussen is not None and "liegt außerhalb" in aussen, aussen

    # fehlt der Papier-Ordner, kommt der Block-Fehlertext, nie ein stilles "kein Bauplan"
    code_ohne = _init_repo(umgebung / "9202", "ticket/9202-x")
    monkeypatch.setattr(ts, "_ist_ks_bau_ordner",
                        lambda o: Path(o) in (code, papier, code_ohne))
    brief = ("### Beispiele (schreibgeschützt)\n\n" + "\n".join(BSP) + "\n"
             "nicht ändern; nicht erfüllbar → abbrechen und melden\n")
    marker, text = bp._p19_ticket(brief, "W-KSBAU-6", "ticket-9201", str(code_ohne),
                                  "Ticket-Ordner", [])
    assert marker == bp._SC_BLOCK, (marker, text)
    assert "Papier-Ordner" in text and "kein Bauplan" not in text, text


# ---------------------------------------------------------------- Test 38

def test_beispiel_vergleich_rechnet_test_ziffer_im_test_ordner(umgebung, monkeypatch, capsys):
    code, papier = _paar(umgebung, monkeypatch)
    rel = "tests/test_x_b4.py"
    _testdatei(code, rel, "def test_x():\n    assert 1 == 1\n")
    plan = _plan_text(rel, code)
    _schreibe(papier / PAPIER, plan)
    _git(papier, "add", "--", PAPIER)
    _git(papier, "commit", "-m", "Plan mit Abnahme")
    basis = _git(papier, "rev-parse", "HEAD")

    args = argparse.Namespace(beispiele_hans_go=None, set_id="ticket-9201",
                              welle_id="W-KSBAU-6", execute=False)
    rc = bv._beispiel_vergleich(args, str(papier), str(papier), [PAPIER], basis, False,
                                test_ordner=str(code), alte_notiz=lambda *a, **k: True)
    aus = capsys.readouterr()
    out = aus.out + aus.err
    assert rc == 0, out
    assert "fremdes Repo" in out, out


# ---------------------------------------------------------------- Test 39

def test_beispiel_vergleich_alte_kopie_im_papier_baum_gibt_kein_gruen(umgebung, monkeypatch, capsys):
    code, papier = _paar(umgebung, monkeypatch)
    rel = "tests/test_x_b4.py"
    alt = "def test_x():\n    assert 1 == 1\n"
    neu = "def test_x():\n    assert 1 == 2\n"

    # alte Kopie im Papier-Baum + Plan, dessen Ziffer zur alten Kopie passt
    _schreibe(papier / rel, alt)
    _git(papier, "add", "--", rel)
    _git(papier, "commit", "-m", "alte Kopie im Papier")
    plan = _plan_text(rel, papier)
    _schreibe(papier / PAPIER, plan)
    _git(papier, "add", "--", PAPIER)
    _git(papier, "commit", "-m", "Plan mit Abnahme")
    basis = _git(papier, "rev-parse", "HEAD")

    # Code-Ordner: alter Stand auf main/origin/main, geaenderte Datei auf dem Ticket-Zweig
    # Die echte B'6.8-Welt hat main im Klon ausgecheckt: dort den Altstand
    # schreiben, statt main im zweiten Arbeitsbaum auszuchecken.
    klon = umgebung / "ks-bau/_haupt"
    _schreibe(klon / rel, alt)
    _git(klon, "add", "--", rel)
    _git(klon, "commit", "-m", "alter Test")
    _git(klon, "push", "origin", "main")
    _git(code, "merge", "--ff-only", "main")
    _schreibe(code / rel, neu)
    _git(code, "add", "--", rel)
    _git(code, "commit", "-m", "Test nach der Abnahme geaendert")

    args = argparse.Namespace(beispiele_hans_go=None, set_id="ticket-9201",
                              welle_id="W-KSBAU-6", execute=False)
    rc = bv._beispiel_vergleich(args, str(papier), str(papier), [PAPIER], basis, False,
                                test_ordner=str(code), alte_notiz=lambda *a, **k: True)
    aus = capsys.readouterr()
    out = aus.out + aus.err
    assert rc == 2, out
    assert rel in out, out
    assert ("nicht historisch" in out or "Abweichung" in out), out


# ---------------------------------------------------------------- Test 40

def test_beispiel_vergleich_ohne_test_ordner_wie_bisher(umgebung, monkeypatch, capsys):
    repo = _init_repo(umgebung / "9301", "ticket/9301-x")
    rel = "tests/test_x_b4.py"
    _testdatei(repo, rel, "def test_x():\n    assert 1 == 1\n")
    plan = _plan_text(rel, repo)
    _schreibe(repo / PAPIER, plan)
    _git(repo, "add", "--", PAPIER)
    _git(repo, "commit", "-m", "Plan mit Abnahme")
    basis = _git(repo, "rev-parse", "HEAD")

    args = argparse.Namespace(beispiele_hans_go=None, set_id="ticket-9301",
                              welle_id="W-KSBAU-6", execute=False)
    rc = bv._beispiel_vergleich(args, str(repo), str(repo), [PAPIER], basis, False,
                                alte_notiz=lambda *a, **k: True)
    aus = capsys.readouterr()
    out = aus.out + aus.err
    assert rc == 0, out
    assert "🟢" in out and "fremdes Repo" not in out, out


# ---------------------------------------------------------------- Test 41

def test_p19_beispiele_test_wurzel_ticket_ordner(umgebung, monkeypatch):
    code, papier = _paar(umgebung, monkeypatch)
    rel = "tests/test_neu_b4.py"
    _testdatei(code, rel, "def test_neu():\n    assert 1 == 1\n")
    plan = _plan_text(rel, code)
    _schreibe(papier / PAPIER, plan)
    _git(papier, "add", "--", PAPIER)
    _git(papier, "commit", "-m", "Plan im Papier-Ordner")
    brief = ("## Auftrag\nX\n\n### Beispiele (schreibgeschützt)\n\n" + "\n".join(BSP) + "\n"
             "Diese Beispiele: nicht ändern; nicht erfüllbar → abbrechen und melden.\n")
    entry = {"claimed_files": [PAPIER], "claimed_plan_docs": []}
    marker, text = bp._p19_beispiele(brief, entry, "W-KSBAU-6", "ticket-9201", str(code))
    assert marker == bp._SC_GREEN, (marker, text)
    assert "Abnahme mit Abweichung" not in text, text
