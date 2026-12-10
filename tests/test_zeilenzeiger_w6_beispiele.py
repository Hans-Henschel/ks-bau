"""SYS-ZEILENZEIGER-WACHT-01 W6 (#3192): historische Abnahme beim Beispiel-Vergleich.

Beispiel- und Abnahme-Tests T1-T18 des Wellen-Plans (Abschnitt "### Tests"), vor dem
Bau geschrieben. Hans-Entscheid (#3192, 2026-12-01): bei eingefrorenen Plaenen bleibt die
Abnahme an die damalige Beispiel-/Test-Fassung gebunden (Datum + Fingerabdruck von damals);
eine neue Bedeutung durch spaetere Tests braucht eine neue Abnahme; die Kopplung der
Pruefziffer ans Landen faellt weg (Z4).

Beispiel 1: Gegeben ein eingefrorener Plan und ein spaeter verbesserter Test, wenn die
historische Abnahme gelesen wird, dann wird weder ihre Pruefziffer neu erfunden noch heutige
Zustimmung behauptet.
Beispiel 2: Gegeben ein neuer Bau aendert die Bedeutung eines Beispiels, wenn er zur Abnahme
kommt, dann wird die Bedeutungsaenderung Hans vorgelegt und nicht als reine Formaenderung
durchgewinkt.

Aufruf ueber die oeffentliche Kante `beispiel_vergleich._beispiel_vergleich` (wie
`tests/test_beispiel_vergleich_fremdrepo.py`). Wegwerf-Repos in `tmp_path`: Set-Repo als
Klon mit bare `origin` (Hauptlinie `origin/main`), Datums-Steuerung ueber
GIT_AUTHOR_DATE/GIT_COMMITTER_DATE. Nie das echte Repo, kein Netz, keine Wartezeiten.

Erwartung vor dem Bau: T1, T4a, T7 (Haupt-/Absolut-Fall mit Drift), T8, T13-Kontrollen,
T15a, T15b (mit Drift + Hans), T17a/b, T18 (Fassung B) sind rot (der heutige Code kennt
keinen historischen Weg); die Fall-Gruppen "Verhalten wie heute" (T2, T3, T5, T6, T9-T12,
T14, T15b ohne Drift, T16, T18 Fassung A) sind schon heute gruen.
"""

import argparse
import os
from pathlib import Path
import subprocess
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="baut echte Wegwerf-Git-Repos mit origin und gesteuerten Commit-Daten und startet git als Kindprozess; der Landen-Vergleich ueber die Git-Historie laesst sich nur an echtem git belegen",
    zustaendig="SYS-ZEILENZEIGER-WACHT-01 W6 (#3192)",
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import beispiel_vergleich as bv  # noqa: E402
import gate_vorflug as gv  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402


NR = "9942"                      # Ticket-Nummer im Namen des Wegwerf-Steuer-Ordners
PLAN = "plan/BAUPLAN_W6Test.md"
PLAN_NEU = "plan/neu/BAUPLAN_W6Test.md"
TEST = "tests/test_hist.py"
HIST = "historisch: Abnahme passt zum Stand von main am"
HANS = "2026-11-20 · Hans: ja, neue Abnahme"
PROJEKT = "RTS-BR"
FREMD_REL = "tests/test_abgenommen.py"
BEISPIELE = (
    "1. **Gegeben** ein eingefrorener Plan, **wenn** gelesen, **dann** keine Zustimmung erfunden.",
    "2. **Gegeben** ein Bau aendert die Bedeutung, **wenn** er zur Abnahme kommt, **dann** liegt es Hans vor.",
)
BEISPIELE_2 = (
    "1. **Gegeben** ein eingefrorener Plan, **wenn** gelesen, **dann** neue Bedeutung.",
    BEISPIELE[1],
)
ABN = ("hans", "2026-11-10", "ja")


# ---------------------------------------------------------------------------
# Git-Helfer
# ---------------------------------------------------------------------------

def _stempel(datum):
    return datum if "T" in datum else f"{datum}T12:00:00+0000"


def _git(root, *args, datum=None, roh=False):
    env = dict(os.environ)
    if datum:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = _stempel(datum)
    result = subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-c", f"core.hooksPath={os.devnull}",
         "-c", "user.name=W6 Fixture", "-c", "user.email=fixture@invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=str(root), env=env, capture_output=True, **verborgen_kwargs())
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    return result.stdout if roh else result.stdout.decode("utf-8").strip()


def _commit(root, nachricht, datum, dateien, push=None):
    """dateien: {rel: bytes | None (= loeschen) | ("mv", neu_rel)}."""
    for rel, inhalt in dateien.items():
        if inhalt is None:
            _git(root, "rm", "-q", "--", rel)
        elif isinstance(inhalt, tuple):
            ziel = Path(root) / inhalt[1]
            ziel.parent.mkdir(parents=True, exist_ok=True)
            _git(root, "mv", rel, inhalt[1])
        else:
            pfad = Path(root) / rel
            pfad.parent.mkdir(parents=True, exist_ok=True)
            pfad.write_bytes(inhalt)
            _git(root, "add", "--", rel)
    _git(root, "commit", "-q", "-m", nachricht, datum=datum)
    if push:
        _git(root, "push", "-q", "origin", f"HEAD:{push}")


