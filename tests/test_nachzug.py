"""SYS-NACHZUG-02 - Nachzug von main (scripts/nachzug.py, Anlasser nachzug_melder.sh).

Abnahme A12 (gleicher Stand: keine Ausgabe, neuer Stand: genau eine Zeile), A17 (Aufforderung bei eigener
Arbeit, der Hook merged dort nie), A13 und SYS-NACHZUG-02 T1-T28 (Eingabe und Stop melden nur;
Ticket-Sitzungen bleiben unberuehrt). V1-Abweichung fuer die bestehenden Prozess-Vertraege und T14:
parallele Hook-Prozesse sowie Anlasser muessen ueber stdin/stdout und Exit 0 geprueft werden.
Echtes `git` in Temp-Repos, kein Netz: `origin` ist ein lokales Bare-Repo.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import abnahme_sicht  # noqa: E402
import nachzug  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402


def test_5442_prosa_ist_keine_steuerzeile():
    # Naechster Bestand: test_5442_planer_zeile_lesen; neu: Prosa und erlaubter Leerraum.
    for text in ("Planer: Hans entscheidet", "Planer: Du führst dieses Ticket", "Planer:"):
        assert nachzug.planer_lesen(text) == (None, None)
        assert nachzug.planer_steuerzeilen_entfernen(text) == text
    assert nachzug.planer_lesen("Planer:\t #05136  \t") == ("5136", None)
    for text in ("Planer: #abc", "Planer: #0", "Planer: #1\nPlaner:\t#2"):
        assert nachzug.planer_lesen(text)[1]


NACHZUG_PY = REPO / "scripts" / "nachzug.py"
NACHZUG_SH = REPO / "scripts" / "hooks" / "nachzug_melder.sh"
GIT_BASH = Path("C:/Program Files/Git/bin/bash.exe")
BASH = str(GIT_BASH) if GIT_BASH.exists() else shutil.which("bash")

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Hooks laufen als echte Prozesse (python, Git-Bash) gegen Temp-Repos mit echtem git und lokalem Bare-Origin; der Hook-Vertrag (Exit 0, stdin/stdout, Argumente) liegt an der Prozessgrenze",
    zustaendig="SYS-DELEGATOR-START-01 W-WIEDEREINSTIEG-1",
)


# E1e: Alt-Wert entfernt; Negativfaelle in test_nachzug_hinweis T13.
ROLLE_MINI = "## Rolle\nPlaner: Du führst dieses Ticket als Delegator und baust nie selbst.\n\n## Erster Schritt\nx\n"
ROLLE_TICKET = "## Rolle\nTicket-Sitzung: Du arbeitest dieses Ticket ab.\n\n## Erster Schritt\nx\n"


def git(wo, *args):
    p = subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@t", *args], cwd=str(wo),
                       capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    assert p.returncode == 0, (args, p.stderr)
    return p.stdout.strip()


def commit(wo, datei, inhalt, nachricht="c"):
    pfad = Path(wo) / datei
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(inhalt, encoding="utf-8")
    git(wo, "add", "-A")
    git(wo, "commit", "-q", "-m", nachricht)


class Welt:
    """origin (bare) + Pusher-Klon (spielt 'main wird neuer') + Mini-Klon (die Sitzung)."""

    def __init__(self, basis, rolle_text=ROLLE_MINI):
        self.origin = basis / "origin.git"
        self.pusher = basis / "pusher"
        self.mini = basis / "mini"
        git(basis, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(basis, "clone", "-q", str(self.origin), str(self.pusher))
        git(self.pusher, "checkout", "-q", "-B", "main")
        commit(self.pusher, "README.md", "start", "start")
        git(self.pusher, "push", "-q", "origin", "main")
        git(basis, "clone", "-q", str(self.origin), str(self.mini))
        git(self.mini, "checkout", "-q", "-b", "ticket/1-x")
        git(self.mini, "branch", "-q", "--set-upstream-to=origin/main")
        # Wie im echten Ticket-Ordner: Auftrag.md und Uebergabe.md stehen in info/exclude, nie im Commit.
        with open(self.mini / ".git" / "info" / "exclude", "a", encoding="utf-8") as fh:
            fh.write("/Auftrag.md\n/Uebergabe.md\n")
        (self.mini / "Auftrag.md").write_text(rolle_text, encoding="utf-8")

    def main_neu(self, datei="docs/x.md", inhalt="neu", n=1):
        for i in range(n):
            commit(self.pusher, datei if n == 1 else "%s.%d" % (datei, i), inhalt + str(i), "main %d" % i)
        git(self.pusher, "push", "-q", "origin", "main")

    def abrufen(self):
        git(self.mini, "fetch", "-q", "origin", "main")

    def head(self):
        return git(self.mini, "rev-parse", "HEAD")


@pytest.fixture(autouse=True)
def keine_sichtbare_landung(monkeypatch):
    """W17-1: Git-Antwort der Abnahme ist 'keine sichtbare Landung', unabhaengig von einem ks-bau-Klon."""
    monkeypatch.setattr(abnahme_sicht, "_juengste_sichtbare", lambda git, nr: None)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_NACHZUG_MERK_ORDNER", str(tmp_path / "merk"))
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    return Welt(tmp_path)


def lauf(args, daten, env_extra=None, sh=False, cwd=None):
    env = dict(os.environ)
    env.pop("KS_SELBSTLAUF_STILL", None)
    env.update(env_extra or {})
    befehl = [BASH, str(NACHZUG_SH)] if sh else [sys.executable, str(NACHZUG_PY)]
    p = subprocess.run(befehl + list(args), input=json.dumps(daten).encode("utf-8"), capture_output=True,
                       env=env, timeout=120, cwd=str(cwd or REPO), **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    return p


def zeile(p):
    text = p.stdout.decode("utf-8").strip()
    if not text:
        return None
    nutz = json.loads(text)
    assert "decision" not in nutz and "decision" not in nutz["hookSpecificOutput"]
    assert nutz["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    return nutz["hookSpecificOutput"]["additionalContext"]


# --- A12 -----------------------------------------------------------------------------------------------------

def test_gleicher_stand_keine_ausgabe(welt):
    assert nachzug.pruefe(str(welt.mini), "s1") is None          # erster Blick: nur merken
    assert nachzug.pruefe(str(welt.mini), "s1") is None
    commit(welt.mini, "a.txt", "eigen")                           # eigene Commits aendern nichts am Stand
    assert nachzug.pruefe(str(welt.mini), "s1") is None


def test_neuer_stand_genau_eine_zeile(welt):
    assert nachzug.pruefe(str(welt.mini), "s1") is None
    welt.main_neu()
    welt.abrufen()
    erste = nachzug.pruefe(str(welt.mini), "s1")
    assert erste and erste.startswith("1 Commits hinter main")
    assert nachzug.pruefe(str(welt.mini), "s1") is None           # derselbe Stand: nichts mehr
    assert nachzug.pruefe(str(welt.mini), "s2") is not None       # andere Sitzung hat eigenen Merk-Stand


def test_ohne_merken_keine_zeile(welt, tmp_path, monkeypatch):
    welt.main_neu()
    welt.abrufen()
    gesperrt = tmp_path / "gesperrt"
    gesperrt.write_text("datei, kein ordner", encoding="utf-8")   # makedirs scheitert
    monkeypatch.setenv("KS_NACHZUG_MERK_ORDNER", str(gesperrt / "unter"))
    assert nachzug.pruefe(str(welt.mini), "s1") is None


# --- A17 -----------------------------------------------------------------------------------------------------

def test_eigene_commits_aufforderung_und_hook_merged_nie(welt):
    nachzug.pruefe(str(welt.mini), "s1")
    commit(welt.mini, "eigen.txt", "e")
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    text = nachzug.pruefe(str(welt.mini), "s1")
    assert text.startswith("1 Commits hinter main, zieh nach, sobald kein Helfer läuft: `git merge origin/main`; "
                           "bei einem Konflikt melde ihn.")
    assert welt.head() == kopf                                    # lesen zieht nie
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": []})
    assert welt.head() == kopf                                    # eigene Commits: der Hook merged nie


def test_offene_aenderung_erst_committen_und_hook_merged_nie(welt):
    nachzug.pruefe(str(welt.mini), "s1")
    welt.main_neu()
    welt.abrufen()
    (welt.mini / "README.md").write_text("offen", encoding="utf-8")
    kopf = welt.head()
    text = nachzug.pruefe(str(welt.mini), "s1")
    assert text.startswith("1 Commits hinter main: erst committen, dann nachziehen mit `git merge origin/main`; "
                           "bei einem Konflikt melde ihn.")
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": []})
    assert welt.head() == kopf
    assert (welt.mini / "README.md").read_text(encoding="utf-8") == "offen"


# --- #5594 L2: Hinweis zu Zugbeginn --------------------------------------------------------------------------

def ticket_eingabe(welt, monkeypatch, capsys, **werte):
    (welt.mini / "Auftrag.md").write_text(ROLLE_TICKET, encoding="utf-8")
    return kontext(ereignis(welt, monkeypatch, capsys, **werte))


def test_stiller_hinweis_nur_fuer_ticket_rolle(welt, monkeypatch, capsys):
    assert "Du musst nichts tun" not in (kontext(ereignis(welt, monkeypatch, capsys)) or "")      # Planer
    assert "leere Antwort" not in (kontext(ereignis(welt, monkeypatch, capsys)) or "")
    hinweis = ticket_eingabe(welt, monkeypatch, capsys)
    assert hinweis.startswith("Marke zuerst.") and "ohne ein einziges Zeichen Text" in hinweis
    assert "Quittung" not in hinweis


@pytest.mark.parametrize("fall", ["agent_id", "stille-marke", "oc-unter", "maschine", "sdk-cli"])
def test_kein_stiller_hinweis_im_helferlauf(welt, monkeypatch, capsys, tmp_path, fall):
    werte = {"agent_id": {"agent_id": "a1"}, "oc-unter": {"oc_sitzung_art": "sub"},
             "maschine": {"agent_name": "ks-pruefer"}}.get(fall, {})
    if fall == "stille-marke":
        monkeypatch.setenv(nachzug.STILL_ENV, "1")
    if fall == "sdk-cli":
        pfad = tmp_path / "t.jsonl"
        pfad.write_text(json.dumps({"type": "user", "entrypoint": "sdk-cli"}) + "\n", encoding="utf-8")
        werte = {"transcript_path": str(pfad)}
    assert ticket_eingabe(welt, monkeypatch, capsys, **werte) is None


def test_rueckstand_und_hinweis_in_einer_ausgabe(welt, monkeypatch, capsys):
    import weck_weiche
    gemerkt = []
    monkeypatch.setattr(nachzug, "_ticket_nr", lambda ordner, cwd: "2678")
    monkeypatch.setattr(weck_weiche, "alt_chat", lambda cwd: False)
    monkeypatch.setattr(weck_weiche, "ausgabe", lambda nr: ("Abgelegt seit dem letzten Lesen: x", ["k1"]))
    monkeypatch.setattr(weck_weiche, "gelesen_markieren", lambda nr, ids: gemerkt.append(ids))
    text = ticket_eingabe(welt, monkeypatch, capsys)              # `kontext` liest genau ein JSON
    assert "Abgelegt seit dem letzten Lesen: x" in text and nachzug.STILLER_HINWEIS in text
    assert gemerkt == [["k1"]]


# --- A13 -----------------------------------------------------------------------------------------------------

# Achse GL-26b: Haken melden nur, Schreiben nur über --zug (früher: …zieht)
def test_eingabe_ohne_zustand_meldet_nur_stop_aendert_nur_zustand(welt):
    nachzug.pruefe(str(welt.mini), "s1")
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    p = lauf([], {"cwd": str(welt.mini), "session_id": "s1"})
    assert zeile(p) == nachzug.ZEILE_FREI % 1                    # ohne Zustand: nur die Handlungszeile
    assert welt.head() == kopf
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": []})
    assert welt.head() == kopf
    assert nachzug._ruhe_lesen("s1")[0] == "ruhig"  # GL26b: Stop aendert nur Zustand


@pytest.mark.parametrize("eingabe", [
    {"background_tasks": [{"type": "subagent", "status": "running"}]},   # Helfer laeuft
    {},                                                                 # Feld fehlt (z. B. Pi)
    {"background_tasks": None},
], ids=["helfer", "fehlt", "kein-liste"])
def test_stop_zieht_nicht_ohne_leere_liste(welt, eingabe):
    nachzug.pruefe(str(welt.mini), "s1")
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    lauf(["--stop"], dict(eingabe, cwd=str(welt.mini), session_id="s1"))
    assert welt.head() == kopf


def test_stop_agent_id_und_stille_marke_schweigen(welt):
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": [], "agent_id": "a1"})
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": []},
         env_extra={"KS_SELBSTLAUF_STILL": "1"})
    assert welt.head() == kopf
    p = lauf([], {"cwd": str(welt.mini), "session_id": "s1", "agent_id": "a1"})
    assert zeile(p) is None
    p = lauf([], {"cwd": str(welt.mini), "session_id": "s1"}, env_extra={"KS_SELBSTLAUF_STILL": "1"})
    assert zeile(p) is None


def test_ticket_sitzung_und_ohne_rolle_bleiben_unberuehrt(welt):
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    (welt.mini / "Auftrag.md").write_text(ROLLE_TICKET, encoding="utf-8")
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": []})
    assert welt.head() == kopf
    # #5594 L2: die Ticket-Sitzung bekommt nur den Hinweis zu Zugbeginn, keine Rueckstands-Zeile.
    assert zeile(lauf([], {"cwd": str(welt.mini), "session_id": "s1"})) == nachzug.STILLER_HINWEIS
    assert not (Path(os.environ["KS_NACHZUG_MERK_ORDNER"])).exists()   # kein Merken, kein Git-Weg
    (welt.mini / "Auftrag.md").write_text("## Erster Schritt\nx\n", encoding="utf-8")   # Rolle nicht eingetragen
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": []})
    assert welt.head() == kopf


def test_abruf_holt_nur_den_verweis(welt):
    welt.main_neu()
    kopf = welt.head()
    alt = git(welt.mini, "rev-parse", "origin/main")
    lauf(["--abruf"], {"cwd": str(welt.mini), "session_id": "s1"})
    assert git(welt.mini, "rev-parse", "origin/main") != alt
    assert welt.head() == kopf                                    # nur fetch, kein merge


def test_fehler_bleiben_stumm_exit0(tmp_path):
    p = lauf([], {"cwd": str(tmp_path / "gibt-es-nicht"), "session_id": "s1"})
    assert p.stdout.strip() == b""
    p = lauf(["--stop"], {"cwd": str(tmp_path), "session_id": "s1", "background_tasks": []})
    assert p.stdout.strip() == b""
    ordner = tmp_path / "ticket"                                   # #5594 L2: auch im Ticket-Ordner stumm, ohne Marke
    ordner.mkdir()
    (ordner / "Auftrag.md").write_text(ROLLE_TICKET, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "KS_SELBSTLAUF_STILL"}
    p = subprocess.run([sys.executable, str(NACHZUG_PY)], input=b"kein json", capture_output=True, cwd=str(ordner),
                       env=env, timeout=60)
    assert p.returncode == 0 and p.stdout.strip() == b""


@pytest.mark.skipif(not BASH, reason="bash fehlt")
def test_anlasser_sh_reicht_argumente_durch(welt):
    nachzug.pruefe(str(welt.mini), "s1")
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": []}, sh=True)
    assert welt.head() == kopf  # GL26b: auch der Shell-Anlasser zieht nie


def test_zug_handbefehl_ohne_helferpruefung(welt, monkeypatch):
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    p = subprocess.run([sys.executable, str(NACHZUG_PY), "--zug"], cwd=str(welt.mini), capture_output=True,
                       text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0 and "nachgezogen" in p.stdout
    assert welt.head() != kopf
    commit(welt.mini, "eigen.txt", "e")
    welt.main_neu("docs/y.md")
    welt.abrufen()
    kopf = welt.head()
    p = subprocess.run([sys.executable, str(NACHZUG_PY), "--zug"], cwd=str(welt.mini), capture_output=True,
                       text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0 and "eigene Commits" in p.stdout
    assert welt.head() == kopf


# --- Beispiele 7, 8, 9 -----------------------------------------------------------------------------------------

def test_beispiel_7_mini_zieht_nach_und_meldet_einmal_zwei_dateien(welt):
    p = lauf([], {"cwd": str(welt.mini), "session_id": "s1"})        # erste Eingabe: Ausgangsstand merken
    assert zeile(p) is None
    commit(welt.pusher, "AGENTS.md", "neu", "agents")
    commit(welt.pusher, "scripts/hooks/x.py", "neu", "hook")
    git(welt.pusher, "push", "-q", "origin", "main")
    welt.abrufen()                                                 # Abruf der Eingabe ist fertig
    kopf = welt.head()
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": []})
    text = zeile(lauf([], {"cwd": str(welt.mini), "session_id": "s1"}))
    assert text.startswith(nachzug.ZEILE_FREI % 2)
    assert welt.head() == kopf
    aus = lauf(["--zug"], {}, cwd=welt.mini).stdout.decode("utf-8")
    assert aus.startswith("Ordner nachgezogen")
    assert "AGENTS.md" in aus and "scripts/hooks/x.py" in aus
    assert git(welt.mini, "rev-parse", "HEAD") == git(welt.mini, "rev-parse", "origin/main")
    assert "AGENTS.md" in text and "scripts/hooks/x.py" in text
    assert "Diese Sitzung kennt sie noch nicht; bei Regeln und Kern die Datei lesen." in text
    assert zeile(lauf([], {"cwd": str(welt.mini), "session_id": "s1"})) is None   # nur einmal


def test_beispiel_8_sieben_commits_einmal_dann_stille(welt):
    nachzug.pruefe(str(welt.mini), "s1")
    commit(welt.mini, "eigen.txt", "e")
    welt.main_neu("docs/m", n=7)
    welt.abrufen()
    erste = zeile(lauf([], {"cwd": str(welt.mini), "session_id": "s1"}))
    assert erste.startswith("7 Commits hinter main, zieh nach, sobald kein Helfer läuft: `git merge origin/main`")
    assert zeile(lauf([], {"cwd": str(welt.mini), "session_id": "s1"})) is None
    assert zeile(lauf([], {"cwd": str(welt.mini), "session_id": "s1"})) is None
    git(welt.mini, "merge", "-q", "--no-edit", "origin/main")       # die Sitzung zieht im selben Zug nach
    zieh = zeile(lauf([], {"cwd": str(welt.mini), "session_id": "s1"}))
    assert zieh is None                                            # der Stand ist schon gemeldet
    welt.main_neu("docs/n.md")                                      # naechster main-Stand: naechste Zeile
    welt.abrufen()
    assert zeile(lauf([], {"cwd": str(welt.mini), "session_id": "s1"})).startswith("1 Commits hinter main")


# Achse GL-26b: Haken melden nur, Schreiben nur über --zug (früher: …zieht)
def test_beispiel_9_helfer_laeuft_zug_ende_meldet_nur(welt):
    nachzug.pruefe(str(welt.mini), "s1")
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    helfer = [{"type": "subagent", "status": "running"}]
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": helfer})
    assert welt.head() == kopf                                     # Helfer laeuft: nichts zieht nach
    lauf(["--stop"], {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": []})
    assert welt.head() == kopf                                     # GL26b: Stop schreibt nie den Baum
    assert nachzug._ruhe_lesen("s1")[0] == "ruhig"


# --- Dateiliste ----------------------------------------------------------------------------------------------

def test_dateiliste_zehn_namen_dann_weitere(welt):
    nachzug.pruefe(str(welt.mini), "s1")
    for i in range(13):
        commit(welt.pusher, "scripts/f%02d.py" % i, "x", "f")
    commit(welt.pusher, "tests/nicht_gelistet.py", "x", "t")
    git(welt.pusher, "push", "-q", "origin", "main")
    welt.abrufen()
    text = nachzug.pruefe(str(welt.mini), "s1")
    assert "scripts/f09.py" in text and "scripts/f10.py" not in text
    assert "+3 weitere" in text
    assert "nicht_gelistet" not in text


# --- Audit E8 Runde 1 -------------------------------------------------------------------------------------------

@pytest.mark.skipif(not BASH, reason="bash fehlt")
def test_ticket_sitzung_zahlt_kein_git_ueber_den_anlasser(welt, tmp_path):
    (welt.mini / "Auftrag.md").write_text(ROLLE_TICKET, encoding="utf-8")
    spur = tmp_path / "git_spur.txt"
    for args in ([], ["--abruf"], ["--stop"]):
        lauf(args, {"cwd": str(welt.mini), "session_id": "s1", "background_tasks": []},
             env_extra={"GIT_TRACE": str(spur)}, sh=True)
    assert not spur.exists() or spur.read_text(encoding="utf-8", errors="replace").strip() == ""
    # Stumm-Marke: ebenfalls kein Git, auch bei Rolle Mini
    (welt.mini / "Auftrag.md").write_text(ROLLE_MINI, encoding="utf-8")
    lauf([], {"cwd": str(welt.mini), "session_id": "s1"}, env_extra={"GIT_TRACE": str(spur), "KS_SELBSTLAUF_STILL": "1"},
         sh=True)
    assert not spur.exists() or spur.read_text(encoding="utf-8", errors="replace").strip() == ""


def test_git_fehler_wird_nicht_gemerkt_naechster_aufruf_versucht_neu(welt, monkeypatch):
    nachzug.pruefe(str(welt.mini), "s1")
    welt.main_neu()
    welt.abrufen()
    echt = nachzug._vor_hinter
    monkeypatch.setattr(nachzug, "_vor_hinter", lambda cwd: None)    # rev-list scheitert
    assert nachzug.pruefe(str(welt.mini), "s1") is None
    monkeypatch.setattr(nachzug, "_vor_hinter", echt)
    text = nachzug.pruefe(str(welt.mini), "s1")
    assert text == nachzug.ZEILE_FREI % 1
    assert nachzug.pruefe(str(welt.mini), "s1") is None


def test_zug_ohne_rolle_nennt_unzustaendig(welt):
    (welt.mini / "Auftrag.md").write_text(ROLLE_TICKET, encoding="utf-8")
    p = subprocess.run([sys.executable, str(NACHZUG_PY), "--zug"], cwd=str(welt.mini), capture_output=True,
                       text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0 and "nicht zuständig (Rolle ticket)" in p.stdout


# --- SYS-ANGEBOT-01 E3: Angebote beim Mini (in-process, lage gefaelscht) --------------------------------------
# E7.11d (#2678): Der Desktop-Weckruf ist als Anlass abgehaengt; Anlass ist die Orca-Kopfzeile (`ORCA_POST`,
# E7.10c). Die Faelle unten pruefen weiterhin Angebots-Zeile, Spur, Merken und Abbruch-Meldung.


@pytest.fixture
def angebote_welt(welt, tmp_path, monkeypatch):
    import ticket_sitzung
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "rt"))
    aufrufe = []

    def lage_text(nr, angebote=False, nachmerken=None, spur=None):
        aufrufe.append((nr, angebote))
        return aufrufe_antwort["wert"]

    aufrufe_antwort = {"wert": ("Angebot fällig (schließen): #11", None)}
    monkeypatch.setattr(ticket_sitzung, "_lage_text", lage_text)
    monkeypatch.setattr(ticket_sitzung, "_ticket_nr_aus_ordner", lambda cwd: "1851")
    welt.aufrufe, welt.antwort, welt.log = aufrufe, aufrufe_antwort, tmp_path / "rt" / "angebote_lauf.log"
    return welt


def melden(welt, prompt, capsys):
    nachzug._lesen_und_melden({"cwd": str(welt.mini), "session_id": "s1", "prompt": prompt})
    text = capsys.readouterr().out.strip()
    return json.loads(text)["hookSpecificOutput"]["additionalContext"] if text else None


def test_e3_orca_post_haengt_angebote_als_additional_context_an_und_loggt(angebote_welt, capsys):
    ctx = melden(angebote_welt, ORCA_POST, capsys)
    assert ctx == "Angebot fällig (schließen): #11"
    assert angebote_welt.aufrufe == [("1851", True)]
    zeilen = angebote_welt.log.read_text(encoding="utf-8").strip().splitlines()
    assert len(zeilen) == 3 and zeilen[0].endswith(" · Start")
    assert zeilen[1].endswith(" · Schritt: Hook-Ausgabe")
    assert zeilen[2].count(" · ") == 2 and "Ticket #1851" in zeilen[2] and zeilen[2].endswith("nicht leer")


def test_e3_beispiel5_hans_eigene_eingabe_loest_nichts_aus(angebote_welt, capsys):
    for eingabe in ("lage", "bitte <side-sessions-event> erklären", "  <side-sessions-event> eingerückt"):
        assert melden(angebote_welt, eingabe, capsys) is None
    assert angebote_welt.aufrufe == [] and not angebote_welt.log.exists()


def test_e3_nur_rolle_mini(welt, tmp_path, monkeypatch, capsys):
    import ticket_sitzung
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "rt"))
    aufrufe = []
    monkeypatch.setattr(ticket_sitzung, "_lage_text", lambda nr, angebote=False, nachmerken=None, spur=None: aufrufe.append(nr) or ("x", None))
    (welt.mini / "Auftrag.md").write_text(ROLLE_TICKET, encoding="utf-8")
    nachzug._lesen_und_melden({"cwd": str(welt.mini), "session_id": "s1", "prompt": ORCA_POST})
    # #5594 L2: keine Angebote; die Ausgabe ist allein der Hinweis zu Zugbeginn.
    assert kontext(capsys.readouterr().out.strip()) == nachzug.STILLER_HINWEIS and aufrufe == []


def test_e3_nichts_faellig_schweigt_und_loggt_leer(angebote_welt, capsys):
    angebote_welt.antwort["wert"] = ("", None)
    assert melden(angebote_welt, ORCA_POST, capsys) is None
    assert angebote_welt.log.read_text(encoding="utf-8").strip().endswith("leer")
    assert len(angebote_welt.log.read_text(encoding="utf-8").strip().splitlines()) == 2


def test_e3_lage_fehler_wird_laut_als_kontextzeile_gemeldet(angebote_welt, capsys):
    angebote_welt.antwort["wert"] = (None, "ABBRUCH: gh weg")
    ctx = melden(angebote_welt, ORCA_POST, capsys)
    assert ctx == "Angebote: nicht gelesen (ABBRUCH: gh weg)"
    assert angebote_welt.log.read_text(encoding="utf-8").strip().endswith("Fehler")


def test_e3_keine_ticketnummer_wird_laut_gemeldet(angebote_welt, monkeypatch, capsys):
    import ticket_sitzung
    monkeypatch.setattr(ticket_sitzung, "_ticket_nr_aus_ordner", lambda cwd: None)
    ctx = melden(angebote_welt, ORCA_POST, capsys)
    assert ctx.startswith("Angebote: nicht gelesen (keine Ticket-Nummer") and angebote_welt.aufrufe == []
    assert angebote_welt.log.read_text(encoding="utf-8").strip().endswith("Fehler")   # auch dann eine Log-Zeile


def test_e3_angebote_stehen_neben_der_nachzug_zeile(angebote_welt, capsys):
    angebote_welt.main_neu()
    angebote_welt.abrufen()
    ctx = melden(angebote_welt, ORCA_POST, capsys)
    erste, zweite = ctx.split("\n")
    assert "Commits hinter main" in erste and zweite == "Angebot fällig (schließen): #11"


def test_e3_merken_erst_nach_erfolgreicher_ausgabe(angebote_welt, monkeypatch, capsys):
    import ticket_sitzung
    gemerkt = []

    def lage_text(nr, angebote=False, nachmerken=None, spur=None):
        nachmerken.append(lambda: gemerkt.append(nr))
        return "Angebot fällig (schließen): #11", None

    monkeypatch.setattr(ticket_sitzung, "_lage_text", lage_text)
    ereignisse = []
    echt = nachzug._ausgabe_hook
    monkeypatch.setattr(nachzug, "_ausgabe_hook", lambda t: ereignisse.append(("ausgabe", list(gemerkt))) or echt(t))
    melden(angebote_welt, ORCA_POST, capsys)
    assert ereignisse == [("ausgabe", [])] and gemerkt == ["1851"]            # gemerkt erst nach der Ausgabe
    gemerkt.clear()

    def kaputt(text):
        raise OSError("stdout weg")

    monkeypatch.setattr(nachzug, "_ausgabe_hook", kaputt)
    with pytest.raises(OSError):
        nachzug._lesen_und_melden({"cwd": str(angebote_welt.mini), "session_id": "s1", "prompt": ORCA_POST})
    assert gemerkt == []                                                      # Ausgabe gescheitert: nicht gemerkt
    assert angebote_welt.log.read_text(encoding="utf-8").splitlines()[-1].endswith("Schritt: Hook-Ausgabe")
    assert "letzter Schritt Hook-Ausgabe um " in nachzug._abbruch_meldung("1851")


def test_e3_merken_erst_nach_flush_der_ausgabe(angebote_welt, monkeypatch, capsys):
    import ticket_sitzung
    ereignisse = []

    def lage_text(nr, angebote=False, nachmerken=None, spur=None):
        nachmerken.append(lambda: ereignisse.append("merken"))
        return "Angebot fällig (schließen): #11", None

    class Ausgabe:
        def write(self, t):
            ereignisse.append("write")
            return len(t)

        def flush(self):
            ereignisse.append("flush")

    monkeypatch.setattr(ticket_sitzung, "_lage_text", lage_text)
    monkeypatch.setattr(nachzug.sys, "stdout", Ausgabe())
    nachzug._lesen_und_melden({"cwd": str(angebote_welt.mini), "session_id": "s1", "prompt": ORCA_POST})
    assert ereignisse[-2:] == ["flush", "merken"] and "write" in ereignisse[:-2]


def test_e3_scheitert_flush_wird_nicht_gemerkt(angebote_welt, monkeypatch):
    import ticket_sitzung
    gemerkt = []

    def lage_text(nr, angebote=False, nachmerken=None, spur=None):
        nachmerken.append(lambda: gemerkt.append(nr))
        return "Angebot fällig (schließen): #11", None

    class Ausgabe:
        def write(self, t):
            return len(t)

        def flush(self):
            raise OSError("pipe zu")

    monkeypatch.setattr(ticket_sitzung, "_lage_text", lage_text)
    monkeypatch.setattr(nachzug.sys, "stdout", Ausgabe())
    with pytest.raises(OSError):
        nachzug._lesen_und_melden({"cwd": str(angebote_welt.mini), "session_id": "s1", "prompt": ORCA_POST})
    assert gemerkt == []
    assert angebote_welt.log.read_text(encoding="utf-8").splitlines()[-1].endswith("Schritt: Hook-Ausgabe")
    assert "letzter Schritt Hook-Ausgabe um " in nachzug._abbruch_meldung("1851")


# --- SYS-ANGEBOT-02 E2: Start-/End-Spur und Abbruch-Meldung ----------------------------------------------------

def test_e2_start_zeile_steht_vor_dem_lage_aufruf(angebote_welt, monkeypatch, capsys):
    import ticket_sitzung
    gesehen = []

    def lage_text(nr, angebote=False, nachmerken=None, spur=None):
        gesehen.append(angebote_welt.log.read_text(encoding="utf-8").strip().splitlines())
        return "", None

    monkeypatch.setattr(ticket_sitzung, "_lage_text", lage_text)
    melden(angebote_welt, ORCA_POST, capsys)
    assert len(gesehen[0]) == 1 and gesehen[0][0].endswith("Ticket #1851 · Start")


def _log_vorbelegen(welt, *zeilen):
    welt.log.parent.mkdir(parents=True, exist_ok=True)
    welt.log.write_text("".join(z + "\n" for z in zeilen), encoding="utf-8")


def test_e2_log_endet_auf_start_meldet_abbruch(angebote_welt, capsys):
    _log_vorbelegen(angebote_welt, "2026-11-13T10:00:00+01:00 · Ticket #1851 · Start")
    ctx = melden(angebote_welt, ORCA_POST, capsys)
    assert "letzter Angebots-Lauf abgebrochen (Start 2026-11-13T10:00:00+01:00, kein Ende)" in ctx


def test_e2_log_endet_auf_ende_keine_meldung(angebote_welt, capsys):
    _log_vorbelegen(angebote_welt, "2026-11-13T10:00:00+01:00 · Ticket #1851 · Start",
                    "2026-11-13T10:00:05+01:00 · Ticket #1851 · leer")
    assert "abgebrochen" not in (melden(angebote_welt, ORCA_POST, capsys) or "")


def test_e2_start_eines_anderen_tickets_keine_meldung(angebote_welt, capsys):
    _log_vorbelegen(angebote_welt, "2026-11-13T10:00:00+01:00 · Ticket #999 · Start")
    assert "abgebrochen" not in (melden(angebote_welt, ORCA_POST, capsys) or "")


# --- SYS-ANGEBOT-SPUR-01: echter Angebots-Pfad, nur gh und Ablage umgelenkt -------------------------------

@pytest.fixture
def spur_welt(tmp_path, monkeypatch):
    import ticket_sitzung as ts
    from test_ticket_sitzung import LageGh, _pr_antwort
    pr_welt = LageGh(prs=[{"number": 22, "state": "MERGED", "headRefName": "ticket/11-kind"}])
    rt = tmp_path / "rt"
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(rt))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path / "wt"))
    monkeypatch.setenv("KS_ANGEBOTE_GEGENPROBE_LOG", str(rt / "gegenprobe.log"))
    # Pfad-Systemgrenze: keine Abhaengigkeit vom echten Ticket-Dach des Rechners.
    monkeypatch.setattr(ts, "_ticket_nr_aus_ordner", lambda cwd: "1851")
    log = rt / nachzug.ANGEBOTE_LOG
    netz_schritte = []

    def gh(*args):
        if args[:2] == ("issue", "list"):
            erwartet = "Issues abrufen (alle)"
            antwort = [
                {"number": 1851, "title": "Eltern", "state": "OPEN", "labels": [], "parent": None},
                {"number": 11, "title": "Kind", "state": "OPEN", "labels": [], "parent": {"number": 1851}},
            ]
        elif args[:2] == ("api", "graphql"):
            erwartet = "PRs abrufen (offene Tickets)"
            antwort = _pr_antwort(pr_welt, args)
        elif args[:2] == ("repo", "view"):
            erwartet = "PRs abrufen (offene Tickets)"
            antwort = {"nameWithOwner": "test/repo"}
        else:
            assert args[:3] == ("issue", "view", "11")
            erwartet = "Gegenprobe: Issue abrufen #11"
            # Echte gh-Antwort traegt number; seit W-FD-6 Runde 5 geprueft.
            antwort = {"number": 11, "title": "Kind", "state": "OPEN", "labels": [], "body": "",
                       "comments": [{"body": "## Stand 2026-11-13\nFertig: Test gruen.\nWartet auf Hans: Nichts\n"}]}
        if log.exists():
            netz_schritte.append(log.read_text(encoding="utf-8").splitlines()[-1].endswith("Schritt: " + erwartet))
        return json.dumps(antwort)

    monkeypatch.setattr(ts, "_gh", gh)
    # W20: Orca-/Git-Systemgrenze ersetzen: hier wird die Lauf-Spur, nicht der Rechner geprueft.
    # Wie tests/test_ticket_sitzung.py:52; ANGEBOT_WORKTREE_ZEIT bleibt unveraendert.
    import orca_ticket
    monkeypatch.setattr(orca_ticket, "worktrees", lambda naht, zeit=None, lesend=False: [])
    monkeypatch.setattr(orca_ticket, "arbeitende_sitzungen", lambda naht, ordner, zeit=None: [])
    return ts, log, netz_schritte


@pytest.mark.parametrize("aufgeschoben", [False, True])
def test_spur_normaler_lauf_start_schritte_ende(spur_welt, aufgeschoben):
    ts, log, netz_schritte = spur_welt
    nachmerken = [] if aufgeschoben else None
    text = nachzug.angebote_zeile("ticket-pfad", nachmerken=nachmerken)
    assert text == "Angebot fällig (schließen): #11"
    zeilen = log.read_text(encoding="utf-8").splitlines()
    ergebnisse = [z.split(" · ")[2] for z in zeilen]
    schritte = [
        "Issues abrufen (alle)", "PRs abrufen (offene Tickets)", "Worktree-Basis aufloesen",
        "Worktree pruefen #1851", "Worktree pruefen #11", "Gegenprobe: Issue abrufen #11",
        "Gegenprobe protokollieren #11", "Merk-Pfad bestimmen", "Merk-Datei lesen",
    ]
    if aufgeschoben:
        schritte += ["Merken nach Ausgabe vormerken", "Angebote ausgeben"]
    else:
        schritte += ["Angebote ausgeben", "Ausgabe leeren", "Angebote merken"]
    assert ergebnisse == ["Start", *("Schritt: " + s for s in schritte), "nicht leer"]
    assert netz_schritte == [True] * 6  # issue list, repo view, drei GraphQL-Aufrufe, Gegenprobe
    for z in zeilen:
        zeit, ticket, _ = z.split(" · ")
        assert nachzug.datetime.datetime.fromisoformat(zeit).tzinfo is not None
        assert ticket == "Ticket #1851"
    if aufgeschoben:
        assert not ts._angebote_merk_pfad("1851").exists()
        nachmerken[0]()
        # Default-Schnittstelle: direkte Aufrufer behalten den Abschluss in angebote_zeile.
        assert log.read_text(encoding="utf-8").splitlines() == zeilen
    assert nachzug._abbruch_meldung("1851") is None


def test_spur_hook_ende_erst_nach_ausgabe_und_merken(welt, spur_welt, monkeypatch, capsys):
    ts, log, _ = spur_welt
    ausgeben = nachzug._ausgabe_hook

    def ausgabe(text):
        assert log.read_text(encoding="utf-8").splitlines()[-1].endswith("Schritt: Hook-Ausgabe")
        assert not ts._angebote_merk_pfad("1851").exists()
        ausgeben(text)

    monkeypatch.setattr(nachzug, "_ausgabe_hook", ausgabe)
    assert melden(welt, ORCA_POST, capsys) == "Angebot fällig (schließen): #11"
    ergebnisse = [z.split(" · ")[2] for z in log.read_text(encoding="utf-8").splitlines()]
    assert ergebnisse[0] == "Start"
    assert ergebnisse[1] == "Schritt: Issues abrufen (alle)"
    assert ergebnisse[-3:] == ["Schritt: Hook-Ausgabe", "Schritt: Merken", "nicht leer"]
    assert ts._angebote_merk_pfad("1851").exists()
    assert nachzug._abbruch_meldung("1851") is None


def test_spur_hook_merk_ausnahme_bleibt_unveraendert_ohne_ende(welt, spur_welt, monkeypatch, capsys):
    ts, log, _ = spur_welt
    fehler = RuntimeError("Merk-Schreiben unterbrochen")

    def merken(pfad, fingerabdruck):
        assert log.read_text(encoding="utf-8").splitlines()[-1].endswith("Schritt: Merken")
        raise fehler

    # Schreib-Systemgrenze ersetzt, echter Hook und aufgeschobene Merk-Schleife bleiben aktiv.
    monkeypatch.setattr(ts, "_angebote_merken", merken)
    with pytest.raises(RuntimeError) as exc:
        nachzug._lesen_und_melden({"cwd": str(welt.mini), "session_id": "s1", "prompt": ORCA_POST})
    assert exc.value is fehler
    assert json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"] == "Angebot fällig (schließen): #11"
    assert log.read_text(encoding="utf-8").splitlines()[-1].endswith("Schritt: Merken")
    assert "letzter Schritt Merken um " in nachzug._abbruch_meldung("1851")
    assert not ts._angebote_merk_pfad("1851").exists()


@pytest.mark.parametrize("kaputt", ["Schritt: Hook-Ausgabe", "Schritt: Merken", "nicht leer"])
def test_spur_hook_logfehler_bleiben_laut_ohne_zweite_json_ausgabe(welt, spur_welt, monkeypatch, capsys, kaputt):
    ts, _, _ = spur_welt
    loggen = nachzug._angebote_log
    warnung = "Angebote: Lauf-Log nicht geschrieben (Platte voll)"

    def log(nr, ergebnis):
        return warnung if ergebnis == kaputt else loggen(nr, ergebnis)

    monkeypatch.setattr(nachzug, "_angebote_log", log)
    nachzug._lesen_und_melden({"cwd": str(welt.mini), "session_id": "s1", "prompt": ORCA_POST})
    ausgabe = capsys.readouterr()
    text = json.loads(ausgabe.out)["hookSpecificOutput"]["additionalContext"]
    assert "Angebot fällig (schließen): #11" in text.splitlines()
    assert (text + ausgabe.err).count(warnung) == 1
    assert ts._angebote_merk_pfad("1851").exists()


@pytest.mark.parametrize("ende", ["leer", "nicht leer", "Fehler"])
def test_spur_endzeile_nach_schritt_ist_kein_abbruch(tmp_path, monkeypatch, ende):
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path))
    (tmp_path / nachzug.ANGEBOTE_LOG).write_text(
        "2026-11-13T10:00:00+01:00 · Ticket #1851 · Start\n"
        "2026-11-13T10:00:03+01:00 · Ticket #1851 · Schritt: PRs abrufen (offene Tickets)\n"
        "2026-11-13T10:00:05+01:00 · Ticket #1851 · " + ende + "\n", encoding="utf-8")
    assert nachzug._abbruch_meldung("1851") is None


def test_spur_abbruch_nennt_zugehoerigen_start_und_letzten_schritt(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path))
    (tmp_path / nachzug.ANGEBOTE_LOG).write_text(
        "2026-11-13T09:00:00+01:00 · Ticket #1851 · Start\n"
        "2026-11-13T09:00:05+01:00 · Ticket #1851 · leer\n"
        "2026-11-13T10:00:00+01:00 · Ticket #1851 · Start\n"
        "2026-11-13T10:00:01+01:00 · Ticket #1851 · Schritt: Issues abrufen (alle)\n"
        "2026-11-13T10:00:03+01:00 · Ticket #1851 · Schritt: PRs abrufen (offene Tickets)\n"
        "2026-11-13T10:00:04+01:00 · Ticket #999 · Start\n", encoding="utf-8")
    assert nachzug._abbruch_meldung("1851") == (
        "Angebote: letzter Angebots-Lauf abgebrochen (Start 2026-11-13T10:00:00+01:00, "
        "letzter Schritt PRs abrufen (offene Tickets) um 2026-11-13T10:00:03+01:00, kein Ende)")


def test_spur_unterbrochener_abruf_hinterlaesst_letzten_schritt(spur_welt, monkeypatch):
    ts, log, _ = spur_welt
    gh_echt = ts._gh

    def gh(*args):
        if args[:2] == ("api", "graphql"):
            raise KeyboardInterrupt("Prozess-Abbruch")
        return gh_echt(*args)

    monkeypatch.setattr(ts, "_gh", gh)
    with pytest.raises(KeyboardInterrupt):
        nachzug.angebote_zeile("ticket-pfad")
    assert log.read_text(encoding="utf-8").splitlines()[-1].endswith("Schritt: PRs abrufen (offene Tickets)")
    assert "letzter Schritt PRs abrufen (offene Tickets) um " in nachzug._abbruch_meldung("1851")


@pytest.mark.parametrize("wirft", [False, True])
def test_spur_schreibfehler_einmal_laut_lauf_geht_weiter(spur_welt, monkeypatch, wirft):
    _, log, _ = spur_welt
    log_echt = nachzug._angebote_log
    versuche = []

    def loggen(nr, ergebnis):
        # Datei-Systemgrenze: nur Zwischen-Zeilen scheitern, Start und Ende bleiben schreibbar.
        if ergebnis.startswith("Schritt: "):
            versuche.append(ergebnis)
            if wirft:
                raise OSError("Platte voll")
            return "Angebote: Lauf-Log nicht geschrieben (Platte voll)"
        return log_echt(nr, ergebnis)

    monkeypatch.setattr(nachzug, "_angebote_log", loggen)
    text = nachzug.angebote_zeile("ticket-pfad")
    assert text.splitlines() == ["Angebote: Lauf-Log nicht geschrieben (Platte voll)",
                                 "Angebot fällig (schließen): #11"]
    assert len(versuche) > 1
    assert log.read_text(encoding="utf-8").splitlines()[-1].endswith(" · nicht leer")


def test_spur_ohne_callback_gleiche_ausgabe(spur_welt, monkeypatch, tmp_path, capsys):
    import argparse
    ts, _, _ = spur_welt
    assert ts.cmd_lage(argparse.Namespace(nr="1851", angebote=True)) == 0
    erwartet = capsys.readouterr()
    # Frischer Merk-Ort: dieselben Eingangsdaten, noch kein Angebot zugestellt.
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "vergleich"))
    schritte = []
    assert ts.cmd_lage(argparse.Namespace(nr="1851", angebote=True, spur=schritte.append)) == 0
    ausgabe = capsys.readouterr()
    assert ausgabe.out.encode("utf-8") == erwartet.out.encode("utf-8")
    assert ausgabe.err == erwartet.err == ""
    assert schritte


# --- SYS-NACHZUG-02 B7 T1-T28; echte lokale Git-Welt, Uhr statt Wartezeiten ------------------------------

@pytest.fixture
def uhr(monkeypatch):
    jetzt = [2000000000.0]  # selbst gesetzte Epoche, keine Maschinenzeit im Assert (H3)
    monkeypatch.setattr(nachzug.time, "time", lambda: jetzt[0])
    return jetzt


def ereignis(welt, monkeypatch, capsys, schalter=None, **werte):
    daten = dict(cwd=str(welt.mini), session_id="s1", **werte)
    with monkeypatch.context() as m:
        m.setattr(nachzug, "_eingabe_lesen", lambda: daten)
        assert nachzug.main([schalter] if schalter else []) == 0
    aus = capsys.readouterr()
    assert aus.err == ""
    return aus.out.strip()


def kontext(roh):
    if not roh:
        return None
    daten = json.loads(roh)
    assert "decision" not in daten
    assert daten["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    return daten["hookSpecificOutput"]["additionalContext"]


def ruhe_setzen(welt, monkeypatch, capsys, aufgaben=None):
    assert ereignis(welt, monkeypatch, capsys, "--stop", background_tasks=[] if aufgaben is None else aufgaben) == ""


def marke(welt, alter=0):
    pfad = Path(nachzug._abruf_pfad(str(welt.mini)))
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("ok", encoding="utf-8")
    zeit = nachzug.time.time() - alter
    os.utime(pfad, (zeit, zeit))
    return pfad


def zustand_alt(zustand, alter):
    pfad = Path(nachzug._ruhe_pfad(nachzug.merk_ordner(), "s1"))
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps({"zustand": zustand, "zeit": nachzug.time.time() - alter}), encoding="utf-8")


def test_t01_ruhige_eingabe_holt_und_zieht(welt, monkeypatch, capsys):
    ruhe_setzen(welt, monkeypatch, capsys)
    welt.main_neu("scripts/neu.py")
    text = kontext(ereignis(welt, monkeypatch, capsys))
    assert text.startswith(nachzug.ZEILE_FREI % 1) and "scripts/neu.py" in text
    assert nachzug.SATZ_DATEIEN in text
    assert git(welt.mini, "rev-list", "--left-right", "--count", "HEAD...origin/main").split() == ["0", "1"]
    assert nachzug._ruhe_lesen("s1")[0] == "zug"
    assert Path(nachzug._abruf_pfad(str(welt.mini))).is_file()


@pytest.mark.parametrize("unversioniert", [False, True], ids=["sauber", "mit-unversioniert"])
def test_t02_eigene_commits_ziehen_nicht(welt, monkeypatch, capsys, unversioniert):
    ruhe_setzen(welt, monkeypatch, capsys)
    commit(welt.mini, "eigen", "e")
    if unversioniert:
        (welt.mini / "unversioniert.txt").write_text("lokal", encoding="utf-8")
    welt.main_neu()
    kopf = welt.head()
    assert kontext(ereignis(welt, monkeypatch, capsys)) == nachzug.ZEILE_EIGENE_COMMITS % 1
    assert welt.head() == kopf


# Soll geaendert: unversionierte Dateien sperren seit W2 nicht mehr, Befund Chef #867, Ticket #2406.
@pytest.mark.parametrize("datei", ["README.md"])
def test_t03_offene_datei_unberuehrt(welt, monkeypatch, capsys, datei):
    ruhe_setzen(welt, monkeypatch, capsys)
    welt.main_neu()
    (welt.mini / datei).write_text("offen", encoding="utf-8")
    kopf = welt.head()
    assert kontext(ereignis(welt, monkeypatch, capsys)).startswith(nachzug.ZEILE_OFFEN % 1)
    assert welt.head() == kopf and (welt.mini / datei).read_text(encoding="utf-8") == "offen"


# Achse GL-26b: Haken melden nur, Schreiben nur über --zug (früher: …zieht)
def test_t03b_unversionierte_datei_ohne_kollision_meldet_nur(welt, monkeypatch, capsys):
    ruhe_setzen(welt, monkeypatch, capsys)
    welt.main_neu("scripts/neu.py")
    lokal = welt.mini / "docs" / "entwurf" / "lokal.md"
    lokal.parent.mkdir(parents=True)
    lokal.write_text("lokal", encoding="utf-8")
    text = kontext(ereignis(welt, monkeypatch, capsys))
    assert text.startswith(nachzug.ZEILE_FREI % 1)
    assert git(welt.mini, "rev-list", "--left-right", "--count", "HEAD...origin/main").split() == ["0", "1"]
    assert lokal.read_text(encoding="utf-8") == "lokal"


def test_t03c_unversionierte_datei_kollidiert_head_und_datei_bleiben(welt, monkeypatch, capsys):
    ruhe_setzen(welt, monkeypatch, capsys)
    welt.main_neu(datei="kollision.txt")
    lokal = welt.mini / "kollision.txt"
    lokal.write_text("lokal", encoding="utf-8")
    kopf = welt.head()
    assert kontext(ereignis(welt, monkeypatch, capsys)) == nachzug.ZEILE_FREI % 1
    assert welt.head() == kopf and lokal.read_text(encoding="utf-8") == "lokal"
    assert git(welt.mini, "status", "--porcelain", "--", "kollision.txt") == "?? kollision.txt"


def test_t04_helfer_keine_eingabe_zug(welt, monkeypatch, capsys):
    ruhe_setzen(welt, monkeypatch, capsys, [{"type": "subagent"}])
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    assert kontext(ereignis(welt, monkeypatch, capsys)) == nachzug.ZEILE_FREI % 1
    assert welt.head() == kopf and nachzug._ruhe_lesen("s1")[0] == "helfer"


def test_t05_zustand_fehlt(welt, monkeypatch, capsys):
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    assert kontext(ereignis(welt, monkeypatch, capsys)) == nachzug.ZEILE_FREI % 1
    z, zeit = nachzug._ruhe_lesen("s1")
    assert z == "zug" and isinstance(zeit, (float, int))
    assert welt.head() == kopf


def test_t06_eingabe_mitten_im_zug(welt, monkeypatch, capsys):
    ruhe_setzen(welt, monkeypatch, capsys)
    welt.main_neu("scripts/a.py")
    assert kontext(ereignis(welt, monkeypatch, capsys)).startswith(nachzug.ZEILE_FREI % 1)
    welt.main_neu("scripts/b.py")
    welt.abrufen()
    kopf = welt.head()
    # GL26b: der erste Commit bleibt ebenfalls hinter HEAD, nur die Dateiliste ist inkrementell.
    assert kontext(ereignis(welt, monkeypatch, capsys)) == nachzug.ZEILE_FREI % 2 + nachzug._dateizeile(["scripts/b.py"])
    assert welt.head() == kopf


@pytest.mark.parametrize("form", ["agy", "claude", "codex"])
def test_t07_fetch_fehler_nutzt_bekannten_stand(welt, monkeypatch, capsys, form):
    ruhe_setzen(welt, monkeypatch, capsys)
    welt.main_neu("scripts/a.py")
    welt.abrufen()
    bekannt = git(welt.mini, "rev-parse", "origin/main")
    welt.main_neu("scripts/b.py")
    git(welt.mini, "remote", "set-url", "origin", str(welt.mini / "nicht-vorhanden.git"))
    kopf = welt.head()
    extra = {} if form == "agy" else {"hook_event_name": "UserPromptSubmit"}
    assert kontext(ereignis(welt, monkeypatch, capsys, **extra)).startswith(nachzug.ZEILE_FREI % 1)
    assert welt.head() == kopf
    assert git(welt.mini, "rev-parse", "origin/main") == bekannt
    assert not Path(nachzug._abruf_pfad(str(welt.mini))).exists()


@pytest.mark.parametrize("form", ["agy", "claude", "codex"])
def test_t08_fetch_timeout_zieht_bekannten_stand(welt, monkeypatch, capsys, form):
    ruhe_setzen(welt, monkeypatch, capsys)
    welt.main_neu("scripts/a.py")
    welt.abrufen()
    echt = subprocess.run
    aufrufe = []

    def run(args, **kw):
        if args[:2] == ["git", "fetch"]:
            aufrufe.append(kw)
            raise subprocess.TimeoutExpired(args, kw["timeout"])
        return echt(args, **kw)

    monkeypatch.setattr(subprocess, "run", run)
    kopf = welt.head()
    extra = {} if form == "agy" else {"hook_event_name": "UserPromptSubmit"}
    assert kontext(ereignis(welt, monkeypatch, capsys, **extra)).startswith(nachzug.ZEILE_FREI % 1)
    assert welt.head() == kopf
    assert len(aufrufe) == (1 if form == "agy" else 0)
    if form == "agy":
        assert aufrufe[0]["timeout"] == 15
        assert aufrufe[0]["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert not Path(nachzug._abruf_pfad(str(welt.mini))).exists()


@pytest.mark.parametrize("alter,holt", [(300, False), (7200, True)], ids=["T9-frisch", "T10-alt"])
def test_t09_t10_abruf_alter(welt, monkeypatch, capsys, alter, holt):
    ruhe_setzen(welt, monkeypatch, capsys)
    pfad = marke(welt, alter)
    welt.main_neu("scripts/a.py")
    kopf = welt.head()
    echt = subprocess.run
    fetches = []

    def run(args, **kw):
        if args[:2] == ["git", "fetch"]:
            fetches.append(args)
        return echt(args, **kw)

    monkeypatch.setattr(subprocess, "run", run)
    kontext(ereignis(welt, monkeypatch, capsys))
    assert len(fetches) == int(holt)
    assert welt.head() == kopf  # GL26b: auch ein echter Abruf schreibt nur Refs
    if holt:
        assert nachzug._abruf_alter(str(welt.mini)) < nachzug.ABRUF_ALTER_SEKUNDEN
    assert pfad.is_file()


@pytest.mark.parametrize("fall", ["agent", "ticket", "ohne", "still"])
def test_t11_keine_nebenwirkung_inaktive_wege(welt, monkeypatch, capsys, fall):
    if fall == "ticket":
        (welt.mini / "Auftrag.md").write_text(ROLLE_TICKET, encoding="utf-8")
    elif fall == "ohne":
        (welt.mini / "Auftrag.md").write_text("keine Rolle", encoding="utf-8")
    elif fall == "still":
        monkeypatch.setenv(nachzug.STILL_ENV, "1")
    extra = {"agent_id": "a"} if fall == "agent" else {}

    def kein_git(*args, **kw):
        pytest.fail("inaktiver Weg rief Git")

    monkeypatch.setattr(subprocess, "run", kein_git)
    for schalter in (None, "--stop", "--start", "--abruf"):
        aus = ereignis(welt, monkeypatch, capsys, schalter, source="startup", background_tasks=[], **extra)
        # #5594 L2: die Ticket-Sitzung bekommt zu Zugbeginn den Hinweis, sonst bleibt jeder Weg stumm.
        assert kontext(aus) == (nachzug.STILLER_HINWEIS if fall == "ticket" and schalter is None else None)
    assert not Path(nachzug.merk_ordner()).exists()


def test_t12_nicht_schreibbar_zieht_nicht(welt, monkeypatch, capsys, tmp_path):
    ruhe_setzen(welt, monkeypatch, capsys)
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    datei = tmp_path / "datei"
    datei.write_text("kein Ordner", encoding="utf-8")
    monkeypatch.setenv(nachzug.MERK_ORDNER_ENV, str(datei))
    assert ereignis(welt, monkeypatch, capsys) == ""
    assert welt.head() == kopf


def test_t12b_ruhig_aber_zug_schreiben_scheitert(welt, monkeypatch, capsys):
    ruhe_setzen(welt, monkeypatch, capsys)
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    monkeypatch.setattr(nachzug.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("gesperrt")))
    ereignis(welt, monkeypatch, capsys)
    assert welt.head() == kopf and nachzug._ruhe_lesen("s1")[0] == "ruhig"


def test_t14_paralleler_async_abruf(welt):
    lauf(["--stop"], dict(cwd=str(welt.mini), session_id="s1", background_tasks=[]))
    welt.main_neu("scripts/a.py")
    welt.abrufen()  # bekannter Rueckstand; die Eingabe gewinnt nicht zwingend das Fetch-Rennen
    kopf = welt.head()
    daten = json.dumps(dict(cwd=str(welt.mini), session_id="s1", hook_event_name="UserPromptSubmit")).encode()
    # V1: zwei echte Prozesse pruefen das Ref-Lock-Race, keine sleeps zur Synchronisation (H2).
    with subprocess.Popen([sys.executable, str(NACHZUG_PY), "--abruf"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(welt.mini), **verborgen_kwargs()) as abruf:
        try:
            abruf.stdin.write(daten)
            abruf.stdin.flush()
            p = lauf([], json.loads(daten))
            aus, fehler = abruf.communicate(timeout=120)
            assert abruf.returncode == 0 and aus == b"" and fehler == b""
            assert kontext(p.stdout.decode()).startswith(nachzug.ZEILE_FREI % 1)
        finally:
            if abruf.poll() is None:
                abruf.kill()
                abruf.communicate(timeout=120)
    assert welt.head() == kopf


def test_t15_sitzungen_getrennt(welt):
    assert nachzug._ruhe_schreiben("s1", "ruhig")
    assert nachzug._ruhe_schreiben("s2", "helfer")
    assert nachzug._ruhe_pfad(nachzug.merk_ordner(), "s1") != nachzug._ruhe_pfad(nachzug.merk_ordner(), "s2")
    assert nachzug._ruhe_lesen("s1")[0] == "ruhig" and nachzug._ruhe_lesen("s2")[0] == "helfer"


# Achse GL-26b: Haken melden nur, Schreiben nur über --zug (früher: …zieht)
@pytest.mark.parametrize("quelle", ["startup", "resume", "fork"], ids=["T16", "T27", "fork"])
def test_t16_t27_start_erste_eingabe_meldet_nur(welt, monkeypatch, capsys, quelle):
    assert ereignis(welt, monkeypatch, capsys, "--start", source=quelle) == ""
    assert nachzug._ruhe_lesen("s1")[0] == "ruhig"
    welt.main_neu("scripts/a.py")
    kopf = welt.head()
    assert kontext(ereignis(welt, monkeypatch, capsys)).startswith(nachzug.ZEILE_FREI % 1)
    assert welt.head() == kopf
    zeilen = [json.loads(z) for z in (Path(nachzug.merk_ordner()) / nachzug.MESS_LOG).read_text().splitlines()]
    assert zeilen[0]["ereignis"] == "SessionStart" and zeilen[0]["source"] == quelle


@pytest.mark.parametrize("vorher", [None, "ruhig", "zug", "helfer"])
@pytest.mark.parametrize("quelle", ["resume", "fork", "clear", "compact", None])
def test_t17_start_quellen(welt, monkeypatch, capsys, uhr, vorher, quelle):
    if vorher:
        zustand_alt(vorher, 500)
    alt = nachzug._ruhe_lesen("s1")
    assert ereignis(welt, monkeypatch, capsys, "--start", source=quelle) == ""
    neu = nachzug._ruhe_lesen("s1")
    if quelle in ("resume", "fork"):
        assert neu == ("ruhig", uhr[0])
    elif quelle == "clear" and vorher != "helfer":
        assert neu == ("zug", uhr[0])
    else:
        assert neu == alt


def test_t18_werkzeug_nach_stop_block(welt, monkeypatch, capsys):
    ruhe_setzen(welt, monkeypatch, capsys)
    assert ereignis(welt, monkeypatch, capsys, "--werkzeug", tool_name="Bash") == ""
    assert nachzug._ruhe_lesen("s1")[0] == "zug"
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    assert kontext(ereignis(welt, monkeypatch, capsys)) == nachzug.ZEILE_FREI % 1
    assert welt.head() == kopf


@pytest.mark.parametrize("fall", ["ticket", "ohne", "still"])
def test_t19_werkzeug_inaktiv_keine_spur(welt, monkeypatch, capsys, fall):
    if fall == "still":
        monkeypatch.setenv(nachzug.STILL_ENV, "1")
    else:
        (welt.mini / "Auftrag.md").write_text(ROLLE_TICKET if fall == "ticket" else "keine Rolle", encoding="utf-8")

    def kein_git(*a, **kw):
        pytest.fail("Werkzeug-Hook rief Git")

    monkeypatch.setattr(subprocess, "run", kein_git)
    assert ereignis(welt, monkeypatch, capsys, "--werkzeug", tool_name="Read", agent_id="a") == ""
    assert not Path(nachzug.merk_ordner()).exists()


def test_t20_abrufmarke_je_ordner(welt, tmp_path, monkeypatch, capsys):
    basis = tmp_path / "zweite_welt"
    basis.mkdir()
    b = Welt(basis)
    a_marke = marke(welt, 300)
    marke(b, 3 * 86400)
    a_zeit = a_marke.stat().st_mtime
    assert nachzug._abruf_pfad(str(welt.mini)) != nachzug._abruf_pfad(str(b.mini))
    welt.main_neu("scripts/a.py")
    b.main_neu("scripts/b.py")
    assert ereignis(b, monkeypatch, capsys, "--start", source="startup") == ""
    kopf_b = b.head()
    assert kontext(ereignis(b, monkeypatch, capsys)).startswith(nachzug.ZEILE_FREI % 1)
    assert b.head() == kopf_b
    assert a_marke.stat().st_mtime == a_zeit
    assert ereignis(welt, monkeypatch, capsys, "--start", source="startup") == ""
    kopf = welt.head()
    assert ereignis(welt, monkeypatch, capsys) == "" and welt.head() == kopf


def test_t21_erinnerung_einmal_je_zug(welt, monkeypatch, capsys):
    commit(welt.mini, "eigen", "e")
    welt.main_neu()
    welt.abrufen()
    for _ in range(3):
        ruhe_setzen(welt, monkeypatch, capsys)
        assert kontext(ereignis(welt, monkeypatch, capsys)) == nachzug.ZEILE_EIGENE_COMMITS % 1
        assert ereignis(welt, monkeypatch, capsys) == ""
    git(welt.mini, "merge", "--no-edit", "origin/main")
    ruhe_setzen(welt, monkeypatch, capsys)
    assert ereignis(welt, monkeypatch, capsys) == ""


@pytest.mark.parametrize("z", ["zug", "helfer"])
def test_t22_keine_wiederholung_bei_zug_helfer(welt, monkeypatch, capsys, z):
    commit(welt.mini, "eigen", "e")
    welt.main_neu()
    welt.abrufen()
    assert nachzug._ruhe_schreiben("s1", z)
    assert kontext(ereignis(welt, monkeypatch, capsys)) == nachzug.ZEILE_EIGENE_COMMITS % 1
    assert ereignis(welt, monkeypatch, capsys) == ""


@pytest.mark.parametrize("alter,zieht", [(3 * 86400, True), (3599, False), (3600, False), (3601, True)],
                         ids=["T23-Tage", "T24-N-minus-1", "T24-N", "T24-N-plus-1"])
def test_t23_t24_aktivitaetsalter(welt, monkeypatch, capsys, uhr, alter, zieht):
    zustand_alt("zug", alter)
    welt.main_neu("scripts/a.py")
    welt.abrufen()
    kopf = welt.head()
    text = kontext(ereignis(welt, monkeypatch, capsys))
    # GL26b: die alten Grenzwerte steuern nur noch Wiederholung, niemals Merge.
    assert welt.head() == kopf
    assert text.startswith(nachzug.ZEILE_FREI % 1)
    assert not (Path(nachzug.merk_ordner()) / nachzug.MESS_LOG).exists()
    assert (alter > nachzug.AKTIV_ALTER_SEKUNDEN) == zieht


def test_t25_helfer_altert_nie_stop_heilt(welt, monkeypatch, capsys, uhr):
    zustand_alt("helfer", 3 * 86400)
    alt = nachzug._ruhe_lesen("s1")
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    kontext(ereignis(welt, monkeypatch, capsys))
    assert welt.head() == kopf and nachzug._ruhe_lesen("s1") == alt
    ruhe_setzen(welt, monkeypatch, capsys)
    assert welt.head() == kopf and nachzug._ruhe_lesen("s1")[0] == "ruhig"


def test_t26_helfer_read_erneuert_uhr_gedrosselt(welt, monkeypatch, capsys, uhr):
    ruhe_setzen(welt, monkeypatch, capsys)
    assert ereignis(welt, monkeypatch, capsys, "--werkzeug", agent_id="a", tool_name="Read") == ""
    anfang = uhr[0]
    for sekunde in range(30, 7201, 30):
        alt = nachzug._ruhe_lesen("s1")
        uhr[0] = anfang + sekunde
        assert ereignis(welt, monkeypatch, capsys, "--werkzeug", agent_id="a", tool_name="Read") == ""
        assert nachzug._ruhe_lesen("s1") == (("zug", uhr[0]) if sekunde % 60 == 0 else alt)
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    assert kontext(ereignis(welt, monkeypatch, capsys)) == nachzug.ZEILE_FREI % 1
    assert welt.head() == kopf


def test_t28_clear_jung_sperrt_alt_zieht_helfer_bleibt(welt, monkeypatch, capsys, uhr):
    ruhe_setzen(welt, monkeypatch, capsys)
    assert ereignis(welt, monkeypatch, capsys, "--start", source="clear") == ""
    welt.main_neu("scripts/a.py")
    welt.abrufen()
    kopf = welt.head()
    assert kontext(ereignis(welt, monkeypatch, capsys)).startswith(nachzug.ZEILE_FREI % 1)
    assert welt.head() == kopf
    uhr[0] += nachzug.AKTIV_ALTER_SEKUNDEN + 1
    assert kontext(ereignis(welt, monkeypatch, capsys)).startswith(nachzug.ZEILE_FREI % 1)
    assert welt.head() == kopf
    zustand_alt("helfer", 3 * 86400)
    alt = nachzug._ruhe_lesen("s1")
    assert ereignis(welt, monkeypatch, capsys, "--start", source="clear") == ""
    assert nachzug._ruhe_lesen("s1") == alt


@pytest.mark.parametrize("daten", [[], {}, {"zustand": "zug"}, {"zustand": "zug", "zeit": "alt"},
                                  {"zustand": "zug", "zeit": float("nan")}, {"zustand": "ruhig", "zeit": None}])
def test_defekter_zustand_erlaubt_keinen_zug(welt, monkeypatch, capsys, daten):
    pfad = Path(nachzug._ruhe_pfad(nachzug.merk_ordner(), "s1"))
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps(daten), encoding="utf-8")
    welt.main_neu()
    welt.abrufen()
    kopf = welt.head()
    assert kontext(ereignis(welt, monkeypatch, capsys)) == nachzug.ZEILE_FREI % 1
    assert welt.head() == kopf


def test_messlog_fehler_fail_open(welt, monkeypatch, capsys):
    log = Path(nachzug.merk_ordner()) / nachzug.MESS_LOG
    log.mkdir(parents=True)
    assert ereignis(welt, monkeypatch, capsys, "--start", source="startup") == ""
    assert nachzug._ruhe_lesen("s1")[0] == "ruhig"


@pytest.mark.skipif(not BASH, reason="bash fehlt")
def test_neue_aufrufwege_smoke_python_und_anlasser(welt):
    for sh in (False, True):
        daten = dict(cwd=str(welt.mini), session_id="smoke", source="startup", background_tasks=[])
        for schalter, erwartet in (("--start", "ruhig"), ("--werkzeug", "zug"), ("--stop", "ruhig")):
            p = lauf([schalter], daten, sh=sh)
            assert p.stdout == b"" and p.stderr == b""
            assert nachzug._ruhe_lesen("smoke")[0] == erwartet


def test_settings_genau_zwei_neue_wege_deny_unveraendert():
    settings = json.loads((REPO / ".claude/settings.json").read_text(encoding="utf-8"))
    for event, matcher, schalter in (("SessionStart", "startup|resume|clear|fork", "--start"),
                                    ("PreToolUse", ".*", "--werkzeug")):
        gruppen = [g for g in settings["hooks"][event] if g["matcher"] == matcher]
        assert len(gruppen) == 1
        assert gruppen[0]["hooks"] == [dict(type="command", timeout=10,
            command='bash "$CLAUDE_PROJECT_DIR/scripts/hooks/nachzug_melder.sh" ' + schalter)]
    assert settings["permissions"]["deny"] == [
        "Read(.env)", "Read(**/.env)", "Read(.env.*)", "Read(**/.env.*)", "Read(*.key)", "Read(**/*.key)",
        "Read(//g/config.txt)", "Read(~/.pi/agent/auth.json)", "Edit(//**/01_Bau_System/Bau_System/**)",
        "Edit(//**/kalter-stern/_haupt/**)",  # B′8.1
        # SYS-REVIEWBOT-01 B2 (#4979): Deny-Zusatz vertretung_schalter (Bauplan E1, Zusatz nicht tragend)
        "Bash(*vertretung_schalter.py an*)", "Bash(*vertretung_schalter.py aus*)",
        "Bash(*vertretung_schalter an*)", "Bash(*vertretung_schalter aus*)",
        "Bash(*pruef_stufe.py herabsetzen*)", "Bash(*pruef_stufe herabsetzen*)"]  # #2595 W2: Sperre gegen Herabsetzen


# --- E7.10c: Kind meldet dem Mini selbst (Orca-Nachricht aus dem Stop-Hook) ------------------------------------
# Kein echter Versand: `KS_ORCA_BIN` und `KS_GH_BIN` zeigen auf kleine Python-Programme, die nur ihre
# Argumente mitschreiben (Bauart wie der gh-Fake der Landungs-Tests). Kein Netz, keine Sitzung.

FAKE_ORCA = r'''
import json, os, sys
with open(os.environ["KS_FAKE_ORCA_SPUR"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(sys.argv[1:], ensure_ascii=False) + "\n")
if os.environ.get("KS_FAKE_ORCA_FEHLER"):
    sys.stderr.write(os.environ["KS_FAKE_ORCA_FEHLER"] + "\n")
    sys.exit(1)
'''

FAKE_GH_E710C = f"import sys\nsys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n" + r'''
import json, os
from _spur_datei import zeile_anhaengen
# V-1: fehlende lokale Zeile liest zuerst den Issue-Text; kein Versand in der Bestandsspur.
if sys.argv[1:3] == ["issue", "view"] and sys.argv[-1] == "body":
    sys.stdout.write(json.dumps({"body": ""}))
    sys.exit(0)
# #5933: Vorabprobe liest den Abschluss-Stand vor dem Versand. Die Bestandsspur
# zaehlt weiterhin nur Versand; ein leeres Ticket hat weder Anker noch Luecke.
if sys.argv[1:3] == ["issue", "view"] and sys.argv[-1] == "number,title,body,comments,labels,state":
    sys.stdout.write(json.dumps({"number": int(sys.argv[3]), "title": "Beispiel",
                                "body": "", "comments": [], "labels": [], "state": "OPEN"}))
    sys.exit(0)
# Die Bestandsspur beschreibt Repo/Versand; die neue Eltern-Lesung ist kein Versand.
if sys.argv[1] == "api" and sys.argv[2].endswith("/parent"):
    sys.stdout.write(json.dumps({"message": "No parent issue found", "status": "404"}))
    sys.exit(1)
# AB-1: der Kommentar kommt ueber die Standard-Eingabe; die Spur haelt ihn wie bisher hinter `--body`.
spur = sys.argv[1:]
if spur[-2:] == ["--body-file", "-"]:
    spur[-2:] = ["--body", sys.stdin.buffer.read().decode("utf-8")]
zeile_anhaengen(os.environ["KS_FAKE_GH_SPUR"], json.dumps(spur, ensure_ascii=False))
if sys.argv[1:3] == ["repo", "view"]:
    sys.stdout.write(json.dumps({"nameWithOwner": "Hans-Henschel/kalter-stern"}))
    sys.exit(0)
if sys.argv[1:3] == ["issue", "comment"]:
    if os.environ.get("KS_FAKE_GH_FEHLER"):
        sys.stderr.write(os.environ["KS_FAKE_GH_FEHLER"] + "\n")
        sys.exit(1)
    sys.stdout.write("https://github.com/Hans-Henschel/kalter-stern/issues/2678#issuecomment-1")
    sys.exit(0)
sys.stderr.write("unerwartet: %r" % (sys.argv[1:],))
sys.exit(2)
'''

# Dauerhafter Verweis statt Ticket-Zweig-Datei: Meldung-Welt hat absichtlich kein origin/main.
@pytest.mark.parametrize("fehlt", ["Ergebnis", "Befunde", "Belege"])
def test_fertig_ohne_pflichtzeile_meldet_und_stellt_sofort_zu(meldung, capsys, fehlt):
    # W13-B2 H20: bisher erst Block; Versand und kein Abschluss-Stand sind das Ziel.
    text = "\n".join(z for z in FERTIG.splitlines() if not z.startswith(fehlt + ":"))
    aus, err = meldung.bericht(capsys, text)
    hinweis = json.loads(aus)
    assert set(hinweis) == {"systemMessage"}
    assert fehlt + ":" in hinweis["systemMessage"]
    assert "kein Abschluss-Stand" in hinweis["systemMessage"]
    assert hinweis["systemMessage"] in err and err.count("\n") == 1
    assert len(meldung.sendungen()) == len(meldung.kommentar_texte()) == 1
    assert "WARNUNG Formfehler" in meldung.kommentar_texte()[0]
    assert meldung.auto_staende() == []
    aus, err = meldung.bericht(capsys, text, stop_hook_active=True)
    assert set(json.loads(aus)) == {"systemMessage"}
    assert "schon zugestellt" in err
    assert len(meldung.sendungen()) == len(meldung.kommentar_texte()) == 1


def test_fertig_ohne_pflichtzeile_unzustellbar_blockt_einmal(meldung, monkeypatch, capsys):
    # W13-B2 HF33 bleibt: Versandfehler blockt, aber kein zweites JSON fuer H20.
    monkeypatch.setenv("KS_FAKE_ORCA_FEHLER", "orca kaputt")
    monkeypatch.setenv("KS_FAKE_GH_FEHLER", "HTTP 502")
    text = "FERTIG: x\nErgebnis: gebaut"
    aus, err = meldung.bericht(capsys, text)
    block = json.loads(aus)
    assert block["decision"] == "block"
    assert "NICHT ZUGESTELLT" in block["reason"]
    assert "Befunde:" in block["reason"] and "kein Abschluss-Stand" in block["reason"]
    aus, err = meldung.bericht(capsys, text, stop_hook_active=True)
    assert aus == ""
    assert "NICHT ZUGESTELLT" in err and "HTTP 502" in err
    assert err.count("\n") == 1
    assert meldung.auto_staende() == []


@pytest.mark.parametrize("worker", [False, True, "starter-ticket"])
def test_fertig_ohne_pflichtzeile_ohne_empfaenger_meldet_nur(meldung, capsys, worker):
    # W13-B2 H20: kein Empfaenger ist kein Versandfehler; worker hat das eigene Ticket als Ziel.
    auftrag = meldung.ordner / "Auftrag.md"
    auftrag.write_text("## Rolle\nTicket-Sitzung: x\n## Erster Schritt\nx\n"
                       + ("Meldeweg: worker\n" if worker else "")
                       + ("Starter-Ticket: #872\n" if worker == "starter-ticket" else ""), encoding="utf-8")
    for zweiter in (False, True):
        aus, err = meldung.bericht(capsys, "FERTIG: x\nErgebnis: ok", stop_hook_active=zweiter)
        hinweis = json.loads(aus)
        assert set(hinweis) == {"systemMessage"}
        assert "Befunde:" in hinweis["systemMessage"] and hinweis["systemMessage"] in err
    assert meldung.sendungen() == meldung.auto_staende() == []
    assert len(meldung.kommentar_texte()) == (1 if worker else 0)
    if worker:
        assert [k[2] for k in meldung.kommentare() if k[:2] == ["issue", "comment"]] == ["2678"]


@pytest.mark.parametrize("fehler", ["eltern", "orca"])
def test_fertig_ohne_pflichtzeile_ersatz_kommentar_zaehlt_nicht_als_zugestellt(
        meldung, monkeypatch, capsys, fehler):
    # W13-B2 H20/HF33: Ersatz am eigenen Ticket ist nicht das Ziel; Wiederaufnahme bleibt moeglich.
    if fehler == "eltern":
        monkeypatch.setattr(nachzug, "_melde_ziel", lambda *a: (None, "Lesefehler", "Eltern nicht lesbar"))
    else:
        monkeypatch.setenv("KS_FAKE_ORCA_FEHLER", "orca kaputt")
    text = "FERTIG: x\nErgebnis: ok"
    aus, err = meldung.bericht(capsys, text)
    assert json.loads(aus)["decision"] == "block"
    assert ("Eltern" if fehler == "eltern" else "orca kaputt") in json.loads(aus)["reason"]
    assert len(meldung.kommentar_texte()) == 1
    aus, err = meldung.bericht(capsys, text, stop_hook_active=True)
    assert aus == "" and err
    assert len(meldung.kommentar_texte()) == 1  # kein zweiter Ersatz-Kommentar
    if fehler == "eltern":
        monkeypatch.setattr(nachzug, "_melde_ziel", lambda *a: ("872", "GitHub-Eltern", None))
    else:
        monkeypatch.delenv("KS_FAKE_ORCA_FEHLER")
    aus, err = meldung.bericht(capsys, text, stop_hook_active=True)
    assert set(json.loads(aus)) == {"systemMessage"}
    if fehler == "eltern":
        kommentare = [k for k in meldung.kommentare() if k[:2] == ["issue", "comment"]]
        assert [k[2] for k in kommentare] == ["2678", "872"]
    else:
        assert meldung.sendungen()[-1][2:4] == ["--to", "orca_session_id:mini-1"]
        assert len(meldung.kommentar_texte()) == 1
    anzahl = len(meldung.sendungen()), len(meldung.kommentar_texte())
    meldung.bericht(capsys, text, stop_hook_active=True)
    assert (len(meldung.sendungen()), len(meldung.kommentar_texte())) == anzahl
    assert meldung.auto_staende() == []


@pytest.mark.parametrize("form", ["**{name}:** {wert}", "**{name}**: {wert}", "__{name}__: {wert}",
                                  "> **{name}:** {wert}", "  ## {name}: {wert}",
                                  "*{name}:* {wert}", "_{name}:_ {wert}", "ohne-doppelpunkt"])
def test_fertig_mit_fetten_feldnamen_geht_als_rohtext_mit_warnung(meldung, capsys, form):
    # W13-B2 H20 R4: Auszeichnung zaehlt nicht als Feld; Rohtext statt Normalisierung/Stand.
    if form == "ohne-doppelpunkt":
        aus, err = meldung.bericht(capsys, "FERTIG ist Teil 1, Teil 2 laeuft noch")
        block = json.loads(aus)
        assert block["decision"] == "block"
        assert "Doppelpunkt" in block["reason"]
        assert all(name + ":" in block["reason"] for name in ("Ergebnis", "Befunde", "Belege"))
        assert meldung.sendungen() == meldung.kommentar_texte() == []
        return
    felder = [("Ergebnis", "ok"), ("Befunde", "keine"), ("Belege", "https://github.com/o/r/pull/1")]
    text = "**FERTIG:** gebaut\n" + "\n".join(form.format(name=n, wert=w) for n, w in felder)
    aus, err = meldung.bericht(capsys, text)
    hinweis = json.loads(aus)
    assert set(hinweis) == {"systemMessage"}
    assert hinweis["systemMessage"] in err
    assert "fehlende Zeilen" in err and "kein Abschluss-Stand" in err
    assert "ohne Auszeichnung" in err and "Zeilenanfang" in err
    assert all(name + ":" in err for name, _ in felder)
    assert meldung.auto_staende() == []
    assert len(meldung.kommentar_texte()) == 1
    assert text in meldung.kommentar_texte()[0]
    assert "Formfehler" in meldung.kommentar_texte()[0]


@pytest.mark.parametrize("weg", ["orca", "kommentar", "ersatz"])
def test_fertig_ohne_pflichtzeile_ungewisser_versand_nicht_doppelt(meldung, monkeypatch, capsys, weg):
    # W13-B2 H20: externe Schreib-Antwort ungewiss; Versuch merken statt erneut senden.
    versuche = []
    if weg == "kommentar":
        _kommentar_weg(meldung)
    if weg == "ersatz":
        monkeypatch.setattr(nachzug, "_melde_ziel", lambda *a: (None, "Lesefehler", "Eltern nicht lesbar"))
    def kommentar(*a, **kw):
        versuche.append("kommentar")
        return nachzug.KOMMENTAR_UNGEWISS
    def orca(*a):
        versuche.append("orca")
        return nachzug.ORCA_UNGEWISS
    monkeypatch.setattr(nachzug, "_ticket_kommentar", kommentar)
    if weg == "orca":
        monkeypatch.setattr(nachzug, "_orca_senden", orca)
    text = "FERTIG: x\nErgebnis: ok"
    for zweiter in (False, True, False):
        aus, err = meldung.bericht(capsys, text, stop_hook_active=zweiter)
        # W13-B2 R3 HF33: ungewisser Ersatz ist kein ungewisser Zielversand.
        if weg == "ersatz":
            if zweiter:
                assert aus == "" and "NICHT ZUGESTELLT" in err
            else:
                assert json.loads(aus)["decision"] == "block"
        else:
            hinweis = json.loads(aus)
            assert set(hinweis) == {"systemMessage"}
            assert "ungewiss" in hinweis["systemMessage"].lower()
            assert hinweis["systemMessage"] in err
    assert versuche.count("orca" if weg == "orca" else "kommentar") == 1
    assert meldung.auto_staende() == []


@pytest.mark.parametrize("fehler", ["orca", "eltern"])
def test_fertig_ungewisser_ersatz_verdeckt_keinen_versandfehler(meldung, monkeypatch, capsys, fehler):
    # R3 Fund 2: Ersatz-Timeout verdeckt sicheren Zielfehler und sperrt jeden spaeteren Zielversuch.
    versuche = []
    def ersatz(*a, **kw):
        versuche.append("ersatz")
        return nachzug.KOMMENTAR_UNGEWISS
    monkeypatch.setattr(nachzug, "_ticket_kommentar", ersatz)
    if fehler == "orca":
        monkeypatch.setenv("KS_FAKE_ORCA_FEHLER", "orca kaputt")
    else:
        monkeypatch.setattr(nachzug, "_melde_ziel", lambda *a: (None, "Lesefehler", "Eltern nicht lesbar"))
    text = "FERTIG: x\nErgebnis: ok"
    aus, err = meldung.bericht(capsys, text)
    assert json.loads(aus)["decision"] == "block"
    assert "NICHT ZUGESTELLT" in json.loads(aus)["reason"]
    aus, err = meldung.bericht(capsys, text, stop_hook_active=True)
    assert aus == "" and "NICHT ZUGESTELLT" in err
    assert versuche == ["ersatz"]
    if fehler == "orca":
        monkeypatch.delenv("KS_FAKE_ORCA_FEHLER")
    else:
        monkeypatch.setattr(nachzug, "_melde_ziel", lambda *a: ("872", "GitHub-Eltern", None))
        def ziel(*a, **kw):
            versuche.append("ziel")
            return "geschrieben", None
        monkeypatch.setattr(nachzug, "_uebergabe_kommentar", ziel)
    aus, err = meldung.bericht(capsys, text, stop_hook_active=True)
    assert set(json.loads(aus)) == {"systemMessage"}
    assert "NICHT ZUGESTELLT" not in err
    if fehler == "orca":
        assert len(meldung.sendungen()) == 3  # zwei Fehler, dann erfolgreicher Zielversuch
    else:
        assert versuche == ["ersatz", "ziel"]
    anzahl = len(meldung.sendungen()), len(versuche)
    meldung.bericht(capsys, text, stop_hook_active=True)
    assert (len(meldung.sendungen()), len(versuche)) == anzahl
    assert versuche.count("ersatz") == 1 and meldung.auto_staende() == []


@pytest.mark.parametrize("marke", ["FERTIG:", "FERTIG #5639:", "FERTIG ticket-5639:",
                                   "FERTIG (5639):", "FERTIG gebaut: siehe unten", "FERTIG",
                                   "***\n**FERTIG:**", "___\n> _FERTIG #5639_:",
                                   "## FERTIG ticket-5639:", "**FERTIG (gebaut)**:"])
@pytest.mark.parametrize("vollstaendig", [True, False])
def test_fertig_mit_ticketnummer_vor_doppelpunkt_laeuft_durch(meldung, capsys, marke, vollstaendig):
    # W13-B2 H20 R6: nur direkt nach Marke/Ticket/Klammer zaehlt der Doppelpunkt;
    # vollstaendige Berichte bleiben unabhaengig von der Markenform unveraendert frei.
    text = FERTIG.replace("FERTIG:", marke, 1)
    if not vollstaendig:
        text = "\n".join(z for z in text.splitlines() if not z.startswith("Befunde:"))
    aus, err = meldung.bericht(capsys, text)
    if vollstaendig:
        assert aus == "" and len(meldung.auto_staende()) == len(meldung.sendungen()) == 1
    elif ":" in marke and marke != "FERTIG gebaut: siehe unten":
        assert set(json.loads(aus)) == {"systemMessage"}
        assert "Befunde:" in err and len(meldung.sendungen()) == 1
        assert meldung.auto_staende() == []
    else:
        assert json.loads(aus)["decision"] == "block"
        assert meldung.sendungen() == meldung.auto_staende() == []


@pytest.mark.parametrize("text, fehlend", [
    ("FERTIG ist Teil 1\nErgebnis: ok", ("Befunde:", "Belege:")),
    ("FERTIG ticket-5639\n**Ergebnis:** ok\n**Befunde:** keine\n**Belege:** Link",
     ("Ergebnis:", "Befunde:", "Belege:")),
    ("FERTIG ohne Marke-Doppelpunkt\nErgebnis: ok\nBelege: https://github.com/o/r/pull/1",
     ("Befunde:",)),
])
def test_fertig_ohne_doppelpunkt_nennt_die_fehlenden_zeilen(meldung, capsys, text, fehlend):
    # W13-B2 H20 R4: Markenblock nennt sonst nur Doppelpunkt und verschweigt die fehlenden Felder.
    aus, err = meldung.bericht(capsys, text)
    block = json.loads(aus)
    assert block["decision"] == "block"
    assert "Doppelpunkt" in block["reason"]
    assert all(name in block["reason"] for name in fehlend)
    assert meldung.sendungen() == meldung.kommentar_texte() == meldung.auto_staende() == []


@pytest.mark.parametrize("text", [
    "FERTIG ist Teil 1 seit 12:30\nErgebnis: ok",
    "***\n**FERTIG** ist Teil 1 seit 12:30\nErgebnis: ok",
    "FERTIG\nist Teil 1 seit 12:30\nErgebnis: ok",
])
def test_fertig_satz_mit_uhrzeit_wird_nicht_versandt(meldung, capsys, text):
    # W13-B2 H20 R6 RED: ein spaeterer Doppelpunkt ersetzt den direkt an der Marke nicht.
    # Nachbar ohne Uhrzeit trifft den falschen Doppelpunkt auf der Marken-Zeile nicht.
    aus, err = meldung.bericht(capsys, text)
    block = json.loads(aus)
    assert block["decision"] == "block"
    assert "Doppelpunkt" in block["reason"] and "fehlende Zeilen" in block["reason"]
    assert all(name in block["reason"] for name in ("Befunde:", "Belege:"))
    assert meldung.sendungen() == meldung.kommentar_texte() == meldung.auto_staende() == []


@pytest.mark.parametrize("form", ["> {name}: {wert}", "> **{name}:** {wert}",
                                  "  {name}: {wert}", "  **{name}:** {wert}",
                                  "## {name}: {wert}", "```\n**{name}:** {wert}\n```",
                                  "~~~markdown\n**{name}**: {wert}\n~~~"])
@pytest.mark.parametrize("eigenes_feld", [True, False])
def test_fertig_zitiertes_feld_ersetzt_eigenes_nicht(meldung, capsys, form, eigenes_feld):
    # R3 Funde 4/5: fremde Felder ersetzen eigene; Ueberschriften verlieren ihren Folgetext.
    fremd = form.format(name="Ergebnis", wert="alter Stand, Test rot")
    text = FERTIG.replace("Ergebnis:", fremd + "\nErgebnis:", 1)
    if not eigenes_feld:
        text = "\n".join(z for z in text.splitlines() if not z.startswith("Ergebnis:"))
    aus, err = meldung.bericht(capsys, text)
    if eigenes_feld:
        assert aus == "" and len(meldung.auto_staende()) == 1
        # #6418 AB-1: unter der Trennzeile steht der ganze FERTIG-Text samt Zitat; die Zusicherung gilt den Feldern davor.
        import wartet_marke
        stand, bilanz = wartet_marke.bilanz_abtrennen(meldung.auto_staende()[0][-1])
        assert "alter Stand" not in stand and bilanz == text
        assert "alter Stand" not in str(meldung.sendungen())
    else:
        assert set(json.loads(aus)) == {"systemMessage"}
        assert "Ergebnis:" in err and "kein Abschluss-Stand" in err
        assert meldung.auto_staende() == []
        assert text in meldung.kommentar_texte()[0]


@pytest.mark.parametrize("roh", [b"", b"{kaputt", b"[]", b"null", b"ausnahme", b"nach-json", b"fehler-melder"])
def test_bericht_ausfall_ist_laut_und_laesst_durch(monkeypatch, capsys, roh):
    # HF32: echter stdin-Parser; andere Aufrufe bleiben unveraendert still.
    import io
    if roh in (b"ausnahme", b"nach-json", b"fehler-melder"):
        class Kaputt(Exception):
            def __str__(self):
                raise RuntimeError("auch str kaputt")

        def wirft(*args, **kwargs):
            if roh == b"nach-json" and "start" in kwargs:
                nachzug._bericht_block({}, "erste Ausgabe")
            raise Kaputt()

        monkeypatch.setattr(nachzug, "_bericht", wirft)
        monkeypatch.setattr(nachzug, "_stop", wirft)
        if roh == b"fehler-melder":
            class Kanal:
                def write(self, text):
                    raise OSError("Kanal kaputt")

                def flush(self):
                    raise OSError("Kanal kaputt")
            monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(b"{}")))
            with monkeypatch.context() as m:
                m.setattr(sys, "stdout", Kanal())
                m.setattr(sys, "stderr", Kanal())
                assert nachzug.main(["--bericht"]) == 0
            return
    for args in (["--bericht"], ["--stop"]):
        eingabe = b"{}" if roh in (b"ausnahme", b"nach-json") else roh
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(eingabe)))
        assert nachzug.main(args) == 0
        aus = capsys.readouterr()
        if "--bericht" in args:
            daten = json.loads(aus.out)
            if roh == b"nach-json":
                assert daten["decision"] == "block"  # nur die erste Ausgabe, kein zweites JSON
                assert "Pruefung nicht gelaufen (Kaputt)" in aus.err
            else:
                assert set(daten) == {"systemMessage"}
                assert "Pruefung nicht gelaufen" in daten["systemMessage"]
                assert daten["systemMessage"] in aus.err
        else:
            assert aus.out == aus.err == ""


@pytest.mark.parametrize("inhalt", [None, "python-fehlt", "import fehlt_absichtlich\n", "import sys\nsys.exit(1)\n", "import sys\nsys.exit(2)\n", "import sys\nsys.exit(7)\n", "import sys\nsys.exit(127)\n", "import sys\nsys.exit(255)\n"])
def test_huelle_bericht_ausfall_ist_laut_andere_aufrufe_still(tmp_path, inhalt):
    # V1: die echte kopierte Huelle muss Fehler vor main() auffangen (HF34).
    huelle = tmp_path / "scripts/hooks/nachzug_melder.sh"
    huelle.parent.mkdir(parents=True)
    shutil.copyfile(NACHZUG_SH, huelle)
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(tmp_path))
    if inhalt is not None:
        (tmp_path / "scripts/nachzug.py").write_text("" if inhalt == "python-fehlt" else inhalt, encoding="utf-8")
    if inhalt == "python-fehlt":
        leer = tmp_path / "leerbin"
        leer.mkdir()
        env["PATH"] = str(leer)
    for arg in ("--bericht", "--stop"):
        p = subprocess.run([BASH, str(huelle), arg], input=b"{}", capture_output=True,
                           env=env, timeout=120, **verborgen_kwargs())
        assert p.returncode == 0
        if arg == "--bericht":
            daten = json.loads(p.stdout)
            assert set(daten) == {"systemMessage"}
            assert "Pruefung nicht gelaufen" in daten["systemMessage"]
            assert daten["systemMessage"] in p.stderr.decode("utf-8", "replace")
        else:
            assert p.stdout == b""  # bestehendes Python-stderr bleibt auch hier erhalten


FERTIG = "FERTIG: gebaut\nErgebnis: alles grün\nBefunde: keine\nBelege: https://github.com/o/r/pull/1"


class Meldung:
    """Ticket-Ordner mit `Starter:`-Zeile und zwei Fakes; jeder Versand landet in einer Spur-Datei."""

    def __init__(self, basis, monkeypatch, starter="orca_session_id:mini-1", nr="2678", fehler=None):
        self.ordner = basis / nr
        self.ordner.mkdir(parents=True)
        zeilen = "## Rolle\nTicket-Sitzung: x\n\n## Erster Schritt\nx\n"
        if starter is not None:
            zeilen = "%s\nStarter: %s\n" % (zeilen, starter)
        (self.ordner / "Auftrag.md").write_text(zeilen, encoding="utf-8")
        self.orca_py = basis / "fake_orca.py"
        self.orca_py.write_text(FAKE_ORCA, encoding="utf-8")
        self.gh_py = basis / "fake_gh.py"
        self.gh_py.write_text(FAKE_GH_E710C, encoding="utf-8")
        self.orca_spur = basis / "orca_spur.jsonl"
        self.gh_spur = basis / "gh_spur.jsonl"
        monkeypatch.setenv("KS_ORCA_BIN", json.dumps([sys.executable, str(self.orca_py)]))
        monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(self.gh_py)]))
        monkeypatch.setenv("KS_FAKE_ORCA_SPUR", str(self.orca_spur))
        monkeypatch.setenv("KS_FAKE_GH_SPUR", str(self.gh_spur))
        monkeypatch.setenv("KS_NACHZUG_MERK_ORDNER", str(basis / "merk"))
        monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
        monkeypatch.delenv("KS_FAKE_GH_FEHLER", raising=False)
        if fehler:
            monkeypatch.setenv("KS_FAKE_ORCA_FEHLER", fehler)
        else:
            monkeypatch.delenv("KS_FAKE_ORCA_FEHLER", raising=False)

    def sendungen(self):
        if not self.orca_spur.exists():
            return []
        return [json.loads(z) for z in self.orca_spur.read_text(encoding="utf-8").splitlines() if z.strip()]

    def _spur(self):
        if not self.gh_spur.exists():
            return []
        return [json.loads(z) for z in self.gh_spur.read_text(encoding="utf-8").splitlines() if z.strip()]

    @staticmethod
    def _ist_auto_stand(aufruf):
        """#5107: der Abschluss-Stand am eigenen Ticket ist ein ZUSAETZLICHER Kommentar der FERTIG-Meldung; die
        Zustellungs-Pruefungen dieser Datei zaehlen nur die Uebergabe-/Beleg-Kommentare (siehe `auto_staende`)."""
        return (aufruf[:2] == ["issue", "comment"] and "--body" in aufruf
                and aufruf[aufruf.index("--body") + 1].startswith("## Stand ")
                and "Quelle: FERTIG-Meldung (nachzug)" in aufruf[aufruf.index("--body") + 1])

    def kommentare(self):
        return [k for k in self._spur() if not self._ist_auto_stand(k)]

    def auto_staende(self):
        return [k for k in self._spur() if self._ist_auto_stand(k)]

    def kommentar_texte(self):
        return [k[k.index("--body") + 1] for k in self.kommentare() if k[:2] == ["issue", "comment"]]

    def bericht(self, capsys, text, **extra):
        daten = {"cwd": str(self.ordner), "session_id": "s-e710c", "last_assistant_message": text}
        daten.update(extra)
        nachzug._bericht(daten)
        aus = capsys.readouterr()
        return aus.out, aus.err


@pytest.fixture
def meldung(tmp_path, monkeypatch):
    return Meldung(tmp_path, monkeypatch)


def test_t5175_3_pruefer_ohne_marke_bericht_prozess_schweigt(meldung):
    # V1: ein Hüllen-Test fuer --bericht und den stdin/stdout-Vertrag.
    p = lauf(["--bericht"], {"cwd": str(meldung.ordner), "session_id": "s-5175",
                            "agent_name": "ks-pruefer", "last_assistant_message": "ohne Marke"})
    assert p.stdout == b""
    assert "Maschinen-Rolle ks-pruefer: keine Meldung" in p.stderr.decode("utf-8")
    assert meldung.sendungen() == meldung._spur() == []
    # V7-Abweichung (#5594 L1a): jedes Zug-Ende einer Ticket-Sitzung schreibt eine Messzeile, auch dieses; weiter
    # verboten bleibt jeder Merker (Meldung, Sperre, Zustand).
    assert [d.name for d in Path(os.environ["KS_NACHZUG_MERK_ORDNER"]).iterdir()] == ["nachzug_messung.jsonl"]


@pytest.mark.parametrize("rolle", ["ks-pruefer", "ks-maschine"])
@pytest.mark.parametrize("text", [FERTIG, "ohne Marke"])
def test_t5175_4_maschinen_auch_im_zweiten_durchlauf_stumm(meldung, capsys, rolle, text):
    aus, err = meldung.bericht(capsys, text, agent_name=rolle, stop_hook_active=True)
    assert aus == ""
    assert meldung.sendungen() == meldung._spur() == []
    assert f"Maschinen-Rolle {rolle}: keine Meldung" in err


@pytest.mark.parametrize("extra", [{"agent_name": "build"}, {}, {"agent_name": None},
                                  {"agent_name": ["ks-pruefer"]}, {"agent_name": {"name": "ks-pruefer"}},
                                  {"agent_name": 42}])
@pytest.mark.parametrize("weg", ["orca", "kommentar"])
def test_t5175_5_echte_sitzung_und_nicht_text_unveraendert(meldung, capsys, extra, weg):
    if weg == "kommentar":
        _kommentar_weg(meldung)
    aus, err = meldung.bericht(capsys, "ohne Marke", **extra)
    assert json.loads(aus)["decision"] == "block"
    # #5594 L3: nur die Marke fehlt, darum verlangt der Halt keine Neufassung mehr.
    assert "nur die Marke fehlt" in json.loads(aus)["reason"]
    assert err == ""
    assert meldung.sendungen() == meldung._spur() == []
    aus, err = meldung.bericht(capsys, FERTIG, stop_hook_active=True, **extra)
    assert aus == err == ""
    assert len(meldung.sendungen()) == (1 if weg == "orca" else 0)
    assert len(meldung.auto_staende()) == 1
    assert len(meldung.kommentare()) == (1 if weg == "kommentar" else 0)
    if weg == "kommentar":
        assert meldung.kommentare()[0][:3] == ["issue", "comment", "872"]
    meldung.bericht(capsys, FERTIG, stop_hook_active=True, **extra)
    assert len(meldung.sendungen()) == (1 if weg == "orca" else 0)
    assert len(meldung.kommentare()) == (1 if weg == "kommentar" else 0)
    assert len(meldung.auto_staende()) == 1


@pytest.mark.parametrize("marke,text", [
    ("FERTIG", FERTIG),
    ("BLOCKER", "BLOCKER: Zugang fehlt"),
    ("ENTSCHEIDUNG", "ENTSCHEIDUNG: Plan ändert sich"),
], ids=["FERTIG", "BLOCKER", "ENTSCHEIDUNG"])
def test_e710c_drei_marken_gehen_an_den_mini(meldung, capsys, marke, text):
    aus, err = meldung.bericht(capsys, text)
    assert aus == "" and err == ""                            # Erfolg: kein Block, keine Zeile
    assert len(meldung.sendungen()) == 1
    ruf = meldung.sendungen()[0]
    assert ruf[:2] == ["orchestration", "send"]
    assert ruf[ruf.index("--to") + 1] == "orca_session_id:mini-1"
    assert ruf[ruf.index("--subject") + 1] == marke + " ticket-2678 — Meldung, keine Antwort nötig"
    erwartet = "Ergebnis: alles grün\nBelege: https://github.com/o/r/pull/1\nBefunde: keine" if marke == "FERTIG" else text[:400]
    assert ruf[ruf.index("--body") + 1] == erwartet


def test_meldung_an_planer_text(meldung, capsys):
    """E1b Beispiel 2: echter FERTIG-Meldeweg nennt den Planer, nicht den alten Rollennamen."""
    datei = meldung.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nMeldeweg: worker\n", encoding="utf-8")
    aus, err = meldung.bericht(capsys, FERTIG)
    assert aus == "" and err == ""
    kommentare = meldung.kommentar_texte()
    assert len(kommentare) == 1
    assert kommentare[0].startswith("Meldung als Worker-Bericht an den Planer (Beleg-Kopie)\n\n")
    assert "Ergebnis: alles grün" in kommentare[0]
    assert "an den Mini" not in kommentare[0]
    assert meldung.sendungen() == []


@pytest.mark.parametrize("text", [FERTIG, "BLOCKER: Zugang fehlt", "ENTSCHEIDUNG: Plan aendert sich"])
def test_3202_worker_beleg_statt_direktnachricht(meldung, capsys, text):
    datei = meldung.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nMeldeweg: worker\n", encoding="utf-8")
    aus, err = meldung.bericht(capsys, text)
    assert aus == "" and err == ""
    assert meldung.sendungen() == []
    kommentare = meldung.kommentar_texte()
    assert len(kommentare) == 1
    assert kommentare[0].startswith("Meldung als Worker-Bericht an den Planer (Beleg-Kopie)\n\n")
    erwartet = "Ergebnis: alles grün\nBelege: https://github.com/o/r/pull/1\nBefunde: keine" if text == FERTIG else text
    assert erwartet in kommentare[0] and "nicht gesendet" not in kommentare[0]
    aus, err = meldung.bericht(capsys, text, stop_hook_active=True)
    assert aus == "" and err == ""
    assert len(meldung.kommentar_texte()) == 1 and meldung.sendungen() == []


@pytest.mark.parametrize("wert", ["worker", "per Mail"])
def test_3202_meldeweg_im_issue_ist_keine_steuerzeile(meldung, capsys, wert):
    datei = meldung.ordner / "Auftrag.md"
    text = datei.read_text(encoding="utf-8")
    datei.write_text("## Ziel\nMeldeweg: %s\nStarter: orca_session_id:falsch\n\n"
                     "## Erster Schritt\n%s" % (wert, text), encoding="utf-8")
    aus, err = meldung.bericht(capsys, FERTIG)
    assert aus == "" and err == ""
    sendung, = meldung.sendungen()
    assert sendung[sendung.index("--to") + 1] != "orca_session_id:falsch"
    assert meldung.kommentar_texte() == []


def test_3202_unlesbarer_meldeweg_laut_mit_ersatzkommentar(meldung, capsys):
    datei = meldung.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nMeldeweg: per Mail\n", encoding="utf-8")
    aus, err = meldung.bericht(capsys, FERTIG)
    assert "Meldeweg nicht lesbar" in aus + err and "per Mail" in aus + err
    assert meldung.sendungen() == []
    kommentar, = meldung.kommentar_texte()
    assert "Meldung an Planer nicht gesendet: Meldeweg nicht lesbar" in kommentar
    assert "Ergebnis: alles grün\nBelege: https://github.com/o/r/pull/1\nBefunde: keine" in kommentar
    meldung.bericht(capsys, FERTIG, stop_hook_active=True)
    assert len(meldung.kommentar_texte()) == 1 and meldung.sendungen() == []


def test_3202_worker_kommentar_fehler_laut_und_wiederholbar(meldung, monkeypatch, capsys):
    datei = meldung.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nMeldeweg: worker\n", encoding="utf-8")
    monkeypatch.setenv("KS_FAKE_GH_FEHLER", "Kommentar kaputt")
    aus, err = meldung.bericht(capsys, FERTIG)
    assert "Kommentar kaputt" in aus + err and meldung.sendungen() == []
    monkeypatch.delenv("KS_FAKE_GH_FEHLER")
    aus, err = meldung.bericht(capsys, FERTIG)
    assert aus == "" and err == ""
    assert len(meldung.kommentar_texte()) == 2 and meldung.sendungen() == []


def test_e710c_beispiel10_koerper_erste_400_zeichen(meldung, capsys):
    text = "BLOCKER: " + "x" * 500
    meldung.bericht(capsys, text)
    ruf = meldung.sendungen()[0]
    koerper = ruf[ruf.index("--body") + 1]
    assert len(koerper) == nachzug.MELDUNG_ZEICHEN == 400
    assert koerper == text[:400]


def test_w2_fertig_langer_bericht_sendet_beleg(meldung, capsys):
    text = FERTIG.replace("gebaut", "Einleitung " * 100).replace("alles grün", "Ergebnis " * 100)
    meldung.bericht(capsys, text)
    ruf = meldung.sendungen()[0]
    koerper = ruf[ruf.index("--body") + 1]
    assert "Belege: https://github.com/o/r/pull/1" in koerper
    assert "…" in koerper and len(koerper) <= 400
    assert "Einleitung" not in koerper and "Befunde:" not in koerper


@pytest.mark.parametrize("vorne", ["", "C:/ungueltig " + "x" * 200 + ", "])
def test_w2_kuerzung_schuetzt_ersten_gueltigen_verweis(vorne):
    erster = "https://github.com/o/r/issues/1#issuecomment-2"
    zweiter = "https://github.com/" + "o" * 350 + "/r/pull/2"
    text = "FERTIG: x\nErgebnis: " + "x" * 500 + "\nBefunde: keine\nBelege: " + vorne + erster + ", " + zweiter
    _, koerper = nachzug._meldung_teile(None, ".", "FERTIG", text)
    assert erster in koerper and zweiter not in koerper
    assert "C:/ungueltig" not in koerper and "…" in koerper


def test_w2_ueberlanger_erster_verweis_bleibt_ganz():
    link = "https://github.com/" + "o" * 500 + "/r/pull/1"
    text = "FERTIG: x\nErgebnis: gebaut\nBefunde: keine\nBelege: " + link
    _, koerper = nachzug._meldung_teile(None, ".", "FERTIG", text)
    assert koerper == "Ergebnis: …\nBelege: " + link
    assert len(koerper) > 400


@pytest.mark.parametrize("fehlend", [("Ergebnis",), ("Befunde",), ("Ergebnis", "Befunde")])
def test_ungueltiger_beleg_nennt_auch_fehlende_zeilen(meldung, capsys, fehlend):
    # W13-B2 R5, Audit Fund 5: H21 nennt bisher nur den Belegfehler und verschweigt fehlende H20-Zeilen.
    text = "FERTIG: gebaut\n" + "\n".join(
        name + ": ok" for name in ("Ergebnis", "Befunde") if name not in fehlend
    ) + "\nBelege: keine"
    aus, _ = meldung.bericht(capsys, text)
    daten = json.loads(aus)
    assert daten["decision"] == "block"  # H21 unveraendert, keine reine H20-Warnung.
    assert "Belege:" in daten["reason"] and "dauerhaften" in daten["reason"]
    assert "fehlende Zeilen" in daten["reason"]
    assert all(name + ":" in daten["reason"] for name in fehlend)
    assert meldung.sendungen() == [] and meldung.auto_staende() == []


@pytest.mark.parametrize("beleg", ["keine", "C:/beleg.md", "/tmp/beleg.md", "_runtime/beleg.md", "unversioniert.md"])
def test_w2_ungueltiger_beleg_blockt_ohne_versand(meldung, capsys, beleg):
    text = FERTIG.rsplit("Belege:", 1)[0] + "Belege: " + beleg
    aus, _ = meldung.bericht(capsys, text)
    assert "dauerhaften" in json.loads(aus)["reason"]
    assert meldung.sendungen() == []
    aus, _ = meldung.bericht(capsys, text, stop_hook_active=True)    # #3349: kein Block, aber nie still
    assert aus == "" and len(meldung.sendungen()) == 1
    assert "FORMFEHLER" in meldung.sendungen()[0][meldung.sendungen()[0].index("--subject") + 1]


def test_w2_beleg_nur_auf_origin_main(welt):
    commit(welt.mini, "neu.md", "Beleg nur im Zweig")
    assert not nachzug._beleg_gueltig(welt.mini, "neu.md")
    git(welt.mini, "update-ref", "refs/remotes/origin/main", "HEAD")
    assert nachzug._beleg_gueltig(welt.mini, "neu.md")
    assert nachzug._beleg_gueltig(welt.mini, "https://github.com/o/r/blob/main/neu.md")
    assert not nachzug._beleg_gueltig(welt.mini, "temp/neu.md")


@pytest.mark.parametrize("art", ["issues", "pull"])
def test_w2_issue_pr_ohne_netz_oder_git(monkeypatch, art):
    def verboten(*a, **kw):
        pytest.fail("Issue-/PR-Beleg darf keinen Prozess starten")
    monkeypatch.setattr(subprocess, "run", verboten)
    assert nachzug._beleg_gueltig(".", "https://github.com/o/r/" + art + "/42")


def test_w2_beleg_timeout_blockt(meldung, capsys, monkeypatch):
    def haengt(*a, **kw):
        assert kw["timeout"] == 3
        raise subprocess.TimeoutExpired(a[0], kw["timeout"])
    monkeypatch.setattr(subprocess, "run", haengt)
    text = FERTIG.rsplit("Belege:", 1)[0] + "Belege: docs/beleg.md"
    aus, _ = meldung.bericht(capsys, text)
    assert json.loads(aus)["decision"] == "block" and meldung.sendungen() == []


def test_e710c_zwischenstand_sendet_nichts(meldung, capsys):
    aus, err = meldung.bericht(capsys, "ZWISCHENSTAND: Helfer fertig")
    assert aus == "" and err == "" and meldung.sendungen() == []


def test_e710c_doppelsendung_verhindert(meldung, capsys):
    meldung.bericht(capsys, FERTIG)
    aus, err = meldung.bericht(capsys, FERTIG)                # derselbe Bericht
    assert len(meldung.sendungen()) == 1 and aus == "" and err == ""


def test_e710c_zweiter_durchlauf_sendet(meldung, capsys):
    aus, err = meldung.bericht(capsys, FERTIG, stop_hook_active=True)
    assert len(meldung.sendungen()) == 1 and aus == "" and err == ""


def test_e710c_ohne_sitzungs_id_trotzdem_nur_einmal(meldung, capsys):
    meldung.bericht(capsys, FERTIG, session_id=None)
    meldung.bericht(capsys, FERTIG, session_id=None)
    assert len(meldung.sendungen()) == 1                     # der Ordner ist der Schluessel


def test_e710c_fehler_als_block_und_kommentar_am_ticket(tmp_path, monkeypatch, capsys):
    welt = Meldung(tmp_path, monkeypatch, fehler="session_caller_not_live: chat closed")
    aus, _ = welt.bericht(capsys, FERTIG)
    nutz = json.loads(aus)
    assert nutz["decision"] == "block"
    assert nutz["reason"].startswith("Meldung an Planer nicht gesendet: session_caller_not_live")
    assert "Meldung als Kommentar am Ticket: geschrieben" in nutz["reason"]
    aufrufe = welt.kommentare()
    # V7: B′3 E15 ersetzt nur die Namensquelle; kein repo view mehr, Kommentar bleibt gebunden.
    assert all(a[:2] != ["repo", "view"] for a in aufrufe)
    kommentar, = aufrufe
    assert kommentar[:4] == ["issue", "comment", "2678", "--repo"]
    assert kommentar[kommentar.index("--repo") + 1] == "Hans-Henschel/kalter-stern"
    assert "Meldung an Planer nicht gesendet: session_caller_not_live" in kommentar[kommentar.index("--body") + 1]
    assert len(welt.sendungen()) == 1                        # genau ein Versandversuch


def test_e710c_fehler_zweiter_durchlauf_kein_zweiter_kommentar(tmp_path, monkeypatch, capsys):
    welt = Meldung(tmp_path, monkeypatch, fehler="session_caller_not_live: chat closed")
    welt.bericht(capsys, FERTIG)
    aus, err = welt.bericht(capsys, FERTIG, stop_hook_active=True)
    assert aus == ""                                         # kein zweiter Block
    assert len(err.splitlines()) == 1 and "session_caller_not_live" in err
    assert len(welt.sendungen()) == 1
    assert len(welt.kommentar_texte()) == 1


# Audit-Lauf a0a1b7b7fcde, Einwand 1: im zweiten Durchlauf wurde ein erstmals gescheiterter Versand verschluckt.

def test_e710c_marken_block_dann_orca_und_gh_fehler_bleibt_laut(tmp_path, monkeypatch, capsys):
    welt = Meldung(tmp_path, monkeypatch, fehler="session_caller_not_live: chat closed")
    monkeypatch.setenv("KS_FAKE_GH_FEHLER", "HTTP 502")
    aus, _ = welt.bericht(capsys, "Ich habe etwas getan.")
    assert json.loads(aus)["decision"] == "block" and welt.sendungen() == []
    aus, err = welt.bericht(capsys, FERTIG, stop_hook_active=True)
    assert aus == ""                                         # kein erneuter Block
    assert "Meldung an Planer nicht gesendet: session_caller_not_live" in err
    assert "nicht geschrieben (HTTP 502)" in err
    assert len(welt.sendungen()) == 1 and len(welt.kommentar_texte()) == 1
    # weder Versand noch Kommentar gelungen: kein Merker, der naechste Durchlauf versucht es neu
    assert list((tmp_path / "merk").glob("*.meldung.json")) == []
    welt.bericht(capsys, FERTIG, stop_hook_active=True)
    assert len(welt.sendungen()) == 2 and len(welt.kommentar_texte()) == 2


def test_e710c_marken_block_dann_orca_fehler_kommentar_und_laute_zeile(tmp_path, monkeypatch, capsys):
    welt = Meldung(tmp_path, monkeypatch, fehler="session_caller_not_live: chat closed")
    welt.bericht(capsys, "Ich habe etwas getan.")
    aus, err = welt.bericht(capsys, FERTIG, stop_hook_active=True)
    assert aus == ""
    assert "Meldung an Planer nicht gesendet: session_caller_not_live" in err
    assert "Meldung als Kommentar am Ticket: geschrieben" in err
    assert len(welt.kommentar_texte()) == 1 and "Belege: https://github.com/o/r/pull/1" in welt.kommentar_texte()[0]


def test_e710c_hook_fehler_im_zweiten_durchlauf_laut_und_kommentiert(meldung, capsys, monkeypatch):
    def kaputt(*a):
        raise RuntimeError("kaputt")
    monkeypatch.setattr(nachzug, "_orca_senden", kaputt)
    aus, err = meldung.bericht(capsys, FERTIG, stop_hook_active=True)
    assert aus == ""
    assert "Meldung an Planer nicht gesendet: Hook-Fehler RuntimeError: kaputt" in err
    assert len(meldung.kommentar_texte()) == 1 and "Belege: https://github.com/o/r/pull/1" in meldung.kommentar_texte()[0]


# Einwand 2: die Doppel-Sperre gilt je Sitzung und Ergebnis, nicht nur fuer denselben Text.

def test_e710c_nach_kommentar_kein_zweiter_versuch_bei_neuem_text(tmp_path, monkeypatch, capsys):
    welt = Meldung(tmp_path, monkeypatch, fehler="session_caller_not_live: chat closed")
    aus, _ = welt.bericht(capsys, FERTIG)
    assert json.loads(aus)["decision"] == "block"
    aus, err = welt.bericht(capsys, "BLOCKER: Mini nicht erreichbar", stop_hook_active=True)
    assert aus == ""
    assert len(err.splitlines()) == 1 and "Meldung an Planer nicht gesendet: session_caller_not_live" in err
    assert len(welt.sendungen()) == 1
    assert len(welt.kommentar_texte()) == 1 and "Belege: https://github.com/o/r/pull/1" in welt.kommentar_texte()[0]
    # spaeterer, regulaerer Zug mit neuer Meldung: normal gesendet
    monkeypatch.delenv("KS_FAKE_ORCA_FEHLER")
    aus, err = welt.bericht(capsys, "BLOCKER: Zugang fehlt")
    assert aus == "" and err == "" and len(welt.sendungen()) == 2


@pytest.mark.parametrize("zwischenzug", ["Ich habe etwas getan.", "ZWISCHENSTAND: x"], ids=["markenlos", "zwischen"])
def test_e710c_sperre_endet_mit_dem_naechsten_regulaeren_zug(tmp_path, monkeypatch, capsys, zwischenzug):
    welt = Meldung(tmp_path, monkeypatch, fehler="session_caller_not_live: chat closed")
    welt.bericht(capsys, FERTIG)
    monkeypatch.delenv("KS_FAKE_ORCA_FEHLER")
    welt.bericht(capsys, zwischenzug)                        # neuer Zug, noch ohne Meldung
    aus, err = welt.bericht(capsys, "BLOCKER: Zugang fehlt", stop_hook_active=True)
    assert aus == "" and err == "" and len(welt.sendungen()) == 2


def test_e710c_ohne_starter_zeile_nur_eine_zeile_kein_block(tmp_path, monkeypatch, capsys):
    welt = Meldung(tmp_path, monkeypatch, starter=None)
    aus, err = welt.bericht(capsys, FERTIG)
    assert aus == "" and welt.sendungen() == []
    assert err.strip() == "kein Starter: — Meldung nicht gesendet"


def test_e710c_starter_ohne_kennung_meldet_laut(tmp_path, monkeypatch, capsys):
    welt = Meldung(tmp_path, monkeypatch, starter="")
    aus, _ = welt.bericht(capsys, FERTIG)
    assert json.loads(aus)["reason"].startswith(
        "Meldung an Planer nicht gesendet: Starter: ohne Kennung in Auftrag.md")
    assert welt.sendungen() == [] and len(welt.kommentar_texte()) == 1


def test_e710c_merkfehler_wird_gemeldet_nicht_still(meldung, capsys, monkeypatch):
    monkeypatch.setattr(nachzug, "_merk_schreiben", lambda *a: False)
    aus, err = meldung.bericht(capsys, FERTIG)
    assert len(meldung.sendungen()) == 1 and aus == ""
    assert "Merker nicht geschrieben" in err


# --- #3349: Meldung nie still (Belege als Liste, Formfehler im zweiten Durchlauf) ---------------------------------

FERTIG_LISTE = ("FERTIG: gebaut\nErgebnis: alles gruen\nBefunde: keine\nBelege:\n"
                "- https://github.com/Hans-Henschel/kalter-stern/pull/3326\n"
                "  * https://github.com/Hans-Henschel/kalter-stern/issues/3187#issuecomment-1\n")
FERTIG_OHNE_BELEG = "FERTIG: gebaut\nErgebnis: alles gruen\nBefunde: keine\nBelege:\n- nichts Dauerhaftes\n"


def test_3349_belege_als_liste_werden_angenommen_und_gesendet(meldung, capsys):
    aus, err = meldung.bericht(capsys, FERTIG_LISTE)
    assert aus == "" and err == ""                            # kein Block, keine Zeile
    ruf, = meldung.sendungen()
    koerper = ruf[ruf.index("--body") + 1]
    assert ("Belege: https://github.com/Hans-Henschel/kalter-stern/pull/3326, "
            "https://github.com/Hans-Henschel/kalter-stern/issues/3187#issuecomment-1") in koerper


def test_3349_bericht_feld_liste_einzeilig_und_grenzen():
    assert nachzug._bericht_feld("Belege: a\nBefunde: b", "Belege") == "a"
    assert nachzug._bericht_feld("Belege: a\n- b\n+ c\n\n- d", "Belege") == "a; b; c"
    assert nachzug._bericht_feld("Belege:\n- a\nBefunde: x\n- y", "Belege") == "a"
    assert nachzug._beleg_eintraege("a; b, c") == ["a", "b", "c"]


def test_3349_formfehler_zweiter_durchlauf_nachricht_kommentar_zeile(meldung, capsys):
    aus, _ = meldung.bericht(capsys, FERTIG_OHNE_BELEG)       # erster Durchlauf: Block, nichts gesendet
    assert json.loads(aus)["decision"] == "block" and meldung.sendungen() == []
    aus, err = meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    assert aus == ""                                          # kein zweiter Block
    ruf, = meldung.sendungen()
    assert ruf[ruf.index("--subject") + 1].startswith("FERTIG ticket-2678 FORMFEHLER")
    koerper = ruf[ruf.index("--body") + 1]
    assert koerper.startswith("WARNUNG Formfehler") and "nichts Dauerhaftes" in koerper
    kommentar, = meldung.kommentar_texte()
    assert "WARNUNG" in kommentar and "nichts Dauerhaftes" in kommentar
    assert err.count("\n") == 1 and "zugestellt" in err and "Belege:" in err
    aus, err = meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    assert "schon zugestellt" in err and len(meldung.sendungen()) == 1 and len(meldung.kommentar_texte()) == 1


def test_3349_formfehler_fehlende_pflichtzeilen_rohtext_gekuerzt_sichtbar(meldung, capsys):
    text = "FERTIG: " + "x" * 600
    aus, err = meldung.bericht(capsys, text, stop_hook_active=True)
    # W13-B2 H20: auch der zweite Durchlauf meldet nur, kein decision/additionalContext.
    assert set(json.loads(aus)) == {"systemMessage"} and "Ergebnis:" in err
    koerper = meldung.sendungen()[0][meldung.sendungen()[0].index("--body") + 1]
    assert "x" * 390 in koerper and "x" * 401 not in koerper and "gekuerzt auf 400" in koerper
    kommentar, = meldung.kommentar_texte()                    # Einwand A: Kommentar traegt den vollen Rohtext
    assert "x" * 600 in kommentar and "gekuerzt" not in kommentar


def test_3349_kennung_aus_volltext_gleiche_ersten_400_zeichen_beide_zugestellt(meldung, capsys):
    kopf = "FERTIG: " + "y" * 500
    meldung.bericht(capsys, kopf + " ende-eins", stop_hook_active=True)
    meldung.bericht(capsys, kopf + " ende-zwei", stop_hook_active=True)
    assert len(meldung.sendungen()) == 2 and len(meldung.kommentar_texte()) == 2


def test_3349_merker_je_zustellweg_nur_der_offene_weg_wird_wiederholt(meldung, monkeypatch, capsys):
    monkeypatch.setenv("KS_FAKE_ORCA_FEHLER", "orca kaputt")
    aus, err = meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    assert "NICHT gesendet (orca kaputt)" in err and "Kommentar am Ticket: geschrieben" in err
    assert len(meldung.kommentar_texte()) == 1
    monkeypatch.delenv("KS_FAKE_ORCA_FEHLER")
    vorher = len(meldung.sendungen())
    aus, err = meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    assert "Orca: gesendet" in err and "Kommentar am Ticket: schon geschrieben" in err
    assert len(meldung.kommentar_texte()) == 1                # nicht doppelt kommentiert
    assert len(meldung.sendungen()) == vorher + 1
    aus, err = meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    assert "schon zugestellt" in err and len(meldung.sendungen()) == vorher + 1


def test_3349_meldeweg_lesefehler_nicht_hinter_schon_zugestellt_verschluckt(meldung, monkeypatch, capsys):
    monkeypatch.setenv("KS_FAKE_ORCA_FEHLER", "orca kaputt")
    meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)   # Kommentar gemerkt, Orca nicht
    monkeypatch.delenv("KS_FAKE_ORCA_FEHLER")
    vorher = len(meldung.sendungen())

    def kaputt(_ordner):
        raise OSError("weg kaputt")
    monkeypatch.setattr(nachzug, "_meldeweg", kaputt)
    aus, err = meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    assert aus == "" and "schon zugestellt" not in err
    assert "Orca: nicht gesendet (Meldeweg nicht lesbar: weg kaputt)" in err
    assert "Kommentar am Ticket: schon geschrieben" in err
    assert len(meldung.kommentar_texte()) == 1 and len(meldung.sendungen()) == vorher


def test_3349_liste_nur_fuer_belege_befunde_bleibt_rest_der_zeile():
    text = "Befunde: keine\n- a\n- b\nErgebnis: ok\n* c\nBelege:\n- x"
    assert nachzug._bericht_feld(text, "Befunde") == "keine"
    assert nachzug._bericht_feld(text, "Ergebnis") == "ok"
    assert nachzug._bericht_feld(text, "Belege") == "x"


def test_3349_formfehler_orca_fehler_bleibt_laut_kommentar_steht(tmp_path, monkeypatch, capsys):
    welt = Meldung(tmp_path, monkeypatch, fehler="session_caller_not_live")
    aus, err = welt.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    assert aus == "" and "NICHT gesendet (session_caller_not_live)" in err
    assert "Kommentar am Ticket: geschrieben" in err and len(welt.kommentar_texte()) == 1


def test_3349_formfehler_nichts_zugestellt_ist_laut(tmp_path, monkeypatch, capsys):
    welt = Meldung(tmp_path, monkeypatch, fehler="orca kaputt")
    monkeypatch.setenv("KS_FAKE_GH_FEHLER", "HTTP 502")
    aus, err = welt.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    assert aus == "" and "NICHT ZUGESTELLT" in err and "orca kaputt" in err and "HTTP 502" in err


def test_3349_formfehler_legacy_ohne_starter_nur_zeile(tmp_path, monkeypatch, capsys):
    welt = Meldung(tmp_path, monkeypatch, starter=None)
    aus, err = welt.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    # #4403 Entscheid B: auch ohne Starter wird das Eltern gelesen; nur dessen 404 erlaubt Legacy.
    # V7: B′3 E15 braucht kein repo view; parent liefert weiter 404 ohne Versandspur.
    assert aus == "" and err.startswith("kein Starter:") and welt.sendungen() == []
    assert welt.kommentare() == []
    assert welt.kommentar_texte() == []


def test_3349_zweiter_durchlauf_ohne_marke_zeile_ohne_nachricht(meldung, capsys):
    aus, err = meldung.bericht(capsys, "Ich habe etwas getan.", stop_hook_active=True)
    assert aus == "" and "ohne Marke" in err and err.count("\n") == 1
    assert meldung.sendungen() == [] and meldung.kommentare() == []


# --- E7.10c: Orca-Kopfzeile loest die Angebots-Zeile aus -------------------------------------------------------

ORCA_POST = ("\u2500\u2500\u2500\u2500 From: ORCA_SESSION_ID:mini-1 (status) \u2500\u2500\u2500\u2500 Subject: FERTIG ticket-2678"
             " — Meldung, keine Antwort nötig\n\nFERTIG: gebaut\nErgebnis: alles grün\n")


def test_e710c_orca_kopf_loest_angebote_aus(angebote_welt, capsys):
    ctx = melden(angebote_welt, ORCA_POST, capsys)
    assert ctx == "Angebot fällig (schließen): #11"
    assert angebote_welt.aufrufe == [("1851", True)]


def test_e710c_gewoehnliche_eingabe_mit_kopf_im_text_loest_nichts_aus(angebote_welt, capsys):
    for eingabe in ("bitte erklaeren: \u2500\u2500\u2500\u2500 From: ORCA_SESSION_ID:x\nRest",
                    "From: ORCA_SESSION_ID:mini-1 ohne Striche",
                    "  \u2500\u2500\u2500\u2500 From: ORCA_SESSION_ID:mini-1 eingerueckt"):
        assert melden(angebote_welt, eingabe, capsys) is None
    assert angebote_welt.aufrufe == [] and not angebote_welt.log.exists()


def test_e710c_orca_kopf_nur_bei_rolle_mini(welt, tmp_path, monkeypatch, capsys):
    import ticket_sitzung
    monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / "rt"))
    aufrufe = []
    monkeypatch.setattr(ticket_sitzung, "_lage_text", lambda nr, angebote=False, nachmerken=None, spur=None: aufrufe.append(nr) or ("x", None))
    (welt.mini / "Auftrag.md").write_text(ROLLE_TICKET, encoding="utf-8")
    nachzug._lesen_und_melden({"cwd": str(welt.mini), "session_id": "s1", "prompt": ORCA_POST})
    # #5594 L2: keine Angebote; die Ausgabe ist allein der Hinweis zu Zugbeginn.
    assert kontext(capsys.readouterr().out.strip()) == nachzug.STILLER_HINWEIS and aufrufe == []

# W2 #3189: entfernte bzw. umbenannte Test-IDs sind im Commit per Test-entfernt abgemeldet (E3 Leser, E4 Halt-Spur, E2 dauerhafter Beleg).


# --- GL-31 (Ticket #4046): Meldeweg `kommentar` -----------------------------------------------------------
# Rueckweg der Fern-Sitzung: voller Bericht als Uebergabe-Kommentar am Starter-Ticket statt
# `orchestration send` (scheitert am Fern-Host, M1a). Nur die Systemgrenzen (orca/gh) sind ersetzt.

def _kommentar_weg(welt, starter_ticket="872"):
    datei = welt.ordner / "Auftrag.md"
    zusatz = "\nMeldeweg: kommentar\n" if starter_ticket is None else (
        "\nStarter-Ticket: #%s\nMeldeweg: kommentar\n" % starter_ticket)
    datei.write_text(datei.read_text(encoding="utf-8") + zusatz, encoding="utf-8")


def _issue_kommentare(welt):
    return [k for k in welt.kommentare() if k[:2] == ["issue", "comment"]]


def test_meldung_kommentar_an_starter_ticket(meldung, capsys):
    """T9: kein `orchestration send`; ein Kommentar an #872 mit Uebergabe-Kopf; Merker, zweiter Lauf sendet nicht."""
    _kommentar_weg(meldung)
    aus, err = meldung.bericht(capsys, FERTIG)
    # #4403 F9: Starter-Ticket ohne Eltern-Aufruf
    assert aus == "" and err == ""
    assert meldung.sendungen() == []
    kommentare = _issue_kommentare(meldung)
    assert len(kommentare) == 1 and kommentare[0][2] == "872"
    assert [a[2] for a in meldung.auto_staende()] == ["2678"]       # #5107: ein Abschluss-Stand am EIGENEN Ticket
    erste = kommentare[0][kommentare[0].index("--body") + 1].split("\n", 1)[0]
    assert erste.startswith("Übergabe von ticket-2678 (") and "an ticket-872: FERTIG" in erste, erste
    meldung.bericht(capsys, FERTIG)
    assert len(_issue_kommentare(meldung)) == 1 and meldung.sendungen() == []


