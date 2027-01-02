"""W-BEISPIEL-FREMDREPO-1 (E4): Beispiel-Vergleich fuer Test-Dateien in einem
zweiten Git-Repo.

Nur der oeffentliche Einstieg `_beispiel_vergleich` urteilt. Zwei Wegwerf-Repos
in `tmp_path`: das Set-Repo (Plan-Papier `BAUPLAN_*.md` im Manifest, Claim-Basis)
und ein zweites Repo mit der Test-Datei. Die Test-Zeile im Plan-Papier traegt
den absoluten Pfad und die mit `gate_vorflug._beispiel_test_datei_ziffer`
gerechnete Pruefziffer. Keine Zugriffe auf Verzeichnisse ausserhalb von
`tmp_path`. Fall-Nummern und Beispiel-Nummern sind die des Wellen-Plans
(Abschnitt "Fall-Liste fuer den Test"). Der Bestandsschutz fuer relative Pfade
liegt in `tests/test_zielfaden_w3_3_beispiele.py`; hier nur Fall 5 knapp.
"""

import argparse
import os
from pathlib import Path
import subprocess
import sys

import pytest
from _ort_hilfe import PROBE_ORT

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="baut zwei echte Wegwerf-Git-Repos und startet git als Kindprozess; der Beispiel-Vergleich ueber ein zweites Repo laesst sich nur an echtem git belegen",
    zustaendig="W-BEISPIEL-FREMDREPO-1",
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import beispiel_vergleich as bv  # noqa: E402
import gate_vorflug as gv  # noqa: E402


PAPIER = "plan/BAUPLAN_Fremdtest.md"
ORIGINAL = b"def test_beispiel():\n    assert 1 == 1\n"
GEAENDERT = b"def test_beispiel():\n    assert 1 == 2\n"
HANS = "2026-10-25 · Hans: ja, die neue Fassung ist abgenommen"
ZWEIG = "plugin-zweig-x"
LEERZIFFER = "000000000000"  # nur fuer Test-Zeilen, deren Datei fehlt (Abweichung gewollt)


def _git(root, *args, input=None):
    result = subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=NUL",
         "-c", "user.name=Example Fixture", "-c", "user.email=fixture@invalid",
         *args], cwd=str(root), input=input, capture_output=True)
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    return result.stdout.decode("utf-8").strip()


def _schreibe(pfad, raw):
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(raw)


def _ziffer(pfad):
    ziffer, abweichung = gv._beispiel_test_datei_ziffer(str(pfad), str(Path(pfad).parent))
    return ziffer if abweichung is None else LEERZIFFER