def _bare(basis, name):
    pfad = basis / name
    _git(basis, "init", "-q", "--bare", "--initial-branch", "main", str(pfad))
    return pfad


def _repo_mit_origin(basis, name, origin_name):
    origin = _bare(basis, origin_name)
    repo = basis / name
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", "--initial-branch", "main")
    _git(repo, "remote", "add", "origin", str(origin))
    return repo


# ---------------------------------------------------------------------------
# Plan- und Ziffer-Bau (Handrechnung wie `_beispiel_block_lesen`, mit
# der EINGETRAGENEN Test-Ziffer; Selbsttest unten gegen das Gate)
# ---------------------------------------------------------------------------

def fassung(n):
    return f"def test_x():\n    assert {n} == {n}\n".encode("utf-8")


def zif(raw):
    return gv._beispiel_ziffer(raw.decode("utf-8"))


def block_ziffer(beispiele, tests):
    basis = [b.rstrip() for b in beispiele]
    for pfad, ziffer in tests:
        basis.append(f"**Test:** {pfad} · Prüfziffer {ziffer}")
        basis.append(ziffer)
    return gv._beispiel_ziffer("\n".join(basis))


def abnahme_zeile(spec, ziffer):
    if spec[0] == "hans":
        return f"**Abnahme:** Hans {spec[1]} · {spec[2]} · Prüfziffer {ziffer}"
    _, datum, stellung, nr, vorlaeufig = spec
    return (f"**Abnahme:** Sitzung {datum} · Halte-Tafel beispiele={stellung} · Zeile {nr}"
            f" · Prüfziffer {ziffer}" + (" · vorläufig" if vorlaeufig else ""))


class Stand:
    def __init__(self, text, ziffer, test_ziffer):
        self.text = text
        self.z = ziffer
        self.zt = test_ziffer


def baue_plan(*, test_ziffer, beispiele=BEISPIELE, pfad=TEST, abnahme=ABN,
              nachsatz="Nachsatz.\n"):
    z = block_ziffer(beispiele, [(pfad, test_ziffer)])
    zeilen = ["# Plan W6-Fixture", "", "### Beispiele zur Abnahme", "", *beispiele,
              f"**Test:** {pfad} · Prüfziffer {test_ziffer}",
              abnahme_zeile(abnahme, z), "", "## Nach dem Block", "", nachsatz]
    return Stand("\n".join(zeilen), z, test_ziffer)


def P(text):
    return {PLAN: text.encode("utf-8")}


def T(raw, rel=TEST):
    return {rel: raw}