def test_meldung_kommentar_ohne_starter_ticket_laut(meldung, capsys):
    """T10: `kommentar` ohne `Starter-Ticket:`: Kommentar am eigenen Ticket mit `kein Weckruf`, Zeile laut."""
    _kommentar_weg(meldung, None)
    aus, err = meldung.bericht(capsys, FERTIG)
    assert meldung.sendungen() == []
    kommentar, = _issue_kommentare(meldung)
    assert kommentar[2] == "2678"
    assert "kein Weckruf: Starter-Ticket unbekannt" in kommentar[kommentar.index("--body") + 1]
    assert "kein Weckruf" in aus + err                       # laut, nicht still


def test_meldung_kommentar_fehler_laut_und_wiederholbar(meldung, monkeypatch, capsys):
    _kommentar_weg(meldung)
    monkeypatch.setenv("KS_FAKE_GH_FEHLER", "Kommentar kaputt")
    aus, err = meldung.bericht(capsys, FERTIG)
    assert "Kommentar kaputt" in aus + err and meldung.sendungen() == []
    monkeypatch.delenv("KS_FAKE_GH_FEHLER")
    aus, err = meldung.bericht(capsys, FERTIG)
    # #4403 F9: Starter-Ticket ohne Eltern-Aufruf
    assert aus == "" and err == ""
    assert any(k[2] == "872" for k in _issue_kommentare(meldung))