class Welt:
    """Set-Repo (Wegwerf-Ordner mit Ticket-Nummer, wie `.worktrees/<nr>`) und
    zweites Repo (`zweitrepo`) in tmp_path. Set-Repo und Adresse: siehe oben
    unter SYS-FREMD-REPARATUR-01 W1 (E1)."""

    def __init__(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
        for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
            monkeypatch.delenv(name, raising=False)
        self.basis = tmp_path.resolve()
        # SYS-FREMD-REPARATUR-01 W1 E1: das Set-Repo steht im Wegwerf-Steuer-
        # Ordner — sein Name trägt die Ticket-Nummer (wie `.worktrees/<nr>`);
        # die Projekt-Form-Auflösung nimmt die Nummer aus dem Basis-Namen.
        self.set_root = self.basis / TICKET_NR
        self.zweit_root = self.basis / "zweitrepo"
        self.notices = []
        self.set_root.mkdir()
        _git(self.set_root, "init", "--initial-branch", "ticket/9001-x/W-FREMD-TEST")
        self.zweit_root.mkdir()
        _git(self.zweit_root, "init", "--initial-branch", ZWEIG)
        _schreibe(self.zweit_root / "README.md", b"zweites Repo\n")
        _git(self.zweit_root, "add", "--", "README.md")
        _git(self.zweit_root, "commit", "-m", "Start")
        self.claim_base = None

    # -- Aufbau --------------------------------------------------------------
    def zweit_test(self, rel="tests/test_abgenommen.py", raw=ORIGINAL, einchecken=True):
        pfad = self.zweit_root / rel
        _schreibe(pfad, raw)
        if einchecken:
            _git(self.zweit_root, "add", "--", rel)
            _git(self.zweit_root, "commit", "-m", "Test")
        return pfad

    def plan(self, test_pfad):
        """Plan-Papier mit gueltig abgenommenem Block im Set-Repo, committet."""
        zeile = str(test_pfad).replace("\\", "/")
        entwurf = (
            "# Fixture\n\n### Beispiele zur Abnahme\n\n"
            "1. **Gegeben** ein Test, **wenn** er verändert wird, **dann** Stopp.\n"
            "2. **Gegeben** ein Block, **wenn** er fehlt, **dann** Stopp.\n"
            f"**Test:** {zeile} · Prüfziffer {_ziffer(test_pfad)}\n"
        )
        blockziffer = gv.beispiel_bloecke(entwurf, str(self.set_root))[0]["abnahme_ziffer"]
        self.blockziffer = blockziffer
        _schreibe(self.set_root / PAPIER, (entwurf + "**Abnahme:** Hans 2026-10-25 · ja · "
                                           f"Prüfziffer {blockziffer}\n").encode("utf-8"))
        _git(self.set_root, "add", "--", PAPIER)
        _git(self.set_root, "commit", "-m", "Abnahme vor Claim")
        self.claim_base = _git(self.set_root, "rev-parse", "HEAD")

    def set_test(self, rel="tests/test_eigen.py", raw=ORIGINAL):
        """Test-Datei im Set-Repo (eingecheckt), noch vor dem Plan-Papier."""
        pfad = self.set_root / rel
        _schreibe(pfad, raw)
        _git(self.set_root, "add", "--", rel)
        _git(self.set_root, "commit", "-m", "Eigener Test")
        return pfad

    # -- Lauf ----------------------------------------------------------------
    def vergleich(self, capsys, hans=None, execute=False):
        args = argparse.Namespace(beispiele_hans_go=hans, set_id="ticket-9001",
                                  welle_id="W-FREMD-TEST", execute=execute)
        rc = bv._beispiel_vergleich(
            args, str(self.set_root), str(self.set_root), [PAPIER], self.claim_base, execute,
            alte_notiz=lambda *a, **k: self.notices.append((a, k)) or True)
        erfasst = capsys.readouterr()
        return rc, erfasst.out + erfasst.err


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Welt(tmp_path, monkeypatch)


def _kein_roher_git_text(ausgabe):
    assert "outside repository" not in ausgabe, ausgabe
    assert "unerwartete Ausnahme" not in ausgabe, ausgabe


@pytest.mark.parametrize("entfernt", [False, True])
def test_abbau10_verschoben_geaendert_verfolgt_alte_abnahme(welt, capsys, entfernt):
    """W2 prueft alte Ziffern gegen den neuen Pfad, echte Entfernung bleibt rot."""
    test = welt.zweit_test()
    welt.plan(test)
    neu = "plan/neu/BAUPLAN_Fremdtest.md"
    ziel = welt.set_root / neu
    ziel.parent.mkdir()
    _git(welt.set_root, "mv", PAPIER, neu)
    if entfernt:
        _schreibe(ziel, b"# Plan ohne Block\n")
    else:
        _schreibe(ziel, ziel.read_bytes() + b"\nZusatz ausserhalb des Blocks.\n")
    _git(welt.set_root, "add", ".")
    _git(welt.set_root, "commit", "-m", "Verschoben und geaendert")
    rc = bv._beispiel_vergleich(
        argparse.Namespace(beispiele_hans_go=None), str(welt.set_root), str(welt.set_root),
        [neu], welt.claim_base, False, verschiebungen={PAPIER: neu})
    ausgabe = capsys.readouterr().out
    assert rc == (2 if entfernt else 0), ausgabe
    assert ("fehlt (zuletzt in Commit" in ausgabe) == entfernt, ausgabe


# Fall 1 (Beispiel 1)
def test_fall_01_beispiel_1_zweites_repo_unveraendert_gruen_mit_repo_und_zweig(welt, capsys):
    test = welt.zweit_test()
    welt.plan(test)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert "🟢" in ausgabe, ausgabe
    assert ZWEIG in ausgabe, "Hinweis-Zeile muss den Zweig des zweiten Repos nennen"
    assert "zweitrepo" in ausgabe, "Hinweis-Zeile muss das zweite Repo nennen"
    _kein_roher_git_text(ausgabe)


# Fall 2 (Beispiel 2), ohne und mit Hans-Schalter
@pytest.mark.parametrize("hans", [None, HANS])
def test_fall_02_beispiel_2_arbeitsstand_geaendert_stoppt_auch_mit_hans(welt, capsys, hans):
    test = welt.zweit_test()
    welt.plan(test)
    alt = _ziffer(test)
    _schreibe(test, ORIGINAL[:-1])  # nur der letzte Zeilenumbruch fehlt
    neu = _ziffer(test)
    assert alt != neu
    rc, ausgabe = welt.vergleich(capsys, hans=hans)
    assert rc == 2, ausgabe
    assert "Arbeitsstand" in ausgabe, ausgabe
    assert alt in ausgabe and neu in ausgabe, ausgabe
    assert welt.notices == [], "Hans-Schalter hebt den Befund nicht auf, keine Notice"
    _kein_roher_git_text(ausgabe)


# Fall 3 (Beispiel 2, Index-Variante)
def test_fall_03_beispiel_2_index_geaendert_nicht_im_head_stoppt(welt, capsys):
    test = welt.zweit_test()
    welt.plan(test)
    _schreibe(test, GEAENDERT)
    _git(welt.zweit_root, "add", "--", "tests/test_abgenommen.py")
    _schreibe(test, ORIGINAL)  # Platte wieder gleich: nur der Index weicht ab
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "Index" in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


# Fall 4 (Beispiel 2, neue nicht eingecheckte Datei)
def test_fall_04_beispiel_2_neue_datei_nicht_eingecheckt_stoppt(welt, capsys):
    test = welt.zweit_test(einchecken=False)
    welt.plan(test)
    rc, ausgabe = welt.vergleich(capsys, hans=HANS)
    assert rc == 2, ausgabe
    assert "Test-Blob fehlt im HEAD" in ausgabe, ausgabe
    assert welt.notices == []
    _kein_roher_git_text(ausgabe)


# Fall 5 (Bestandsschutz, knapp; die alten Tests bleiben in test_zielfaden_w3_3_beispiele.py)
def test_fall_05_relativer_pfad_im_eigenen_repo_wie_bisher_gruen(welt, capsys):
    welt.set_test("tests/test_eigen.py")
    # relative Test-Zeile: Plan mit relativem Pfad im Set-Repo
    entwurf = (
        "# Fixture\n\n### Beispiele zur Abnahme\n\n"
        "1. **Gegeben** ein Test, **wenn** er verändert wird, **dann** Stopp.\n"
        "2. **Gegeben** ein Block, **wenn** er fehlt, **dann** Stopp.\n"
        f"**Test:** tests/test_eigen.py · Prüfziffer {_ziffer(welt.set_root / 'tests/test_eigen.py')}\n"
    )
    ziffer = gv.beispiel_bloecke(entwurf, str(welt.set_root))[0]["abnahme_ziffer"]
    _schreibe(welt.set_root / PAPIER, (entwurf + "**Abnahme:** Hans 2026-10-25 · ja · "
                                       f"Prüfziffer {ziffer}\n").encode("utf-8"))
    _git(welt.set_root, "add", "--", PAPIER)
    _git(welt.set_root, "commit", "-m", "Abnahme vor Claim")
    welt.claim_base = _git(welt.set_root, "rev-parse", "HEAD")
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert "🟢" in ausgabe and ziffer in ausgabe, ausgabe


# Fall 6
def test_fall_06_verlauf_ab_claim_basis_im_zweiten_repo_nicht_geprueft_ohne_git_fehlertext(welt, capsys):
    test = welt.zweit_test()
    welt.plan(test)
    _schreibe(test, GEAENDERT)  # verlauf-relevanter Befund (Platte weicht ab)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "Verlauf ab Claim-Basis nicht geprüft" in ausgabe, ausgabe
    assert "git-Verlauf nicht lesbar" not in ausgabe, ausgabe
    assert "Exit 128" not in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


# Fall 7 (Beispiel 3)
def test_fall_07_beispiel_3_ordner_ohne_repo_liegt_in_keinem_git_repo(welt, capsys):
    lose = welt.basis / "loser_ordner"
    lose.mkdir()
    probe = subprocess.run(["git", "-C", str(lose), "rev-parse", "--show-toplevel"],
                           capture_output=True)
    if probe.returncode == 0:
        pytest.skip("tmp_path liegt selbst in einem Git-Repo; Fall 7 braucht einen repo-freien Ordner")
    test = lose / "test_lose.py"
    _schreibe(test, ORIGINAL)
    welt.plan(test)
    rc, ausgabe = welt.vergleich(capsys, hans=HANS)
    assert rc == 2, ausgabe
    assert "liegt in keinem Git-Repo" in ausgabe, ausgabe
    assert "fatal: not a git repository" not in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


# Fall 8, Teil 1
def test_fall_08_ordner_fehlt_aber_elternordner_im_repo_befund_test_blob_fehlt(welt, capsys):
    test = welt.zweit_root / "tests" / "neuer_ordner" / "test_fehlt.py"  # Ordner existiert nicht
    welt.plan(test)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "Test-Blob fehlt" in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


# Fall 8, Teil 2 (Beispiel 3, Laufwerk nicht eingehaengt)
@pytest.mark.skipif(os.name != "nt", reason="Laufwerksbuchstaben gibt es nur unter Windows")
def test_fall_08_beispiel_3_laufwerk_nicht_vorhanden_befund_statt_absturz(welt, capsys):
    frei = [b for b in "ZYXWVUTSRQPONM" if not os.path.exists(f"{b}:\\")]
    if not frei:
        pytest.skip("kein freier Laufwerksbuchstabe gefunden")
    test = Path(f"{frei[0]}:/kein_laufwerk/test_x.py")
    welt.plan(test)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert str(test).replace("\\", "/") in ausgabe.replace("\\", "/"), ausgabe
    assert "keinem Git-Repo" in ausgabe or "Repo" in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


# Fall 9
def test_fall_09_zweites_repo_mit_losgeloestem_head_hinweis_und_pruefung_laeuft(welt, capsys):
    test = welt.zweit_test()
    _git(welt.zweit_root, "checkout", "--detach")
    welt.plan(test)
    rc, ausgabe = welt.vergleich(capsys)
    assert "HEAD losgelöst" in ausgabe, ausgabe
    assert rc == 0, ausgabe
    assert "🟢" in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


# Fall 10
def test_fall_10_absoluter_pfad_im_eigenen_repo_wie_relativ_ohne_hinweis_auf_zweites_repo(welt, capsys):
    test = welt.set_test("tests/test_eigen.py")
    welt.plan(test)  # Test-Zeile mit absolutem Pfad, Toplevel = Set-Repo
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert "🟢" in ausgabe, ausgabe
    assert "fremd" not in ausgabe.casefold(), ausgabe
    _kein_roher_git_text(ausgabe)


# ===========================================================================
# SYS-FREMD-REPARATUR-01 W1 (E1): Projekt-Form "<Projekt>:<relativer Pfad>".
# Eine Aufloesung (gate_vorflug.beispiel_test_ort); Ticket-Nummer aus dem
# Wegwerf-Steuer-Ordner, Ablage/Grundkopie per KS_FREMD_ABLAGE im Wegwerf-
# Ordner (H5). Echte git-Laeufe nach H6 (keine Eingabe, Zeitgrenze je Aufruf).
# ===========================================================================

PROJEKT_FORM = "RTS-BR"
TICKET_NR = "9942"
FREMD_REL = "tests/test_abgenommen.py"
BASIS_ORDNER = "Bau_System.worktrees/" + TICKET_NR


def werkstueck_an(ordner: Path):
    """Wegwerf-Werkstück-Repo mit origin/main (bare Origin-Clone) — die
    Aufloesung liest `git merge-base HEAD origin/main` dort. Der bare-Clone
    und `origin/main` sind die Systemgrenze; git bleibt echt (V4)."""
    ordner.mkdir(parents=True, exist_ok=True)
    _git(ordner, "init", "--initial-branch", "main")
    _schreibe(ordner / "README.md", b"Werkstueck-Basis\n")
    _git(ordner, "add", "--", "README.md")
    _git(ordner, "commit", "-m", "Start")
    bare = ordner.parent / "stueck_origin.git"
    _git(ordner.parent, "clone", "--bare", str(ordner), str(bare))
    _git(ordner, "remote", "add", "origin", str(bare))
    _git(ordner, "fetch", "origin")
    return ordner


def projekt_basis(welt, monkeypatch, mit_stueck=True, haupt_origin=True):
    """Ablage + Grundkopie unter KS_FREMD_ABLAGE im Wegwerf-Ordner;
    Rueckgabe (werkstueck_oder_None, haupt). `haupt_origin=True` klinkt eine
    bare-Quelle hinter die Grundkopie, damit der Hinken-Fall prüfbar wird."""
    ablage = welt.basis / "ablage"
    ablage.mkdir(parents=True, exist_ok=True)
    haupt = ablage / PROJEKT_FORM / "_haupt"
    haupt.mkdir(parents=True, exist_ok=True)
    _git(haupt, "init", "--initial-branch", "main")
    _schreibe(haupt / "README.md", b"Grundkopie des Projekt-Repos\n")
    _git(haupt, "add", "--", "README.md")
    _git(haupt, "commit", "-m", "Grundkopie")
    haupt_wurzel = haupt
    if haupt_origin:
        bare = ablage / PROJEKT_FORM / "haupt_origin.git"
        _git(ablage / PROJEKT_FORM, "clone", "--bare", str(haupt), str(bare))
        _git(haupt, "remote", "add", "origin", str(bare))
        _git(haupt, "fetch", "origin")
    stueck = ablage / PROJEKT_FORM / TICKET_NR
    if mit_stueck:
        werkstueck_an(stueck)
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    return stueck, haupt_wurzel


def _projekt_ort(rel):
    """Ort der Aufloesung fuer die Form-Zeile (liest KS_FREMD_ABLAGE im Env)."""
    return gv.beispiel_test_ort("%s:%s" % (PROJEKT_FORM, rel), BASIS_ORDNER)


def _projekt_ziffer(rel):
    ziffer, abweichung = gv._beispiel_test_datei_ziffer(
        "%s:%s" % (PROJEKT_FORM, rel), BASIS_ORDNER)
    return ziffer if abweichung is None else LEERZIFFER


def projekt_plan(welt, rels):
    """Plan-Papier mit Projekt-Form-Zeilen und gültiger Abnahme; die Ziffern
    rechnet dieselbe Aufloesung (env ist im Testprozess gesetzt)."""
    entwurf = (
        "# Fixture\n\n### Beispiele zur Abnahme\n\n"
        "1. **Gegeben** ein Test, **wenn** er verändert wird, **dann** Stopp.\n"
        "2. **Gegeben** ein Block, **wenn** er fehlt, **dann** Stopp.\n"
        + "".join("**Test:** %s:%s · Prüfziffer %s\n"
                  % (PROJEKT_FORM, rel, _projekt_ziffer(rel)) for rel in rels)
    )
    blockziffer = gv.beispiel_bloecke(entwurf, str(welt.set_root))[0]["abnahme_ziffer"]
    welt.blockziffer = blockziffer            # (Vergleich druckt dieselbe Block-Ziffer)
    _schreibe(welt.set_root / PAPIER, (entwurf + "**Abnahme:** Hans 2026-10-25 · ja · "
                                       f"Prüfziffer {blockziffer}\n").encode("utf-8"))
    _git(welt.set_root, "add", "--", PAPIER)
    _git(welt.set_root, "commit", "-m", "Abnahme vor Claim")
    welt.claim_base = _git(welt.set_root, "rev-parse", "HEAD")


def test_fremd_form_werkstueck_da_liest_dort_gruen(welt, capsys, monkeypatch):
    stueck, _haupt = projekt_basis(welt, monkeypatch)
    _schreibe(stueck / FREMD_REL, ORIGINAL)
    _git(stueck, "add", "--", FREMD_REL)
    _git(stueck, "commit", "-m", "Test")
    projekt_plan(welt, [FREMD_REL])
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert "🟢" in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


def test_fremd_form_werkstueck_weg_haupt_gruen_gleiche_ziffer_ohne_hans_go(welt, capsys, monkeypatch):
    _stueck, haupt = projekt_basis(welt, monkeypatch, mit_stueck=False)
    _schreibe(haupt / FREMD_REL, ORIGINAL)
    _git(haupt, "add", "--", FREMD_REL)
    _git(haupt, "commit", "-m", "Test gelandet")
    _git(haupt, "push", "origin", "main")   # origin/main steht gleichauf
    projekt_plan(welt, [FREMD_REL])
    blockziffer = welt.blockziffer          # gleiche Ziffer wie die Abnahme-Zeile
    rc, ausgabe = welt.vergleich(capsys, hans=None)
    assert rc == 0, ausgabe
    assert "🟢" in ausgabe and blockziffer in ausgabe, ausgabe
    assert welt.notices == [], "keine fehlende Block-Ziffer: der Hans-Schalter ist nicht noetig"


def test_fremd_form_werkstueck_geaendert_haupt_alt_rot(welt, capsys, monkeypatch):
    stueck, haupt = projekt_basis(welt, monkeypatch)
    _schreibe(stueck / FREMD_REL, ORIGINAL)
    _git(stueck, "add", "--", FREMD_REL)
    _git(stueck, "commit", "-m", "Test")
    projekt_plan(welt, [FREMD_REL])
    # Das Ticket aendert den Test: das Werkstueck zeigt GEAENDERT, die
    # Grundkopie bleibt alt — keine Rueckfalleitung auf den alten Stand.
    _schreibe(stueck / FREMD_REL, GEAENDERT)
    _git(stueck, "add", "--", FREMD_REL)
    _git(stueck, "commit", "-m", "Test geaendert")
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "Prüfziffer stimmt nicht" in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


def test_fremd_form_im_werkstueck_geloescht_haupt_hat_sie_rot(welt, capsys, monkeypatch):
    stueck, haupt = projekt_basis(welt, monkeypatch)
    _schreibe(stueck / FREMD_REL, ORIGINAL)
    _git(stueck, "add", "--", FREMD_REL)
    _git(stueck, "commit", "-m", "Test")
    projekt_plan(welt, [FREMD_REL])
    _git(stueck, "rm", FREMD_REL)
    _git(stueck, "commit", "-m", "Test im Ticket geloescht")
    _schreibe(haupt / FREMD_REL, ORIGINAL)    # Grundkopie hat sie — kein Griff dorthin
    _git(haupt, "add", "--", FREMD_REL)
    _git(haupt, "commit", "-m", "Test bei der Grundkopie")
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "gelöscht" in ausgabe and "_haupt" in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


def test_fremd_form_im_ticket_angelegt_und_wieder_geloescht_rot(welt, capsys, monkeypatch):
    stueck, haupt = projekt_basis(welt, monkeypatch)
    _schreibe(haupt / FREMD_REL, ORIGINAL)
    _git(haupt, "add", "--", FREMD_REL)
    _git(haupt, "commit", "-m", "Test bei der Grundkopie")
    projekt_plan(welt, [FREMD_REL])
    # Im Ticket angelegt (nach der Zweig-Basis) und wieder geloescht: nur die
    # Loeschungssuche im Zweig faengt den Fall (die Basis hat die Datei nicht).
    _schreibe(stueck / FREMD_REL, GEAENDERT)
    _git(stueck, "add", "--", FREMD_REL)
    _git(stueck, "commit", "-m", "angelegt")
    _git(stueck, "rm", FREMD_REL)
    _git(stueck, "commit", "-m", "geloescht")
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "gelöscht" in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


def test_fremd_form_im_ticket_angelegt_lokal_geloescht_haupt_hat_sie_rot(welt, capsys, monkeypatch):
    """Runde 3: Datei im Ticket committet, dann nur lokal gelöscht (kein
    Lösch-Commit); `_haupt` hat dieselbe Datei — kein Griff dorthin, rot."""
    stueck, haupt = projekt_basis(welt, monkeypatch)
    _schreibe(haupt / FREMD_REL, ORIGINAL)
    _git(haupt, "add", "--", FREMD_REL)
    _git(haupt, "commit", "-m", "Test bei der Grundkopie")
    projekt_plan(welt, [FREMD_REL])
    _schreibe(stueck / FREMD_REL, ORIGINAL)
    _git(stueck, "add", "--", FREMD_REL)
    _git(stueck, "commit", "-m", "angelegt")
    (stueck / FREMD_REL).unlink()
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "gelöscht" in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


def test_fremd_form_im_ticket_nur_im_index_lokal_geloescht_haupt_hat_sie_rot(welt, capsys, monkeypatch):
    """Eine Regel: Git kennt die Datei im Werkstück (hier nur im Index, nie
    committet), sie fehlt auf der Platte → rot, kein Griff auf `_haupt`."""
    stueck, haupt = projekt_basis(welt, monkeypatch)
    _schreibe(haupt / FREMD_REL, ORIGINAL)
    _git(haupt, "add", "--", FREMD_REL)
    _git(haupt, "commit", "-m", "Test bei der Grundkopie")
    projekt_plan(welt, [FREMD_REL])
    _schreibe(stueck / FREMD_REL, ORIGINAL)
    _git(stueck, "add", "--", FREMD_REL)
    (stueck / FREMD_REL).unlink()
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "gelöscht" in ausgabe, ausgabe
    _kein_roher_git_text(ausgabe)


def test_fremd_form_werkstueck_ohne_die_datei_nimmt_haupt_gruen(welt, capsys, monkeypatch):
    stueck, haupt = projekt_basis(welt, monkeypatch)
    _schreibe(haupt / FREMD_REL, ORIGINAL)
    _git(haupt, "add", "--", FREMD_REL)
    _git(haupt, "commit", "-m", "Test gelandet")
    _git(haupt, "push", "origin", "main")   # origin/main steht gleichauf
    projekt_plan(welt, [FREMD_REL])
    blockziffer = welt.blockziffer
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert "🟢" in ausgabe and blockziffer in ausgabe, ausgabe


def test_fremd_form_beides_fehlt_rot(welt, capsys, monkeypatch):
    _stueck, _haupt = projekt_basis(welt, monkeypatch, mit_stueck=False)
    projekt_plan(welt, [FREMD_REL])  # Zeile rechnet LEERZIFFER: die Datei fehlt überall
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert ("nicht lesbar" in ausgabe or "fehlt" in ausgabe), ausgabe
    assert welt.notices == [], "ein Lesemangel wird vom Hans-Schalter nicht geheilt"
    _kein_roher_git_text(ausgabe)


def test_fremd_form_fremdes_ticket_ohne_werkstueck_nimmt_haupt(welt, monkeypatch):
    _stueck, haupt = projekt_basis(welt, monkeypatch)
    # Fremdes Ticket 9943 am selben Plan, das die Datei nie hatte:
    ort = gv.beispiel_test_ort("%s:%s" % (PROJEKT_FORM, FREMD_REL), "Bau_System.worktrees/9943")
    assert os.path.realpath(str(ort)).replace("\\", "/") == \
        os.path.realpath(str(haupt / FREMD_REL)).replace("\\", "/"), ort


def test_fremd_form_punkt_punkt_und_absoluter_rest_sind_benannte_abweichung(welt, monkeypatch):
    projekt_basis(welt, monkeypatch)
    for schlecht in ("../boese.py", "C:/absolut/away.py"):
        with pytest.raises(ValueError):
            gv.beispiel_test_ort("%s:%s" % (PROJEKT_FORM, schlecht), BASIS_ORDNER)


def test_fremd_form_absolute_und_relative_form_unveraendert(welt, monkeypatch):
    projekt_basis(welt, monkeypatch)
    assert gv.beispiel_test_ort("tests/a.py", BASIS_ORDNER) == "tests/a.py"
    absolut = PROBE_ORT + "/y.py"
    assert gv.beispiel_test_ort(absolut, BASIS_ORDNER) == absolut
    # Bestands-Zeilen (relativ, absolut mit Laufwerksbuchstaben) bleiben unverändert:
    # nur die neue Form `<Projekt>:<pfad>` löst die Aufloesung.


def test_fremd_form_haupt_hinter_origin_laut_mit_nachzieh_befehl(welt, capsys, monkeypatch):
    """Plan-A-Zeile 3 (Werkstück weg, `_haupt` hinter origin/main): keine
    automatische nachfahren — laut mit `git merge --ff-only` als Ausweg."""
    haupt = projekt_basis(welt, monkeypatch, mit_stueck=False, haupt_origin=True)[1]
    _schreibe(haupt / FREMD_REL, ORIGINAL)
    _git(haupt, "add", "--", FREMD_REL)
    _git(haupt, "commit", "-m", "Test gelandet")
    _git(haupt, "push", "origin", "main")   # origin/main steht gleichauf
    projekt_plan(welt, [FREMD_REL])
    wetz = welt.basis / "ablage" / PROJEKT_FORM / "sparer"
    _git(wetz.parent, "clone", str(wetz.parent / "haupt_origin.git"), str(wetz))
    _schreibe(wetz / "README.md", b"Neu am Haupt\n")
    _git(wetz, "add", "--", "README.md")
    _git(wetz, "commit", "-m", "Neu am Haupt")
    _git(wetz, "push", "origin", "main")
    _git(haupt, "fetch", "origin")       # origin/main zieht vor, HEAD bleibt
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "hinkt hinter origin/main" in ausgabe and "merge --ff-only" in ausgabe, ausgabe


def test_fremd_form_haupt_ohne_origin_ref_frische_nicht_pruefbar_rot(welt, capsys, monkeypatch):
    """Plan A: ein nicht lesbarer Stand von `_haupt` (kein Ref origin/main)
    ist nie grün — auch mit alter, passender Datei; alle Leser reagieren rot."""
    haupt = projekt_basis(welt, monkeypatch, mit_stueck=False)[1]
    _schreibe(haupt / FREMD_REL, ORIGINAL)
    _git(haupt, "add", "--", FREMD_REL)
    _git(haupt, "commit", "-m", "Test gelandet")
    _git(haupt, "push", "origin", "main")   # origin/main steht gleichauf
    projekt_plan(welt, [FREMD_REL])       # Ziffer passt zur Datei
    _git(haupt, "remote", "remove", "origin")   # Ref origin/main verschwindet
    with pytest.raises(ValueError) as exc:
        _projekt_ort(FREMD_REL)
    assert "nicht prüfbar" in str(exc.value), str(exc.value)
    ziffer, abweichung = gv._beispiel_test_datei_ziffer(
        "%s:%s" % (PROJEKT_FORM, FREMD_REL), BASIS_ORDNER)
    assert ziffer is None and "nicht prüfbar" in abweichung, abweichung
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "nicht prüfbar" in ausgabe, ausgabe


def test_fremd_form_veraltete_lokale_grundkopie_ist_rot(welt, capsys, monkeypatch):
    """Nachbesserung Runde 1 (pi-NO-GO): HEAD == lokales origin/main beweist
    nichts gegenueber dem Server. Wurde dort inzwischen gemergt, ohne dass
    `_haupt` fetcht, sind beide lokalen Refs gleich UND veraltet — die alte
    Datei darf nicht grün werden. `git ls-remote` liest nur, kein Nachziehen."""
    haupt = projekt_basis(welt, monkeypatch, mit_stueck=False)[1]
    _schreibe(haupt / FREMD_REL, ORIGINAL)
    _git(haupt, "add", "--", FREMD_REL)
    _git(haupt, "commit", "-m", "Test gelandet")
    _git(haupt, "push", "origin", "main")
    projekt_plan(welt, [FREMD_REL])       # Ziffer passt zur LOKALEN Datei
    # Ein anderer Klon schiebt auf den Server; `_haupt` fetcht bewusst nicht.
    anderer = welt.basis / "anderer"
    _git(welt.basis, "clone", str(welt.basis / "ablage" / PROJEKT_FORM
                                 / "haupt_origin.git"), str(anderer))
    _schreibe(anderer / "README.md", b"Server weiter\n")
    _git(anderer, "add", "--", "README.md")
    _git(anderer, "commit", "-m", "Server weiter")
    _git(anderer, "push", "origin", "main")
    # Lokal bleiben HEAD und origin/main gleich — der alte Vergleich reichte.
    assert _git(haupt, "rev-parse", "HEAD") == _git(haupt, "rev-parse", "origin/main")
    with pytest.raises(ValueError) as exc:
        _projekt_ort(FREMD_REL)
    assert "veraltet" in str(exc.value) and "fetch origin main" in str(exc.value), \
        str(exc.value)
    ziffer, abweichung = gv._beispiel_test_datei_ziffer(
        "%s:%s" % (PROJEKT_FORM, FREMD_REL), BASIS_ORDNER)
    assert ziffer is None and "veraltet" in abweichung, abweichung
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert "veraltet" in ausgabe, ausgabe


def test_alt_block_testzeile_ohne_ziffer_behaelt_pfad(welt, capsys):
    """Pannenhilfe #4194: Alt-Block mit Test-Zeile ohne Prüfziffer behält den Pfad als Schlüssel."""
    welt.set_test("tests/test_eigen.py")
    kopf = ("# Fixture\n\n### Beispiele zur Abnahme\n\n"
            "1. **Gegeben** %s, **wenn** er fehlt, **dann** Stopp.\n")
    alt = (kopf % "alt" + "**Test:** tests/test_eigen.py\n"
           "**Abnahme:** Hans 2026-10-25 · ja · Prüfziffer 3e1173a84fd9\n")
    _schreibe(welt.set_root / PAPIER, alt.encode("utf-8"))
    _git(welt.set_root, "add", "--", PAPIER)
    _git(welt.set_root, "commit", "-m", "Alt-Block ohne Ziffer")
    welt.claim_base = _git(welt.set_root, "rev-parse", "HEAD")
    zt = _ziffer(welt.set_root / "tests/test_eigen.py")
    neu = kopf % "neu" + f"**Test:** tests/test_eigen.py · Prüfziffer {zt}\n"
    z = gv.beispiel_bloecke(neu, str(welt.set_root))[0]["abnahme_ziffer"]
    neu += (f"**Abnahme:** Sitzung 2026-11-20 · Halte-Tafel beispiele=semi · Zeile 7"
            f" · Prüfziffer {z} · vorläufig\n")
    _schreibe(welt.set_root / PAPIER, neu.encode("utf-8"))
    _git(welt.set_root, "add", "--", PAPIER)
    _git(welt.set_root, "commit", "-m", "Nachfolger")
    gesehen = []
    args = argparse.Namespace(beispiele_hans_go=None, set_id="ticket-9001",
                              welle_id="W-FREMD-TEST", execute=True)
    rc = bv._beispiel_vergleich(args, str(welt.set_root), str(welt.set_root), [PAPIER],
                                welt.claim_base, True, alte_notiz=lambda *a, **k: True,
                                sitzung=lambda o: gesehen.append(o) or (True, []))
    erfasst = capsys.readouterr()
    assert rc == 0, erfasst.out + erfasst.err
    assert {(zi, tuple(p)) for _, _, _, alte in gesehen[0] for zi, p in alte} == {
        ("3e1173a84fd9", ("tests/test_eigen.py",))}