class Welt:
    def __init__(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
        for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
            monkeypatch.delenv(name, raising=False)
        self.basis = tmp_path.resolve()
        self.monkeypatch = monkeypatch
        self.klon = _repo_mit_origin(self.basis, NR, "origin.git")
        self.origin = self.basis / "origin.git"
        self.claim_base = None
        self.notices = []

    def main(self, nachricht, datum, dateien):
        _commit(self.klon, nachricht, datum, dateien, push="main")

    def ticket(self):
        _git(self.klon, "checkout", "-q", "-b", f"ticket/{NR}-w6")
        self.claim_base = _git(self.klon, "rev-parse", "HEAD")

    def tcommit(self, nachricht, dateien, datum="2026-11-20"):
        _commit(self.klon, nachricht, datum, dateien)

    def lies(self, rel):
        return (self.klon / rel).read_bytes()

    def pruefe_stand(self, rel, datum, raw):
        """Selbstkontrolle der Fixture: der Stand der Hauptlinie am Stichtag."""
        oid = _git(self.klon, "rev-list", "-1", "--first-parent",
                   f"--until={datum} 23:59:59", "origin/main", "--", rel)
        assert oid, f"Fixture: kein Hauptlinien-Commit fuer {rel} bis {datum}"
        assert _git(self.klon, "show", f"{oid}:{rel}", roh=True) == raw

    def vergleich(self, capsys, *, hans=None, sitzung=None, manifest=None,
                  verschiebungen=None, worktree=None, claim_base=None):
        wt = str(worktree or self.klon)
        args = argparse.Namespace(beispiele_hans_go=hans, set_id=f"ticket-{NR}",
                                  welle_id="W6", execute=True)
        rc = bv._beispiel_vergleich(
            args, wt, wt, manifest if manifest is not None else [PLAN],
            claim_base or self.claim_base, True,
            alte_notiz=lambda *a, **k: self.notices.append((a, k)) or True,
            verschiebungen=verschiebungen, sitzung=sitzung)
        erfasst = capsys.readouterr()
        return rc, erfasst.out + erfasst.err


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Welt(tmp_path, monkeypatch)


def verlauf(w, schritte, ticket=True):
    """Hauptlinie: Start, dann je Schritt (datum, dateien); danach der Ticket-Zweig."""
    w.main("Start", "2026-11-01", {"README.md": b"x\n"})
    for datum, dateien in schritte:
        w.main(f"Schritt {datum}", datum, dateien)
    if ticket:
        w.ticket()


def standard(w, *, drift=True, abnahme=ABN, beispiele=BEISPIELE, test_ziffer=None):
    """Test Fassung 1 (11-05), Plan mit Abnahme (11-10), optional Drift auf main
    (Fassung 2, 11-12, anderes Ticket); danach zweigt das Ticket ab."""
    st = baue_plan(test_ziffer=test_ziffer or zif(fassung(1)), abnahme=abnahme,
                   beispiele=beispiele)
    schritte = [("2026-11-05", T(fassung(1))), ("2026-11-10", P(st.text))]
    if drift:
        schritte.append(("2026-11-12", T(fassung(2))))
    verlauf(w, schritte)
    return st


def ticket_beruehrt_nur_plan(w, st, nachsatz="Nachsatz.\nZusatz des Tickets.\n"):
    neu = st.text.replace("Nachsatz.\n", nachsatz)
    assert neu != st.text
    w.tcommit("Ticket beruehrt nur den Plan", P(neu))
    return neu


def kein_historisch(ausgabe):
    assert HIST not in ausgabe, ausgabe


def sitzung_ok(ort_abnahmen):
    return True, ["[beispiel-vergleich] Sitzungs-Abnahme (Fixture)"]


# ---------------------------------------------------------------------------
# Selbsttest der Fixture
# ---------------------------------------------------------------------------

def test_fixture_block_ziffer_gleich_gate(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / TEST).write_bytes(fassung(1))
    st = baue_plan(test_ziffer=zif(fassung(1)))
    for spec in (ABN, ("sitzung", "2026-11-10", "semi", 12, True)):
        text = baue_plan(test_ziffer=st.zt, abnahme=spec).text
        block = gv.beispiel_bloecke(text, str(tmp_path))[0]
        assert block["abnahme_ziffer"] == st.z
        assert gv.beispiel_block_klassifizieren(block) == "gueltig", block


# ---------------------------------------------------------------------------
# T1 (Beispiel 1)
# ---------------------------------------------------------------------------

def test_t01_beispiel1_historisch_gruen_ohne_neue_ziffer_ohne_zustimmung(welt, capsys):
    st = standard(welt, drift=True)
    welt.pruefe_stand(TEST, "2026-11-10", fassung(1))
    ticket_beruehrt_nur_plan(welt, st)
    vorher = welt.lies(PLAN)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert f"{HIST} 2026-11-10" in ausgabe, ausgabe
    assert "🔴" not in ausgabe, ausgabe
    assert st.z in ausgabe, "die Ziffer steht unveraendert in der Meldung"
    assert "heute: anders" in ausgabe, ausgabe
    assert welt.lies(PLAN) == vorher, "Plan-Bytes unveraendert"
    assert "0 gültige Block-Endstände" in ausgabe, "historisch zaehlt nicht als gueltig"
    assert welt.notices == []


# ---------------------------------------------------------------------------
# T2 (Beispiel 2): das Ticket aendert den Test, Block unveraendert -> Exit 2
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("hans,sitzung", [(None, None), (HANS, None), (None, sitzung_ok)],
                         ids=["ohne", "hans_go", "sitzung_abnahme"])
def test_t02_beispiel2_ticket_aendert_test_stoppt_auch_mit_hans_und_sitzung(
        welt, capsys, hans, sitzung):
    standard(welt, drift=False)
    welt.tcommit("Ticket aendert den Test", T(fassung(2)))
    rc, ausgabe = welt.vergleich(capsys, hans=hans, sitzung=sitzung)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)
    assert welt.notices == [], "Hans-Schalter und Sitzung heben Pruefung 1 nicht auf"


# ---------------------------------------------------------------------------
# T3 (Beispiel 2): Beispiel-Zeile ohne neue Ziffer -> Exit 2
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("hans", [None, HANS])
def test_t03_beispiel2_beispielzeile_ohne_neue_ziffer_stoppt(welt, capsys, hans):
    st = standard(welt, drift=True)
    neu = st.text.replace(BEISPIELE[0], BEISPIELE[0] + " (neu gedeutet)")
    assert neu != st.text
    welt.tcommit("Ticket aendert eine Beispiel-Zeile", P(neu))
    rc, ausgabe = welt.vergleich(capsys, hans=hans)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)
    assert welt.notices == []


# ---------------------------------------------------------------------------
# T4: frueher geloeschter Test historisch; vom Ticket geloeschter Test Exit 2
# ---------------------------------------------------------------------------