def test_formfehler_meldung_kommentar(meldung, capsys):
    """T11: dieselben Zusagen fuer `_formfehler_melden()`: Kommentar an #872, kein `orchestration send`."""
    _kommentar_weg(meldung)
    aus, err = meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    assert meldung.sendungen() == []
    kommentare = [k for k in _issue_kommentare(meldung) if k[2] == "872"]
    assert len(kommentare) == 1
    assert kommentare[0][kommentare[0].index("--body") + 1].startswith("Übergabe von ticket-2678 (")
    assert "Meldeweg kommentar" in err and "NICHT ZUGESTELLT" not in err
    meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    assert len([k for k in _issue_kommentare(meldung) if k[2] == "872"]) == 1


def test_meldeweg_worker_altbestand_unveraendert(meldung, capsys):
    """T12: `worker` bleibt lesbar, `kommentar` ist neu, jeder andere Wert bleibt ein lauter Fehler
    (die Altfaelle laufen weiter in `test_3202_worker_beleg_statt_direktnachricht` und
    `test_3202_unlesbarer_meldeweg_laut_mit_ersatzkommentar`, unveraendert)."""
    datei = meldung.ordner / "Auftrag.md"
    basis = datei.read_text(encoding="utf-8")
    for wert, erwartet in (("worker", "worker"), ("kommentar", "kommentar")):
        datei.write_text(basis + "\nMeldeweg: %s\n" % wert, encoding="utf-8")
        assert nachzug._meldeweg(meldung.ordner) == erwartet
    datei.write_text(basis + "\nMeldeweg: per Mail\n", encoding="utf-8")
    with pytest.raises(ValueError):
        nachzug._meldeweg(meldung.ordner)


def test_fertig_kommentar_traegt_volle_befunde(meldung, capsys):
    """T19: voller Ergebnis- und Befundtext ohne `…`-Kuerzung im Kommentar; der Orca-Weg bleibt gekuerzt."""
    lang = ("FERTIG: x\nErgebnis: " + "Ergebnis " * 100 + "\nBefunde: " + "Befund " * 100
            + "\nBelege: https://github.com/o/r/pull/1")
    _kommentar_weg(meldung)
    meldung.bericht(capsys, lang)
    kommentar, = _issue_kommentare(meldung)
    koerper = kommentar[kommentar.index("--body") + 1]
    assert "Befunde: " + "Befund " * 99 + "Befund" in koerper
    rumpf = koerper.partition("\n\n")[2].partition("\n\n")[2]   # alles nach Kopf und Betreff
    assert ("Ergebnis: " + "Ergebnis " * 99 + "Ergebnis") in rumpf and "…" not in rumpf
    # Begruendung (#4046): der Uebergabe-Kopf traegt seit GL-31 den SICHTBAREN Kuerzungsvermerk „…“ bei
    # langem Kurztext (Grenze herzschlag.VORSCHAU_ZEICHEN); die stille-Kuerzung-Pruefung gilt weiter im Rumpf.
    assert len(koerper) > nachzug.MELDUNG_ZEICHEN