def test_t04a_frueher_geloeschter_test_historisch_mit_geloescht(welt, capsys):
    st = baue_plan(test_ziffer=zif(fassung(1)))
    verlauf(welt, [("2026-11-05", T(fassung(1))), ("2026-11-10", P(st.text)),
                   ("2026-11-12", {TEST: None})])
    ticket_beruehrt_nur_plan(welt, st)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert f"{HIST} 2026-11-10" in ausgabe, ausgabe
    assert "heute: gelöscht" in ausgabe, ausgabe


def test_t04b_vom_ticket_geloeschter_test_stoppt(welt, capsys):
    standard(welt, drift=False)
    welt.tcommit("Ticket loescht den Test", {TEST: None})
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)


# ---------------------------------------------------------------------------
# T5: damalige Fassung nicht auffindbar -> Exit 2, nie gruen
# ---------------------------------------------------------------------------

def test_t05a_erfundene_ziffer_stoppt_nie_gruen(welt, capsys):
    st = standard(welt, drift=True, test_ziffer="0123456789ab")
    ticket_beruehrt_nur_plan(welt, st)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)
    assert "🟢" not in ausgabe, ausgabe


def test_t05b_flacher_klon_stoppt_mit_grund(welt, capsys):
    st = standard(welt, drift=True)
    flach = welt.basis / "flach"
    _git(welt.basis, "clone", "-q", "--depth", "1", "--branch", "main",
         welt.origin.as_uri(), str(flach))
    assert _git(flach, "rev-parse", "--is-shallow-repository") == "true"
    _git(flach, "checkout", "-q", "-b", f"ticket/{NR}-flach")
    basis = _git(flach, "rev-parse", "HEAD")
    neu = st.text.replace("Nachsatz.\n", "Nachsatz.\nZusatz.\n")
    _commit(flach, "Ticket beruehrt nur den Plan", "2026-11-20", {PLAN: neu.encode("utf-8")})
    rc, ausgabe = welt.vergleich(capsys, worktree=flach, claim_base=basis)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)
    grund = ausgabe.casefold()
    assert any(w in grund for w in ("flach", "shallow", "nicht auffindbar", "nicht bestimmbar")), \
        "Meldung muss den Grund nennen (flacher Verlauf / Fassung nicht auffindbar)\n" + ausgabe


# ---------------------------------------------------------------------------
# T6 (Beispiel 2): Ersatz-Block mit neuer Ziffer an alter Stelle -> Pruefung 2
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("modus", ["ohne", "hans_go", "sitzung_abnahme"])
def test_t06_ersatz_block_pruefung2_block_fehlt_hans_go_oder_sitzung_noetig(
        welt, capsys, modus):
    st = standard(welt, drift=False)
    ersatz = baue_plan(test_ziffer=st.zt, beispiele=BEISPIELE_2)
    assert ersatz.z != st.z
    welt.tcommit("Ersatz-Block mit neuer Ziffer", P(ersatz.text))
    rc, ausgabe = welt.vergleich(
        capsys, hans=HANS if modus == "hans_go" else None,
        sitzung=sitzung_ok if modus == "sitzung_abnahme" else None)
    assert f"Block mit Ziffer {st.z} fehlt" in ausgabe, ausgabe
    if modus == "ohne":
        assert rc == 2, ausgabe
        assert welt.notices == []
    else:
        assert rc == 0, ausgabe
        assert bool(welt.notices) == (modus == "hans_go"), ausgabe


@pytest.mark.parametrize("mit_test", [False, True], ids=["ohne_testzeile", "mit_testzeile"])
def test_t06b_sitzung_ordnet_nachfolger_ohne_testzeile_ueber_papier(welt, capsys, mit_test):
    """#2678 Befund ticketweg 124: ohne `**Test:**`-Zeile ist das Plan-Papier der Schluessel."""
    def plan(beispiele, abnahme):
        if mit_test:
            return baue_plan(test_ziffer=zif(fassung(1)), beispiele=beispiele, abnahme=abnahme)
        z = block_ziffer(beispiele, [])
        return Stand("\n".join(["# Plan", "", "### Beispiele zur Abnahme", "", *beispiele,
                                abnahme_zeile(abnahme, z), ""]), z, None)
    alt = plan(BEISPIELE, ABN)
    verlauf(welt, [("2026-11-05", T(fassung(1))), ("2026-11-10", P(alt.text))])
    neu = plan(BEISPIELE_2, ("sitzung", "2026-11-20", "semi", 7, True))
    welt.tcommit("Sitzungs-Nachfolger", P(neu.text))
    gesehen = []
    rc, ausgabe = welt.vergleich(capsys, sitzung=lambda o: gesehen.append(o) or (True, []))
    schluessel = [TEST] if mit_test else [PLAN]
    assert rc == 0, ausgabe
    assert {(s, z, tuple(p)) for _, s, _, alte in gesehen[0] for z, p in alte} == {
        (s, alt.z, tuple(schluessel)) for s in ("HEAD", "Arbeitsstand")}
    assert [[(a["eingetragen"], a["test_pfade"]) for a in o[2]] for o in gesehen[0]] == [
        [(neu.z, schluessel)]] * 2