def test_fuellstand_meldung_kommentar_an_starter_ticket(meldung, monkeypatch):
    """T15: Fuellstand-Hook bei `kommentar`: Kommentar an #872 statt `orchestration send`; zweiter Lauf
    desselben Zustands sendet nicht; Kommentar-Fehler -> `versand: offen`; `worker`/ohne Zeile gehen
    mit Starter-Ticket ebenfalls als Kommentar (#4281: absichtliche Umstellung des Rueckwegs)."""
    def lauf(zeit, prozent=70):
        daten = dict(cwd=str(meldung.ordner), session_id="probe", last_assistant_message="ZWISCHENSTAND: x")
        nachzug._fuellstand_verarbeiten(daten, (prozent * 10, 1000, prozent, zeit))

    def stand():
        return json.loads(Path(nachzug._fuellstand_pfad("probe", str(meldung.ordner))).read_text())

    _kommentar_weg(meldung)
    lauf(1000)
    kommentar, = _issue_kommentare(meldung)
    assert kommentar[2] == "872" and meldung.sendungen() == []
    koerper = kommentar[kommentar.index("--body") + 1]
    assert koerper.split("\n", 1)[0].startswith("Übergabe von ticket-2678 (")
    assert "KONTEXT" in koerper and "Füllstand" in koerper
    assert stand()["versand"] == "erledigt"
    lauf(1100)
    assert len(_issue_kommentare(meldung)) == 1                   # kein zweiter Versand
    lauf(1200, 20)                                                # unter Schwelle: Zustand zurueck
    monkeypatch.setenv("KS_FAKE_GH_FEHLER", "Kommentar kaputt")
    lauf(1300)
    assert stand()["versand"] == "offen"
    monkeypatch.delenv("KS_FAKE_GH_FEHLER")
    datei = meldung.ordner / "Auftrag.md"
    zeit = 1400
    for wert in ("worker", None):
        zeit += 100
        lauf(zeit, 20)                                            # unter Schwelle: Zustand zurueck
        text = datei.read_text(encoding="utf-8")
        datei.write_text(text.replace("Meldeweg: kommentar", "Meldeweg: worker")
                         if wert else text.replace("Meldeweg: worker\n", ""), encoding="utf-8")
        vorher = len(_issue_kommentare(meldung))
        zeit += 100
        lauf(zeit)
        # #4281: bekanntes Starter-Ticket schlaegt den alten Direktweg, auch beim Worker-Fuellstand.
        assert meldung.sendungen() == []
        assert len(_issue_kommentare(meldung)) == vorher + 1
        assert _issue_kommentare(meldung)[-1][2] == "872"