# ---------------------------------------------------------------------------
# T7: Fremd-Repo (absolut und <Projekt>:<Pfad>)
# ---------------------------------------------------------------------------

def _fremd_aufbau(w, form, werkstueck):
    """Test im zweiten Repo (v1 am 11-05 auf dessen origin/main); Drift (v2, 11-12)
    entweder auf main (werkstueck=False) oder nur lokal im Werkstueck des Tickets."""
    if form == "absolut":
        zr = _repo_mit_origin(w.basis, "zweitrepo", "zweit_origin.git")
        _commit(zr, "Start", "2026-11-01", {"README.md": b"z\n"}, push="main")
        _commit(zr, "Test 1", "2026-11-05", {FREMD_REL: fassung(1)}, push="main")
        pfad = f"{zr.as_posix()}/{FREMD_REL}"
        drift_repo = zr
    else:
        ablage = w.basis / "ablage"
        w.monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
        haupt = ablage / PROJEKT / "_haupt"
        haupt.mkdir(parents=True)
        _git(haupt, "init", "-q", "--initial-branch", "main")
        _commit(haupt, "Grundkopie", "2026-11-01", {"README.md": b"h\n"})
        bare = ablage / PROJEKT / "haupt_origin.git"
        _git(ablage / PROJEKT, "clone", "-q", "--bare", str(haupt), str(bare))
        _git(haupt, "remote", "add", "origin", str(bare))
        _git(haupt, "fetch", "-q", "origin")
        _commit(haupt, "Test 1", "2026-11-05", {FREMD_REL: fassung(1)}, push="main")
        drift_repo = haupt
        if werkstueck:
            stueck = ablage / PROJEKT / NR
            stueck.mkdir(parents=True)
            _git(stueck, "init", "-q", "--initial-branch", "main")
            _commit(stueck, "Start", "2026-11-01", {"README.md": b"s\n"})
            sbare = ablage / PROJEKT / "stueck_origin.git"
            _git(ablage / PROJEKT, "clone", "-q", "--bare", str(stueck), str(sbare))
            _git(stueck, "remote", "add", "origin", str(sbare))
            _git(stueck, "fetch", "-q", "origin")
            _commit(stueck, "Test 1", "2026-11-05", {FREMD_REL: fassung(1)}, push="main")
            drift_repo = stueck
        pfad = f"{PROJEKT}:{FREMD_REL}"
    st = baue_plan(test_ziffer=zif(fassung(1)), pfad=pfad)
    verlauf(w, [("2026-11-10", P(st.text))])
    _commit(drift_repo, "Test 2 (Drift)", "2026-11-12", {FREMD_REL: fassung(2)},
            push=None if werkstueck else "main")
    return st


@pytest.mark.parametrize("form,werkstueck", [
    ("absolut", False), ("projekt", False), ("absolut", True), ("projekt", True)],
    ids=["absolut_drift_main", "projekt_drift_main", "absolut_drift_werkstueck",
         "projekt_drift_werkstueck"])
def test_t07_fremd_repo_drift_auf_main_historisch_drift_im_werkstueck_stoppt(
        welt, capsys, form, werkstueck):
    st = _fremd_aufbau(welt, form, werkstueck)
    ticket_beruehrt_nur_plan(welt, st)
    rc, ausgabe = welt.vergleich(capsys)
    if werkstueck:
        assert rc == 2, ausgabe
        kein_historisch(ausgabe)
    else:
        assert rc == 0, ausgabe
        assert f"{HIST} 2026-11-10" in ausgabe, ausgabe


# ---------------------------------------------------------------------------
# T8: umbenanntes Plan-Papier mit historischem Block
# ---------------------------------------------------------------------------

def test_t08_umbenanntes_plan_papier_historischer_block_gruen(welt, capsys):
    standard(welt, drift=True)
    welt.tcommit("Plan verschoben", {PLAN: ("mv", PLAN_NEU)})
    rc, ausgabe = welt.vergleich(capsys, manifest=[PLAN_NEU],
                                 verschiebungen={PLAN: PLAN_NEU})
    assert rc == 0, ausgabe
    assert f"{HIST} 2026-11-10" in ausgabe, ausgabe


# ---------------------------------------------------------------------------
# T9 (Kontra E1/E2): Index-/Arbeitsstand-Aenderung nach spaeterer Verbesserung
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("variante", ["index", "arbeitsstand"])
def test_t09_test_nur_im_index_oder_arbeitsstand_geaendert_stoppt(welt, capsys, variante):
    standard(welt, drift=True)
    if variante == "index":
        (welt.klon / TEST).write_bytes(fassung(3))
        _git(welt.klon, "add", "--", TEST)
        (welt.klon / TEST).write_bytes(fassung(2))   # Platte wieder gleich: nur Index weicht ab
        stichwort = "Index"
    else:
        (welt.klon / TEST).write_bytes(fassung(3))   # nur die Arbeitsdatei weicht ab
        stichwort = "Arbeitsstand"
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    assert stichwort in ausgabe, ausgabe
    kein_historisch(ausgabe)


def test_t09_frueher_geloeschte_datei_im_arbeitsstand_wieder_angelegt_stoppt(welt, capsys):
    st = baue_plan(test_ziffer=zif(fassung(1)))
    verlauf(welt, [("2026-11-05", T(fassung(1))), ("2026-11-10", P(st.text)),
                   ("2026-11-12", {TEST: None})])
    (welt.klon / TEST).parent.mkdir(parents=True, exist_ok=True)
    (welt.klon / TEST).write_bytes(fassung(1))     # nie hinzugefuegt, nur Platte
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)


# ---------------------------------------------------------------------------
# T10 (Treue A3): nur eine spaetere / nur eine vor der letzten Aenderung am Stichtag
# ---------------------------------------------------------------------------

def test_t10_ziffer_passt_nur_zu_fassung_nach_dem_abnahme_datum_stoppt(welt, capsys):
    st = baue_plan(test_ziffer=zif(fassung(1)))
    verlauf(welt, [("2026-11-05", T(fassung(0))), ("2026-11-10", P(st.text)),
                   ("2026-11-12", T(fassung(1))), ("2026-11-14", T(fassung(2)))])
    welt.pruefe_stand(TEST, "2026-11-10", fassung(0))
    ticket_beruehrt_nur_plan(welt, st)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)


def test_t10_ziffer_passt_nur_zu_fassung_vor_der_letzten_aenderung_am_stichtag_stoppt(
        welt, capsys):
    st = baue_plan(test_ziffer=zif(fassung(1)))      # Fassung A
    verlauf(welt, [("2026-11-03", T(fassung(1))),
                   ("2026-11-10T10:00:00+0000", T(fassung(2))),   # B, selber Tag
                   ("2026-11-10T14:00:00+0000", P(st.text)),
                   ("2026-11-14", T(fassung(3)))])
    welt.pruefe_stand(TEST, "2026-11-10", fassung(2))
    ticket_beruehrt_nur_plan(welt, st)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)


# ---------------------------------------------------------------------------
# T11 (Treue A5): nur in eigenem, nicht gemergtem Ticket-Commit / fremdem Zweig
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("quelle", ["ticket_commit", "fremder_zweig"])
def test_t11_fassung_nur_im_eigenen_commit_oder_fremden_zweig_stoppt(welt, capsys, quelle):
    st = baue_plan(test_ziffer=zif(fassung(7)))
    verlauf(welt, [("2026-11-05", T(fassung(0))), ("2026-11-10", P(st.text))], ticket=False)
    if quelle == "fremder_zweig":
        _git(welt.klon, "checkout", "-q", "-b", "fremd")
        _commit(welt.klon, "fremde Fassung", "2026-11-08", T(fassung(7)))
        _git(welt.klon, "push", "-q", "origin", "fremd")
        _git(welt.klon, "checkout", "-q", "main")
        welt.ticket()
        ticket_beruehrt_nur_plan(welt, st)
    else:
        welt.ticket()
        welt.tcommit("Eigene Fassung im Ticket", T(fassung(7)), datum="2026-11-08")
        welt.tcommit("Spaetere Fassung im Ticket", T(fassung(8)))
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)


# ---------------------------------------------------------------------------
# T12 (Plan-Gegencheck): Zweig-Entstehung vor, Merge nach dem Abnahme-Datum
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("merge_datum,erwartet", [("2026-11-12", 2), ("2026-11-08", 0)],
                         ids=["gemergt_nach_dem_datum", "gemergt_vor_dem_datum"])
def test_t12_merge_nach_dem_datum_stoppt_merge_vor_dem_datum_historisch(
        welt, capsys, merge_datum, erwartet):
    st = baue_plan(test_ziffer=zif(fassung(1)))
    welt.main("Start", "2026-11-01", {"README.md": b"x\n"})
    welt.main("Fassung 0", "2026-11-02", T(fassung(0)))
    _git(welt.klon, "checkout", "-q", "-b", "feat")
    _commit(welt.klon, "Fassung 1 auf dem Zweig", "2026-11-05", T(fassung(1)))
    _git(welt.klon, "checkout", "-q", "main")

    def merge():
        _git(welt.klon, "merge", "-q", "--no-ff", "-m", "Merge feat", "feat",
             datum=merge_datum)
        _git(welt.klon, "push", "-q", "origin", "HEAD:main")

    if merge_datum < "2026-11-10":
        merge()
        welt.main("Plan mit Abnahme", "2026-11-10", P(st.text))
    else:
        welt.main("Plan mit Abnahme", "2026-11-10", P(st.text))
        merge()
    welt.main("Drift", "2026-11-14", T(fassung(2)))
    welt.pruefe_stand(TEST, "2026-11-10", fassung(1) if erwartet == 0 else fassung(0))
    welt.ticket()
    ticket_beruehrt_nur_plan(welt, st)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == erwartet, ausgabe
    if erwartet == 0:
        assert f"{HIST} 2026-11-10" in ausgabe, ausgabe
    else:
        kein_historisch(ausgabe)