def _starter_ticket_ohne_meldeweg(welt, nr="1839"):
    datei = welt.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + f"\nStarter-Ticket: #{nr}\n", encoding="utf-8")


@pytest.mark.parametrize("text,marke", [(FERTIG, "FERTIG"), ("BLOCKER: Zugang fehlt", "BLOCKER")])
def test_melde_weg_kommentar_ohne_meldeweg_zeile(meldung, capsys, text, marke):
    # Fehler: lokale Kinder mit Starter-Ticket versenden noch an die feste Kennung.
    _starter_ticket_ohne_meldeweg(meldung)
    meldung.bericht(capsys, text)
    assert meldung.sendungen() == []
    kommentar, = _issue_kommentare(meldung)
    assert kommentar[2] == "1839"
    assert f"an ticket-1839: {marke}" in kommentar[kommentar.index("--body") + 1].splitlines()[0]


def test_melde_weg_formfehler_und_fuellstand_kommentar(meldung, capsys):
    # Fehler: beide Nebenwege senden ohne Meldeweg-Zeile an den alten Starter-Chat.
    _starter_ticket_ohne_meldeweg(meldung)
    meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    nachzug._fuellstand_verarbeiten(
        dict(cwd=str(meldung.ordner), session_id="probe", last_assistant_message="ZWISCHENSTAND: x"),
        (700, 1000, 70, 1000))
    assert meldung.sendungen() == []
    kommentare = _issue_kommentare(meldung)
    assert [k[2] for k in kommentare] == ["1839", "1839"]
    koepfe = [k[k.index("--body") + 1].splitlines()[0] for k in kommentare]
    assert "FORMFEHLER" in koepfe[0] and "KONTEXT" in koepfe[1]
    assert all("an ticket-1839:" in k for k in koepfe)


def test_melde_weg_fuellstand_worker_mit_starter_ticket_kommentar(meldung, capsys):
    # Fehler: Worker-Fuellstand faellt trotz Starter-Ticket in den Direktversand.
    _starter_ticket_ohne_meldeweg(meldung, "872")
    datei = meldung.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "Meldeweg: worker\n", encoding="utf-8")
    meldung.bericht(capsys, FERTIG)
    beleg, = _issue_kommentare(meldung)
    assert beleg[2] == "2678"  # Worker-Bericht bleibt eine einzige Beleg-Kopie.
    nachzug._fuellstand_verarbeiten(
        dict(cwd=str(meldung.ordner), session_id="probe", last_assistant_message="ZWISCHENSTAND: x"),
        (700, 1000, 70, 1000))
    assert meldung.sendungen() == []
    beleg, kontext = _issue_kommentare(meldung)
    assert kontext[2] == "872"
    assert "an ticket-872: KONTEXT" in kontext[kontext.index("--body") + 1].splitlines()[0]


def test_melde_weg_ohne_starter_ticket_direkt(meldung, capsys):
    # Schutz: ohne Ticket-Ziel bleibt die direkte Meldung sichtbar.
    meldung.bericht(capsys, FERTIG)
    sendung, = meldung.sendungen()
    assert sendung[sendung.index("--to") + 1] == "orca_session_id:mini-1"
    assert _issue_kommentare(meldung) == []