# ---------------------------------------------------------------------------
# T13 (Plan-Gegencheck, Kern): jede Netto-Aenderung an der Abnahme-Zeile
# ---------------------------------------------------------------------------

SITZ = ("sitzung", "2026-11-10", "aus", 12, False)
SEMI = ("sitzung", "2026-11-10", "semi", 12, False)
FAELLE_T13 = [
    ("datum_hinter_die_landung", ("hans", "2026-11-03", "ja"), ("hans", "2026-11-10", "ja"), 2),
    ("datum_spaeter", ABN, ("hans", "2026-11-11", "ja"), 2),
    ("wortlaut", ABN, ("hans", "2026-11-10", "ja, aber anders"), 2),
    ("sitzung_stellung", SITZ, ("sitzung", "2026-11-10", "semi", 12, False), 2),
    ("sitzung_zeilennummer", SITZ, ("sitzung", "2026-11-10", "aus", 13, False), 2),
    ("sitzung_vorlaeufig", SEMI, ("sitzung", "2026-11-10", "semi", 12, True), 2),
    ("kontrolle_sitzung_unveraendert", SITZ, SITZ, 0),
    ("nur_zeilenenden", ABN, "crlf", 0),
]


@pytest.mark.parametrize("name,alt,neu,erwartet", FAELLE_T13,
                         ids=[f[0] for f in FAELLE_T13])
def test_t13_netto_aenderung_an_der_abnahme_zeile_stoppt_nur_zeilenenden_nicht(
        welt, capsys, name, alt, neu, erwartet):
    st = standard(welt, drift=True, abnahme=alt)
    if neu == "crlf":
        welt.tcommit("Nur Zeilenenden", {PLAN: st.text.replace("\n", "\r\n").encode("utf-8")})
    elif neu == alt:
        ticket_beruehrt_nur_plan(welt, st)
    else:
        aenderung = baue_plan(test_ziffer=st.zt, abnahme=neu)
        assert aenderung.z == st.z
        welt.tcommit("Abnahme-Zeile geaendert", P(aenderung.text))
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == erwartet, ausgabe
    if erwartet == 0:
        assert f"{HIST} {alt[1]}" in ausgabe, ausgabe
    else:
        kein_historisch(ausgabe)


# ---------------------------------------------------------------------------
# T14: Datum eines abweichung-Blocks nur im Index / nur im Arbeitsstand geaendert
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("variante", ["index", "arbeitsstand"])
def test_t14_datum_nur_im_index_oder_arbeitsstand_geaendert_stoppt(welt, capsys, variante):
    st = standard(welt, drift=True)
    neu = baue_plan(test_ziffer=st.zt, abnahme=("hans", "2026-11-11", "ja")).text
    (welt.klon / PLAN).write_bytes(neu.encode("utf-8"))
    if variante == "index":
        _git(welt.klon, "add", "--", PLAN)
        (welt.klon / PLAN).write_bytes(st.text.encode("utf-8"))   # Platte wieder gleich
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)


# ---------------------------------------------------------------------------
# T15a / T15b: Zwischen-Commits
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("was", ["test_datei", "block_text"])
def test_t15a_zwischen_commit_vollstaendig_zurueckgenommen_historisch(welt, capsys, was):
    st = standard(welt, drift=True)
    if was == "test_datei":
        welt.tcommit("Test im Zwischen-Commit geaendert", T(fassung(3)))
        welt.tcommit("Test zurueck", T(fassung(2)))
    else:
        zwischen = st.text.replace(BEISPIELE[0], BEISPIELE[0] + " (Zwischenstand)")
        welt.tcommit("Block-Text im Zwischen-Commit geaendert", P(zwischen))
        welt.tcommit("Block-Text zurueck", P(st.text))
    assert _git(welt.klon, "diff", "--name-only", welt.claim_base, "HEAD") == ""
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert f"{HIST} 2026-11-10" in ausgabe, ausgabe


@pytest.mark.parametrize("drift,hans,erwartet", [
    (False, None, 2), (False, HANS, 0), (True, None, 2), (True, HANS, 0)],
    ids=["gueltig_ohne_hans", "gueltig_hans_go", "historisch_ohne_hans", "historisch_hans_go"])