def test_melde_weg_kind_fertig_nach_neustart_erreicht_neuen_chat(meldung, tmp_path, monkeypatch, capsys):
    # Beispiel 1 als Kette; nur Fremd-CLI/Netz werden ersetzt, nicht die Ziel-Auswahl.
    import herzschlag as hz
    _starter_ticket_ohne_meldeweg(meldung)
    meldung.bericht(capsys, FERTIG)
    assert meldung.sendungen() == []
    kommentar, = _issue_kommentare(meldung)
    eltern = tmp_path / "1839"
    eltern.mkdir()
    (eltern / "Auftrag.md").write_text("Alt-Chat: orca_session_id:s-alt\n", encoding="utf-8")
    monkeypatch.setenv("KS_WORKTREES_ROOT", str(tmp_path))
    monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
    for key, wert in {"KS_ISSUE": kommentar[2], "KS_KOMMENTAR_ID": "111",
                      "KS_KOMMENTAR_URL": "https://github.com/o/r/issues/1839#issuecomment-111",
                      "KS_KOMMENTAR_ZEIT": "2026-12-01T12:00:00Z", "KS_AUTOR": "kind",
                      "KS_KOMMENTAR_TEXT": kommentar[kommentar.index("--body") + 1]}.items():
        monkeypatch.setenv(key, wert)
    from types import SimpleNamespace
    sendungen = []
    def lauf(befehl, sekunden, was):
        if befehl[1:3] == ["agent", "list"]:
            return SimpleNamespace(stdout=json.dumps({"agents": [
                {"orcaSessionId": "s-alt", "state": "done", "updatedAt": 99},
                {"orcaSessionId": "s-neu", "state": "done", "updatedAt": 1}]}))
        sendungen.append(befehl)
        return SimpleNamespace(stdout="")
    monkeypatch.setenv("KS_ORCA_BIN", json.dumps(["fixture-orca"]))
    monkeypatch.setattr(hz, "_lauf", lauf)
    assert hz.main(["ereignis"]) == 0
    sendung, = sendungen
    assert sendung[sendung.index("--to") + 1] == "orca_session_id:s-neu"
    assert "FERTIG" in sendung[sendung.index("--subject") + 1]


def test_gl31_uebergabe_kopf_kuerzt_mit_vermerk(meldung, capsys):
    """GL-31/#4046: langer Kurztext wird in der Uebergabe-Kopfzeile sichtbar mit „…" gekuerzt (nie still,
    Kern „keine stillen Limits"); der volle Bericht steht im Kommentar-Rumpf. Grenze folgt
    herzschlag.VORSCHAU_ZEICHEN (100): die Vorschau zeigt ohnehin nur die erste Zeile bis dahin."""
    ergebnis = "E" * 150
    text = "FERTIG: gebaut\nErgebnis: %s\nBefunde: keine\nBelege: https://github.com/o/r/pull/1" % ergebnis
    _kommentar_weg(meldung)
    aus, err = meldung.bericht(capsys, text)
    # #4403 F9: Starter-Ticket ohne Eltern-Aufruf
    assert aus == "" and err == ""
    assert meldung.sendungen() == []
    kommentar, = _issue_kommentare(meldung)
    koerper = kommentar[kommentar.index("--body") + 1]
    kopf = koerper.split("\n", 1)[0]
    assert "an ticket-872: FERTIG" in kopf
    kurz_teil = kopf.rpartition(" — ")[2]
    assert kurz_teil == "E" * 99 + "…"          # sichtbarer Kuerzungsvermerk, nie still geschnitten
    assert len(kurz_teil) == 100
    assert ("Ergebnis: " + ergebnis) in koerper          # voller Text im Rumpf, nicht nur im Kopf


# V-1: Systemgrenzen gh/Orca nachgebaut; Zielwahl und Grammatik bleiben echt.
def test_5442_planer_zeile_lesen():
    for text in ("> Planer: #12", "    Planer: #12", "```\nPlaner: #12\n```",
                 "~~~python\nPlaner: #12\n~~~", "```\n~~~\nPlaner: #12\n```", "\tPlaner: #12"):
        assert nachzug.planer_lesen(text) == (None, None)
    assert nachzug.planer_lesen("Daten\nPlaner: #12\n") == ("12", None)
    # Nur #-Angaben sind Steuerzeilen; Prosa wird im Runde-5-Test gesondert geprueft.
    for text in ("Planer: #0", "Planer: #-2", "Planer: #x", "Planer: #12\nPlaner: #12"):
        nummer, grund = nachzug.planer_lesen(text)
        assert nummer is None and grund


def _5442_ordner(tmp_path, text):
    ordner = tmp_path / "5442"
    ordner.mkdir(exist_ok=True)
    (ordner / "Auftrag.md").write_text(text, encoding="utf-8")
    return ordner


def test_5442_melde_ziel_oertliche_planer_zeile_ohne_gh(tmp_path, monkeypatch):
    # Fehler vor Bau: trotz belegtem Planer wird der Starter gewaehlt.
    ordner = _5442_ordner(tmp_path, ROLLE_TICKET + "Starter-Ticket: #872\nPlaner: #5136\n")
    def kein_netz(*a, **k):
        pytest.fail("oertliche Planer-Zeile darf gh nicht fragen")
    monkeypatch.setattr(nachzug.subprocess, "run", kein_netz)
    assert nachzug._melde_ziel(ordner, ordner) == ("5136", "Planer (örtlich)", None)


def _5442_gh(monkeypatch, antworten):
    from types import SimpleNamespace
    import welle_merge
    calls = []
    monkeypatch.setattr(welle_merge, "_gh_befehl", lambda: ["fake-gh"])
    monkeypatch.setattr(nachzug, "_bau_repo", lambda *a: "o/r")
    def run(args, **kw):
        calls.append(args)
        assert 0 < kw["timeout"] <= nachzug.ELTERN_SEKUNDEN
        antwort = antworten[len(calls) - 1]
        if isinstance(antwort, Exception):
            raise antwort
        return SimpleNamespace(returncode=0, stdout=json.dumps(antwort))
    monkeypatch.setattr(nachzug.subprocess, "run", run)
    return calls


def test_5442_melde_ziel_fehlende_zeile_liest_github(tmp_path, monkeypatch):
    ordner = _5442_ordner(tmp_path, ROLLE_TICKET + "Starter-Ticket: #872\n")
    _5442_gh(monkeypatch, [{"body": "Planer: #5136"}, {"state": "OPEN"}])
    assert nachzug._melde_ziel(ordner, ordner) == ("5136", "Planer (GitHub)", None)


@pytest.mark.parametrize("quelle", ["ungueltig", "mehrfach", "lesefehler", "geschlossen"])
def test_5442_melde_ziel_ungueltig_mehrfach_lesefehler_geschlossen_laut(tmp_path, monkeypatch, quelle):
    zeile = {"ungueltig": "Planer: #x\n", "mehrfach": "Planer: #1\nPlaner: #2\n"}.get(quelle, "")
    ordner = _5442_ordner(tmp_path, ROLLE_TICKET + "Starter-Ticket: #872\n" + zeile)
    _5442_gh(monkeypatch, [OSError("Lesung kaputt")] if quelle == "lesefehler" else
             [{"body": "Planer: #5136"}, {"state": "CLOSED"}])
    ziel, quelle_ist, grund = nachzug._melde_ziel(ordner, ordner)
    assert ziel is None and quelle_ist == "Lesefehler" and grund


@pytest.mark.parametrize("rolle", [ROLLE_MINI, "## Rolle\nManager: Du leitest.\n\n## Erster Schritt\nx\n"])
def test_5442_planer_ordner_meldet_an_starter(tmp_path, monkeypatch, rolle):
    ordner = _5442_ordner(tmp_path, rolle + "Starter-Ticket: #867\nPlaner: ungueltig\n")
    assert nachzug._melde_ziel(ordner, ordner) == ("867", "Starter-Ticket", None)


@pytest.mark.parametrize("art", ["FERTIG", "FORMFEHLER", "PFLICHTZEILEN", "KONTEXT"])
def test_5442_planer_vor_worker_altweg(meldung, monkeypatch, capsys, art):
    _kommentar_weg(meldung)
    datei = meldung.ordner / "Auftrag.md"
    text = datei.read_text(encoding="utf-8").replace("Meldeweg: kommentar", "Meldeweg: worker")
    datei.write_text(text + "\nPlaner: #5136\n", encoding="utf-8")
    if art == "FERTIG":
        meldung.bericht(capsys, FERTIG)
    elif art == "FORMFEHLER":
        meldung.bericht(capsys, FERTIG_OHNE_BELEG, stop_hook_active=True)
    elif art == "PFLICHTZEILEN":     # W13-B2: fehlende FERTIG-Zeilen gehen schon im ersten Stop hinaus
        meldung.bericht(capsys, "FERTIG: alles gebaut")
    else:
        nachzug._fuellstand_verarbeiten(
            dict(cwd=str(meldung.ordner), session_id="probe", last_assistant_message="ZWISCHENSTAND: x"),
            (700, 1000, 70, 1000))
    kommentar, = _issue_kommentare(meldung)
    assert kommentar[2] == "5136"
    assert f"an ticket-5136: {art if art == 'KONTEXT' else 'FERTIG'}" in kommentar[kommentar.index("--body") + 1]
    assert meldung.sendungen() == []


@pytest.mark.parametrize("starter", [True, False])
def test_5442_ohne_ticketnummer_bleibt_starterweg(tmp_path, monkeypatch, starter):
    # Fehler: fehlende eigene Nummer verhindert die rein lokale Starter-Zustellung.
    ordner = tmp_path / "ohne-nummer"
    ordner.mkdir()
    (ordner / "Auftrag.md").write_text(ROLLE_TICKET + ("Starter-Ticket: #872\n" if starter else ""), encoding="utf-8")
    def kein_netz(*a, **kw):
        pytest.fail("ohne eigene Nummer keine GitHub-Lesung")
    monkeypatch.setattr(nachzug.subprocess, "run", kein_netz)
    ziel, quelle, grund = nachzug._melde_ziel(ordner, ordner)
    if starter:
        assert (ziel, quelle, grund) == ("872", "Starter-Ticket", None)
    else:
        assert ziel is None and quelle == "Lesefehler" and "keine Ticket-Nummer" in grund


# --- #6418 AB-1: volle Bilanz unter dem Abschluss-Stand -----------------------------------------------------------
# Testgrenze: faengt Kuerzung/Veraenderung, Aufruf-Laenge und Doppel-Kommentare; nicht die echte GitHub-Annahme.

def _ab1_text(meldung, stand):
    return stand[stand.index("--body") + 1]


def test_ab1_bilanz_zeichengleich_abgelegt_und_abgetrennt(meldung, capsys):
    import wartet_marke
    text = FERTIG + "\n\n  eingerückt  \n> Zitat\n\n- Punkt — ä\n"
    meldung.bericht(capsys, text)
    staende = meldung.auto_staende()
    assert len(staende) == 1
    koerper = _ab1_text(meldung, staende[0])
    assert "\n<!-- ks-bilanz ticket-2678 -->\n> FERTIG: gebaut  \n" in koerper
    stand, bilanz = wartet_marke.bilanz_abtrennen(koerper.replace("\n", "\r\n"))
    assert bilanz == text
    assert "ks-bilanz" not in stand and "Wartet auf Hans: Nichts" in stand


def test_ab1_lange_bilanz_geht_durch_zu_lange_meldet_laut(meldung, capsys):
    import wartet_marke
    lang = FERTIG + "\n" + "x" * 40000
    aus, _ = meldung.bericht(capsys, lang)
    assert aus == ""
    assert wartet_marke.bilanz_abtrennen(_ab1_text(meldung, meldung.auto_staende()[0]))[1] == lang
    aus, err = meldung.bericht(capsys, FERTIG + "\n" + "y" * 70000, session_id="s-ab1-lang")
    koerper = _ab1_text(meldung, meldung.auto_staende()[1])
    assert "ks-bilanz" not in koerper and "yyyy" not in koerper
    assert re.search(r"\nBilanz: fehlt hier, 7\d{4} Zeichen, eigene Obergrenze 65536", koerper)
    block = json.loads(aus)
    assert block["decision"] == "block" and "ohne Bilanz" in block["reason"]


def test_ab1_merker_rechnet_ueber_stand_und_bilanz(meldung, capsys):
    meldung.bericht(capsys, FERTIG + "\nerste Fassung")
    meldung.bericht(capsys, FERTIG + "\nerste Fassung")
    assert len(meldung.auto_staende()) == 1
    meldung.bericht(capsys, FERTIG + "\nzweite Fassung")
    assert len(meldung.auto_staende()) == 2


def test_ab1_nachgereichte_marke_behaelt_volle_bilanz(meldung, capsys):
    # Fehler: die wiederholte Marken-Zeile ohne oberen Text legt einen zweiten, kurzen Stand ab.
    import wartet_marke
    oben = "Erfundene volle Bilanz oben\n\n- Punkt eins — ä\n- Punkt zwei"
    meldung.bericht(capsys, oben)
    meldung.bericht(capsys, FERTIG, stop_hook_active=True)
    meldung.bericht(capsys, FERTIG, stop_hook_active=True)
    stand, = meldung.auto_staende()
    assert oben in wartet_marke.bilanz_abtrennen(_ab1_text(meldung, stand))[1]
    meldung.bericht(capsys, FERTIG + "\nneuer Satz", stop_hook_active=True)
    assert len(meldung.auto_staende()) == 2


@pytest.mark.parametrize("fall", ["stand", "stand_nur_verweis", "zustellung"])
def test_ab1_schreibfehler_nach_nachreichen_behaelt_volle_bilanz(meldung, capsys, monkeypatch, fall):
    # Fehler: der obere Text ist beim gescheiterten Versuch verbraucht und fehlt beim Wiederholen.
    import wartet_marke
    oben, nachricht = "Erfundene volle Bilanz oben\n\n- Punkt — ä", FERTIG
    if fall == "stand_nur_verweis":                       # die Pflichtfelder stehen oben
        oben, nachricht = oben + "\n" + FERTIG.split("\n", 1)[1], "FERTIG: siehe oben"
    meldung.bericht(capsys, oben)
    monkeypatch.setenv("KS_FAKE_GH_FEHLER", "HTTP 502")
    if fall == "zustellung":                              # auch der Ersatz-Kommentar faellt aus: keine Sperre
        monkeypatch.setenv("KS_FAKE_ORCA_FEHLER", "orca kaputt")
    aus, err = meldung.bericht(capsys, nachricht, stop_hook_active=True)
    assert "502" in aus + err
    monkeypatch.delenv("KS_FAKE_GH_FEHLER")
    monkeypatch.delenv("KS_FAKE_ORCA_FEHLER", raising=False)
    meldung.gh_spur.unlink(missing_ok=True)               # die Spur haelt auch gescheiterte Aufrufe
    meldung.bericht(capsys, nachricht, stop_hook_active=True)
    meldung.bericht(capsys, nachricht, stop_hook_active=True)
    stand, = meldung.auto_staende()
    assert oben in wartet_marke.bilanz_abtrennen(_ab1_text(meldung, stand))[1]


@pytest.mark.parametrize("fall", ["stand", "zustellung"])
def test_abp2_versandfehler_bilanz_bleibt_im_naechsten_zug(meldung, capsys, monkeypatch, fall):
    # Fehler: das naechste Zug-Ende ohne `stop_hook_active` verwirft den zurueckgelegten oberen Text.
    import wartet_marke
    oben = "Erfundene volle Bilanz oben\n\n- Punkt"

    def scheitern(sitzung):
        meldung.bericht(capsys, oben, session_id=sitzung)
        monkeypatch.setenv("KS_FAKE_GH_FEHLER", "HTTP 502")
        if fall == "zustellung":
            monkeypatch.setenv("KS_FAKE_ORCA_FEHLER", "orca kaputt")
        aus, err = meldung.bericht(capsys, FERTIG, stop_hook_active=True, session_id=sitzung)
        assert "502" in aus + err
        monkeypatch.delenv("KS_FAKE_GH_FEHLER")
        monkeypatch.delenv("KS_FAKE_ORCA_FEHLER", raising=False)
        meldung.gh_spur.unlink(missing_ok=True)

    # Eine andere Antwort verwirft ihn, auch fuer danach.
    scheitern("s-verworfen")
    meldung.bericht(capsys, "ZWISCHENSTAND: anderes", session_id="s-verworfen")
    meldung.bericht(capsys, FERTIG, session_id="s-verworfen")
    stand, = meldung.auto_staende()
    assert oben not in _ab1_text(meldung, stand)
    meldung.gh_spur.unlink()

    # Dieselbe Nachreichung im naechsten Zug traegt die volle Bilanz.
    scheitern("s-gleich")
    meldung.bericht(capsys, FERTIG, session_id="s-gleich")
    stand, = meldung.auto_staende()
    assert oben in wartet_marke.bilanz_abtrennen(_ab1_text(meldung, stand))[1]


def test_abp2_neu_geschriebene_antwort_steht_allein(meldung, capsys, monkeypatch):
    # Fehler: nach einem Block mit Neuschreib-Auftrag haengt die neue Antwort hinter dem beanstandeten Text.
    import wartet_marke
    oben = "Erfundene beanstandete Bilanz oben\n\n- Punkt"
    meldung.bericht(capsys, oben)
    monkeypatch.setenv("KS_FAKE_GH_FEHLER", "HTTP 502")
    meldung.bericht(capsys, FERTIG, stop_hook_active=True)
    monkeypatch.delenv("KS_FAKE_GH_FEHLER")
    meldung.gh_spur.unlink(missing_ok=True)
    with monkeypatch.context() as m:
        m.setattr(nachzug, "_abnahme_pruefen", lambda cwd: ("Erfundener Fund", None))
        aus, _ = meldung.bericht(capsys, FERTIG)
    assert json.loads(aus)["decision"] == "block"
    neu = FERTIG + "\nneu geschrieben"
    meldung.bericht(capsys, neu, stop_hook_active=True)
    stand, = meldung.auto_staende()
    assert wartet_marke.bilanz_abtrennen(_ab1_text(meldung, stand))[1] == neu
    assert oben not in meldung.orca_spur.read_text(encoding="utf-8").splitlines()[-1]


def test_ab1_obergrenze_zaehlt_utf16_einheiten(meldung, capsys):
    # Fehler: Zeichen ausserhalb der BMP zaehlen bei GitHub doppelt; 40000 davon passen nicht in 65536.
    aus, _ = meldung.bericht(capsys, FERTIG + "\n" + "\U0001F680" * 40000)
    koerper = _ab1_text(meldung, meldung.auto_staende()[0])
    assert "ks-bilanz" not in koerper and "\U0001F680" not in koerper
    assert re.search(r"\nBilanz: fehlt hier, 8\d{4} Zeichen, eigene Obergrenze 65536", koerper)
    assert "ohne Bilanz" in json.loads(aus)["reason"]


def test_ab1_surrogat_bricht_hook_nach_zustellung_nicht_ab(meldung, capsys):
    # Fehler: ein einzelnes Surrogat wirft beim Merker/Versand; der Hook meldet faelschlich "nicht gesendet".
    import wartet_marke
    aus, err = meldung.bericht(capsys, FERTIG + "\nkaputt \ud800 Ende")
    staende = meldung.auto_staende()
    assert len(staende) == 1
    assert wartet_marke.bilanz_abtrennen(_ab1_text(meldung, staende[0]))[1].endswith("kaputt \\ud800 Ende")
    assert "Surrogat" in aus + err and "nicht gesendet" not in aus + err


def test_ab1_importfehler_nach_zustellung_meldet_nur_fehlenden_stand(meldung, capsys, monkeypatch):
    """#6418: nach erfolgreicher Zustellung darf ein Importfehler nicht als "nicht gesendet" ankommen."""
    monkeypatch.setitem(sys.modules, "ticket_sitzung", None)
    aus, _ = meldung.bericht(capsys, FERTIG)
    grund = json.loads(aus)["reason"]
    assert "FERTIG zugestellt, aber Abschluss-Stand am Ticket nicht geschrieben" in grund
    assert "nicht gesendet" not in grund
    assert meldung.auto_staende() == []