def test_t15b_zwischen_commit_mit_neuer_abnahme_ziffer_verlangt_pruefung2(
        welt, capsys, drift, hans, erwartet):
    st = standard(welt, drift=drift)
    ersatz = baue_plan(test_ziffer=st.zt, beispiele=BEISPIELE_2)
    assert ersatz.z != st.z
    welt.tcommit("Zwischen-Commit mit neuer Abnahme-Ziffer", P(ersatz.text))
    welt.tcommit("Rueckkehr zur alten Ziffer", P(st.text))
    rc, ausgabe = welt.vergleich(capsys, hans=hans)
    assert f"Block mit Ziffer {ersatz.z} fehlt" in ausgabe, ausgabe
    assert rc == erwartet, ausgabe
    assert bool(welt.notices) == (erwartet == 0), ausgabe


# ---------------------------------------------------------------------------
# T16 (Abgrenzung): heute gueltiger Block, nur Datum/Wortlaut geaendert -> wie heute
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("neu", [("hans", "2026-11-11", "ja"), ("hans", "2026-11-10", "ja, doch")],
                         ids=["datum", "wortlaut"])
def test_t16_gueltiger_block_nur_datum_oder_wortlaut_geaendert_wie_heute_gruen(
        welt, capsys, neu):
    st = standard(welt, drift=False)
    aenderung = baue_plan(test_ziffer=st.zt, abnahme=neu)
    assert aenderung.z == st.z
    welt.tcommit("Datum/Wortlaut geaendert", P(aenderung.text))
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert "🟢" in ausgabe, ausgabe
    kein_historisch(ausgabe)


# ---------------------------------------------------------------------------
# T17 (Plan-Gegencheck 7328502193): Umbenennung der Test-Datei
# ---------------------------------------------------------------------------

ALT_REL = "tests/test_alt.py"
NEU_REL = "tests/test_neu.py"


def test_t17a_test_datei_nach_dem_abnahmetag_umbenannt_plan_traegt_heutigen_pfad_historisch(
        welt, capsys):
    st = baue_plan(test_ziffer=zif(fassung(1)), pfad=NEU_REL)
    verlauf(welt, [("2026-11-05", T(fassung(1), ALT_REL)), ("2026-11-10", P(st.text)),
                   ("2026-11-12", {ALT_REL: ("mv", NEU_REL)}),
                   ("2026-11-14", T(fassung(2), NEU_REL))])
    ticket_beruehrt_nur_plan(welt, st)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert f"{HIST} 2026-11-10" in ausgabe, ausgabe


def test_t17b_test_datei_nach_dem_abnahmetag_umbenannt_plan_traegt_alten_pfad_historisch(
        welt, capsys):
    st = baue_plan(test_ziffer=zif(fassung(1)), pfad=ALT_REL)
    verlauf(welt, [("2026-11-05", T(fassung(1), ALT_REL)), ("2026-11-10", P(st.text)),
                   ("2026-11-12", {ALT_REL: ("mv", NEU_REL)}),
                   ("2026-11-14", T(fassung(2), NEU_REL))])
    ticket_beruehrt_nur_plan(welt, st)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 0, ausgabe
    assert f"{HIST} 2026-11-10" in ausgabe, ausgabe


def test_t17c_am_stichtag_noch_nicht_vorhandene_datei_stoppt(welt, capsys):
    st = baue_plan(test_ziffer=zif(fassung(1)), pfad=NEU_REL)
    verlauf(welt, [("2026-11-10", P(st.text)),
                   ("2026-11-12", T(fassung(1), NEU_REL)),
                   ("2026-11-14", T(fassung(2), NEU_REL))])
    ticket_beruehrt_nur_plan(welt, st)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == 2, ausgabe
    kein_historisch(ausgabe)


# ---------------------------------------------------------------------------
# T18 (Plan-Gegencheck 7328502193): genau eine Fassung
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("gehoert_zu,erwartet", [("A", 2), ("B", 0)],
                         ids=["ziffer_gehoert_zu_fassung_a", "ziffer_gehoert_zu_fassung_b"])
def test_t18_nur_der_stand_am_stichtag_zaehlt(welt, capsys, gehoert_zu, erwartet):
    a, b = fassung(1), fassung(2)
    st = baue_plan(test_ziffer=zif(a if gehoert_zu == "A" else b))
    verlauf(welt, [("2026-11-03", T(a)), ("2026-11-08", T(b)), ("2026-11-10", P(st.text)),
                   ("2026-11-14", T(fassung(3)))])
    welt.pruefe_stand(TEST, "2026-11-10", b)
    ticket_beruehrt_nur_plan(welt, st)
    rc, ausgabe = welt.vergleich(capsys)
    assert rc == erwartet, ausgabe
    if erwartet == 0:
        assert f"{HIST} 2026-11-10" in ausgabe, ausgabe
    else:
        kein_historisch(ausgabe)
