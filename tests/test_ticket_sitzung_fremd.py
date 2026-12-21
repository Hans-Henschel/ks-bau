"""W-FREMDKOPIE-1 (E1-E7, Ticket #990): Fremd-Weg in `ticket_sitzung.py`.

Ein Ticket mit Marke `projekt:<name>` bekommt ein Werkstueck (Worktree einer Grundkopie des
Projekt-Repos), `landen` prueft und landet dort, das Ticket bleibt im Bau-System-Repo. Beispiele
1, 2 und 4 des Bauplans W-ZIELBILD-FREMDKOPIE, Messpunkt Z6, Fehlerwege.

Aufbau: zwei lokale Git-Fixtures (Bau-System aus `test_schlank_w3_landen.welt`, Projekt-Repo
`origin_fremd.git`), `gh` als Attrappe ueber KS_GH_BIN (dieselbe Naht fuer `_gh` und `welle_merge`,
auch in den Unterprozessen `start`/`weg`). Der Attrappen-Vorsatz kennt `repo view|clone`, `issue
close|edit|create` und merkt je Aufruf den Ort.

Was die Attrappe NICHT beweist: echtes `gh repo clone`, echtes Verhalten von `Refs <repo>#<nr>` am Issue
ueber Repo-Grenzen, Rechte des Bau-Laufs in der Ablage. Das bleibt der Probe in Welle 4.
"""
import json
import os
import shutil
import subprocess
import sys
import types

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Prüft den Fremd-Repo-Landungspfad über das Skript im Test-Prozess (main(argv)) und lokale Git-Worktrees; die Prozessgrenze (eigener Interpreter) deckt der Hüllen-Test test_beispiel_1_landet_im_projekt_repo_ticket_bleibt_offen.",
    zustaendig="#1077",
)

from _im_prozess import Schritt, Vorlage, baum_entfernen, im_prozess
from test_schlank_w3_beispiele import SKRIPT, WURZEL, git
import test_schlank_w3_landen as _landen
from test_ticketweg_e2 import issue_setzen, state_setzen, unter

welt = _landen.welt                                    # Fixture: Bau-System-Fixture wie die Nachbar-Tests
integritaet_im_main = _landen.integritaet_im_main      # autouse: sauberer Integritaets-Checker in main
gh_state = _landen.gh_state

sys.path.insert(0, str(WURZEL / "scripts"))
from start_hilfe import verborgen_kwargs  # noqa: E402
import ticket_sitzung as ts  # noqa: E402

PROJEKT = "ks-fremd-probe"
MARKE = "projekt:" + PROJEKT
HALT = "wartet-auf-hans"
URL = "https://github.com/Hans-Henschel/kalter-stern/issues/42"

VORSATZ = r'''
import json as _j, os as _o, subprocess as _sp, sys as _y
_a = _y.argv[1:]
_p = _o.environ["KS_FAKE_GH_STATE"]
try:
    with open(_p, encoding="utf-8") as _f:
        _s = _j.load(_f)
except FileNotFoundError:
    _s = {"prs": [], "calls": [], "merges": []}
def _sichern():
    with open(_p, "w", encoding="utf-8") as _f:
        _j.dump(_s, _f)
_s.setdefault("orte", []).append({"argv": _a, "cwd": _o.getcwd()})
_sichern()
if (_a[:1] == ["api"] and len(_a) > 1
        and _a[1].endswith("/issues/42/comments") and "--slurp" in _a):
    # #3236: reale Huelle behaelt __main__; nur GitHub liefert Testdaten.
    from pathlib import Path as _Path
    _root = _Path(_o.environ["KS_E9_TEST_ROOT"])
    _y.path[:0] = [str(_root), str(_root / "scripts"), str(_root / "tests")]
    import ticket_sitzung as _ts
    from _e9_testwelt import inventar_kommentar as _inventar
    _werk = _Path(_o.environ["KS_FREMD_ABLAGE"]) / "ks-fremd-probe" / "42"
    print(_j.dumps([[{"id": 99, "body": _inventar(_ts, _werk, "42")}]]))
    _y.exit(0)
if _a[:2] == ["repo", "view"]:
    if _a[2] == "--json":
        print(_j.dumps({"nameWithOwner": "Hans-Henschel/kalter-stern"}))
    elif _s.get("repo_weg"):
        print("Could not resolve to a Repository", file=_y.stderr); _y.exit(1)
    else:
        print(_j.dumps({"name": _a[2]}))
    _y.exit(0)
if _a[:2] == ["repo", "clone"]:
    if _s.get("klon_fehler"):
        print("HTTP 502: Bad Gateway", file=_y.stderr); _y.exit(1)
    _r = _sp.run(["git", "clone", _o.environ["KS_FAKE_FREMD_ORIGIN"], _a[3]], capture_output=True,
                 text=True, stdin=_sp.DEVNULL, timeout=120)
    print(_r.stderr, file=_y.stderr)
    _y.exit(_r.returncode)
if _a[:2] == ["issue", "close"]:
    if "--repo" in _a and _a[_a.index("--repo") + 1] != "Hans-Henschel/kalter-stern":
        _s.setdefault("fremd_issues", {}).setdefault(_a[2], {"state": "OPEN"})["state"] = "CLOSED"
    else:
        _s["issues"][_a[2]]["state"] = "CLOSED"
    _sichern()
    _y.exit(0)
if _a[:2] == ["issue", "edit"]:
    if _s.get("edit_fehler"):
        print("HTTP 502: Bad Gateway", file=_y.stderr); _y.exit(1)
    _y.exit(0)
if _a[:2] == ["issue", "create"]:
    print("https://github.com/Hans-Henschel/kalter-stern/issues/42")
    _y.exit(0)
'''


def _fremd_origin_bauen(wurzel):
    """Projekt-Repo `origin_fremd.git` (bare, ein Commit mit Projekt-Datei und gruenem Test) -
    einmal je Test-Prozess gebaut (W5 E1), je Test kopiert. Das Saat-Klon-Verzeichnis liegt
    NEBEN der Wurzel und wird nach dem Push nicht mehr gelesen."""
    origin = wurzel / "origin_fremd.git"
    saat = wurzel.parent / (wurzel.name + "_saat")
    baum_entfernen(saat)       # Rest eines abgebrochenen Baus: `git clone` braucht ein freies Ziel
    git(wurzel, "init", "--bare", "-b", "main", str(origin))
    git(wurzel, "clone", str(origin), str(saat))
    git(saat, "checkout", "-b", "main")
    (saat / "ks-projekt.json").write_text('{"test": ["python", "-m", "pytest", "-q"]}\n', encoding="utf-8")
    (saat / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n", encoding="utf-8")
    (saat / "tests").mkdir()
    (saat / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    git(saat, "add", ".")
    git(saat, "commit", "-m", "Vorlage")
    git(saat, "push", "origin", "main")


# Die bare-Repo-Config traegt keine absoluten Pfade (kein Umbiegen noetig, `configs` leer).
VORLAGE_FREMD_ORIGIN = Vorlage("fremd_origin", _fremd_origin_bauen, [], 0)


@pytest.fixture
def w(welt, tmp_path_factory):
    """Bau-System aus `welt`, dazu Projekt-Repo mit Projekt-Datei und gruenem Test, Ablage, gitleaks-Attrappe."""
    return _fremd_aufbauen(welt, tmp_path_factory)


def _fremd_aufbauen(welt, tmp_path_factory):
    # Eigene Funktion, weil auch die Schritt-Welt (`SCHRITT_FREMD_TICKET`) so aufgebaut wird.
    tmp = welt["tmp"]
    origin = tmp / "origin_fremd.git"
    VORLAGE_FREMD_ORIGIN.kopie(tmp_path_factory, tmp)
    (tmp / "fake_gh.py").write_text(VORSATZ + _landen.FAKE, encoding="utf-8")
    bin_ordner = tmp / "bin"
    bin_ordner.mkdir()
    # Systemgrenze Fremd-CLI wie in test_ticket_sitzung_nurpruefen: deterministisch, kein skip.
    if os.name == "nt":
        (bin_ordner / "gitleaks.cmd").write_text("@exit /b 0\n", encoding="utf-8")
    else:
        leck = bin_ordner / "gitleaks"
        leck.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        leck.chmod(0o755)
    welt["env"].update(KS_TICKET_WORKTREES=str(welt["wt"]), KS_FREMD_ABLAGE=str(tmp / "ablage"),
                       KS_E9_TEST_ROOT=str(WURZEL),
                       KS_FAKE_FREMD_ORIGIN=str(origin), GH_HOST="blocked.invalid", GH_TOKEN="gesperrt-im-test",
                       GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                       GIT_COMMITTER_EMAIL="t@t",
                       PATH=str(bin_ordner) + os.pathsep + welt["env"]["PATH"])
    welt.update(origin_fremd=origin, stueck=tmp / "ablage" / PROJEKT / "42",
                haupt=tmp / "ablage" / PROJEKT / "_haupt", steuer=welt["wt"] / "42")
    return welt


def lauf(w, *argumente, echt=False):
    """`ticket_sitzung.py <argumente>`. W5 E1: im Test-Prozess (`im_prozess`, V1) - Arbeitsordner, Umgebung
    (damit auch die Unterprozesse von `auf`/`werkstueck`/`weg` an der Attrappe bleiben: KS_GH_BIN, Ablage),
    Ausgabe und Exit-Code wie im eigenen Prozess; der gh-Fake (Systemgrenze) laeuft ebenfalls im Test-Prozess.
    `echt=True` = Huellen-Test: derselbe Aufruf als eigener Prozess (Exit-Code und Ausgabe ueber die echte
    Prozessgrenze)."""
    if echt:
        return subprocess.run([sys.executable, str(SKRIPT), *argumente], cwd=str(w["klon"]), env=w["env"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300, stdin=subprocess.DEVNULL)
    return im_prozess(SKRIPT, argumente, cwd=w["klon"], env=w["env"],
                      fakes={w["tmp"] / "fake_gh.py": VORSATZ + _landen.FAKE})


def ticket_setzen(w, *marken, nr="42", **felder):
    werte = dict(number=int(nr), title="Probe Ticket", body="Das Ziel", state="OPEN", url=URL,
                 labels=[{"name": m} for m in marken])
    issue_setzen(w, nr=nr, **dict(werte, **felder))


def uebergabe_schreiben(w):
    text = (w["klon"] / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    # #3236 E9.4: explizite leere Fundliste statt der alten allgemeinen Leerform.
    text = "\n".join(z + ("\nkeine Funde" if z == "## Prüf-Funde" else
                         "\nkeine" if z.startswith("## ") else "")
                     for z in text.splitlines()[1:]) + "\n"
    (w["steuer"] / "Uebergabe.md").write_text(text, encoding="utf-8")


def _fremd_ticket_echt(w, *zusatz, **felder):
    ticket_setzen(w, MARKE, *zusatz, **felder)
    p = auf_ersatz(w)
    assert p.returncode == 0, p.stdout + p.stderr
    uebergabe_schreiben(w)
    (w["stueck"] / "wortzahl.py").write_text("print(1)\n", encoding="utf-8")
    git(w["stueck"], "add", "wortzahl.py")
    git(w["stueck"], "commit", "-m", "Arbeit im Werkstueck")


# W5 E2: `auf` am Projekt-Ticket samt Arbeit im Werkstueck (rund 90 Starts) steht am Anfang fast
# jedes Landetests. Es laeuft einmal je Test-Prozess in einer eigenen Welt; sein Dateien-Delta
# wird je Test auf die frische Welt gelegt (`_im_prozess.Schritt`).
SCHRITT_FREMD_TICKET = Schritt(
    "fremd_ticket",
    lambda wz, fabrik: _fremd_aufbauen(_landen._welt_aufbauen(wz, fabrik, True), fabrik),
    _fremd_ticket_echt, ["klon/.git", "origin.git", "origin_fremd.git"])


# E7.11d (#2678): Der Legacy-`auf` ist aus `ticket_sitzung.py` abgehaengt. Der Aufbau unten braucht seinen
# Zustand (Steuer-Ordner, Auftragsdatei, Marke, Werkstueck) und faehrt darum dieselben aktiven
# Bibliotheksfunktionen in derselben Reihenfolge wie `cmd_auf` (der entfernte Ablauf liegt als
# `ticket_sitzung_auf_weg_auszug.py` (Skript-Archiv), nicht geloescht). Kein zweiter Betriebsweg.
AUF_ERSATZ = r"""
import sys
from types import SimpleNamespace


def main(argv):
    import ticket_sitzung as ts
    nr = argv[0]
    args = SimpleNamespace(nr=nr, kurz=None, kurz_pos=None, worktrees_dir=None, rolle=None, oeffnen=None,
                           titel=None, ziel=None, dringlichkeit=None, projekt=None)

    issue = None

    def ticket_laden():
        nonlocal issue
        issue = ts._issue_finden(nr)
        ts._issue_projekt(issue)                 # zwei Marken enden hier laut, bevor ein Ordner entsteht
        return issue

    ordner, zweig = ts.anlegen(args, nr, None, ticket_laden=ticket_laden)
    args.rolle = "ticket"
    ts._auftrag_schreiben(ordner, issue, args)
    ts._erzeugnisse_vorwaermen(ordner)
    ts._laeuft_marke(issue["number"], True)
    ts._board_abgleich()
    projekt = ts._issue_projekt(issue)
    if projekt is not None:
        ts._projekt_repo_erreichbar(projekt)
        ts._werkstueck_anlegen(issue["number"], projekt, zweig)
    return 0
"""


def auf_ersatz(w, nr="42"):
    """Faehrt den abgehaengten Legacy-`auf`-Zustand ueber `AUF_ERSATZ` (im Test-Prozess, same env/fakes)."""
    pfad = w["tmp"] / "auf_ersatz.py"
    if not pfad.is_file():
        pfad.write_text(AUF_ERSATZ, encoding="utf-8")
    return im_prozess(pfad, [nr], cwd=w["klon"], env=w["env"], fakes={w["tmp"] / "fake_gh.py": VORSATZ + _landen.FAKE})


def fremd_ticket(w, *zusatz, echt=False, **felder):
    """`auf` an einem Ticket mit Marke, Uebergabe gefuellt, eine Arbeit im Werkstueck committet.
    Aus dem Schritt-Delta, solange die Welt unberuehrt ist (kein Steuer-Ordner, kein gh-Stand,
    Git-Zustand wie in der Vorlage); Zusatz-Marken und -Felder des Tickets gelten danach (`auf`
    sieht sie dann nicht - sein Verhalten mit Marken pruefen die `auf`-Tests selbst).
    `echt=True`: alles wirklich fahren."""
    if (echt or w["steuer"].exists() or w["state"].exists()
            or not SCHRITT_FREMD_TICKET.anwenden(w["fabrik"], w["tmp"])):
        return _fremd_ticket_echt(w, *zusatz, **felder)
    if zusatz or felder:
        ticket_setzen(w, MARKE, *zusatz, **felder)


def aufrufe(w, *anfang):
    return [o for o in gh_state(w).get("orte", []) if o["argv"][:len(anfang)] == list(anfang)]


def fremd_zweige(w):
    return git(w["origin_fremd"], "for-each-ref", "--format=%(refname)", "refs/heads/ticket/").stdout.split()


def zustand(w):
    return gh_state(w)["issues"]["42"]["state"]


def ort(pfad):
    return os.path.normcase(os.path.realpath(str(pfad)))


# B'2.1: Fehler vor Bau: ein Tippfehler darf nie still den alten Ticket-Weg waehlen.
def test_ticket_weg_vorgabe_ks_bau_und_unbekannter_wert_bricht_ab(monkeypatch, tmp_path):
    # V7 (B′7.3 (c)): die Vorgabe ist seit B′7.3 `ks-bau`; `alt` gilt nur noch bei ausdruecklich gesetztem Schalter.
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    assert ts.ticket_weg() == "ks-bau"
    monkeypatch.setenv("KS_TICKET_WEG", "")
    assert ts.ticket_weg() == "ks-bau"
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    assert ts.ticket_weg() == "alt"
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    assert ts.ticket_weg() == "ks-bau"
    for wert in ("xyz", "Ks-Bau"):
        monkeypatch.setenv("KS_TICKET_WEG", wert)
        with pytest.raises(SystemExit) as exc:
            ts.ticket_weg()
        assert all(w in str(exc.value) for w in (wert, "alt", "ks-bau"))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path))
    monkeypatch.setattr(ts.wurzeln, "hauptordner_ort", lambda: str(tmp_path / "papier-haupt"))
    assert ts.grundkopie_von("kalter-stern") == tmp_path / "papier-haupt"
    assert ts.grundkopie_von("hmdi") == tmp_path / "hmdi" / "_haupt"


def test_ks_bau_klon_fehlt_oder_unbrauchbar_bricht_laut_ab(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path))
    haupt = tmp_path / "ks-bau" / "_haupt"
    calls = []
    monkeypatch.setattr(ts, "_gh", lambda *a: calls.append(a))
    for art in ("fehlt", "kein-git", "zweig-x"):
        if art == "kein-git":
            haupt.mkdir(parents=True)
        elif art == "zweig-x":
            git(haupt, "init", "-b", "x")
            git(haupt, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "seed")
        with pytest.raises(SystemExit) as exc:
            ts.ks_bau_klon()
        assert str(haupt) in str(exc.value)
        assert "gh repo clone Hans-Henschel/ks-bau" in str(exc.value)
        assert calls == []
        assert haupt.exists() == (art != "fehlt")
    git(haupt, "branch", "-m", "main")
    assert ts.ks_bau_klon() == haupt


def test_papier_anlage_klont_nicht_und_merged_nicht(tmp_path, monkeypatch):
    """B'2.2/16: Papier darf weder zweite Grundkopie noch Merge im Hauptordner erzeugen."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    (haupt / ".git").mkdir()
    monkeypatch.setattr(ts.wurzeln, "hauptordner_ort", lambda: str(haupt))
    calls = []
    monkeypatch.setattr(ts, "_gh", lambda *a: calls.append(("gh", *a)) or
                        json.dumps({"nameWithOwner": "Hans-Henschel/kalter-stern"}))
    monkeypatch.setattr(ts, "git", lambda *a, **k: calls.append(("git", *a)) or
                        types.SimpleNamespace(stdout="main", returncode=0))
    monkeypatch.setattr(ts, "_ticket_ordner_zweig", lambda *a: None)
    monkeypatch.setattr(ts, "_datei_ausschliessen", lambda *a: None)
    monkeypatch.setattr(ts, "_unterlauf", lambda *a: calls.append(("start", *a)) or 0)
    assert ts._werkstueck_anlegen("9001", "kalter-stern", "ticket/9001-x") == (
        tmp_path / "ablage" / "kalter-stern" / "9001")
    assert not [c for c in calls if c[0] == "gh" or c[:2] == ("git", "merge")]
    assert [c for c in calls if c[0] == "start"] == [
        ("start", haupt, "start", "9001", "x", "--worktrees-dir",
         str(tmp_path / "ablage" / "kalter-stern"))]


def test_papier_anlage_mit_echtem_git_laesst_hauptordner_unberuehrt(tmp_path, monkeypatch):
    """B'2.2/17: lokale Repos, kein Netz; origin ist absichtlich einen Commit voraus (Merge-Mutante)."""
    tmp_path = tmp_path / "papier-probe"
    tmp_path.mkdir()
    haupt, origin, sender = [tmp_path / n for n in ("haupt", "origin.git", "sender")]
    haupt.mkdir()
    git(haupt, "init", "-b", "main")
    git(haupt, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "seed")
    p = git(tmp_path, "clone", "--bare", str(haupt), str(origin), check=False)
    assert p.returncode == 0, p.stdout + p.stderr
    git(haupt, "remote", "add", "origin", str(origin))
    git(tmp_path, "clone", str(origin), str(sender))
    (sender / "neu.txt").write_text("new", encoding="utf-8")
    git(sender, "add", ".")
    git(sender, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "remote ahead")
    git(sender, "push", "origin", "main")
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    monkeypatch.setattr(ts.wurzeln, "hauptordner_ort", lambda: str(haupt))
    monkeypatch.chdir(haupt)
    kopf = git(haupt, "rev-parse", "HEAD").stdout
    status = git(haupt, "status", "--porcelain").stdout
    def start(cwd, befehl, nr, kurz, flag, dach):
        assert cwd == haupt and befehl == "start" and flag == "--worktrees-dir"
        ts.anlegen(types.SimpleNamespace(worktrees_dir=dach), nr, kurz)
        return 0
    monkeypatch.setattr(ts, "_unterlauf", start)
    monkeypatch.setattr(ts, "_gh", lambda *a: pytest.fail("Papier darf gh nicht aufrufen"))
    papier = ts._werkstueck_anlegen("9001", "kalter-stern", "ticket/9001-x")
    assert papier == tmp_path / "ablage" / "kalter-stern" / "9001"
    assert not (papier.parent / "_haupt").exists()
    assert git(haupt, "rev-parse", "HEAD").stdout == kopf
    assert git(haupt, "status", "--porcelain").stdout == status
    assert git(papier, "branch", "--show-current").stdout.strip() == "ticket/9001-x"
    assert str(papier).replace("\\", "/") in git(haupt, "worktree", "list", "--porcelain").stdout
    assert ts._werkstueck_anlegen("9001", "kalter-stern", "ticket/9001-x") == papier


# --- E2: Marke lesen ------------------------------------------------------------------------------

def test_marke_lesen():
    assert ts._projekt_aus_marken(["bug", MARKE], "42") == PROJEKT
    assert ts._projekt_aus_marken(["bug"], "42") is None


@pytest.mark.parametrize("namen", [["projekt:a", "projekt:b"], ["projekt:../boese"], ["projekt:"]])
def test_marke_unbrauchbar_endet_mit_valueerror(namen):
    with pytest.raises(ValueError):
        ts._projekt_aus_marken(namen, "42")


def test_papier_pfad_ist_ablage_kalter_stern_nr(tmp_path, monkeypatch):
    """B'1.1 Test 1: eine Pfadform fuer das Papier, keine zweite Quelle neben `_werkstueck_pfad`."""
    assert ts.papier_pfad("9001") == ts._werkstueck_pfad(ts.PAPIER_PROJEKT, "9001")
    assert ts.PAPIER_PROJEKT == "kalter-stern"
    anders = tmp_path / "andere-ablage"
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(anders))
    assert ts.papier_pfad("9001") == ts._werkstueck_pfad(ts.PAPIER_PROJEKT, "9001")
    assert ts.papier_pfad("9001") == anders.resolve() / "kalter-stern" / "9001"
    monkeypatch.setattr(ts, "_werkstueck_pfad", lambda projekt, nr: tmp_path / "marke" / projekt / nr)
    assert ts.papier_pfad("9001") == tmp_path / "marke" / "kalter-stern" / "9001"


def test_rolle_von_pfad_trennt_papier_von_werkstueck(tmp_path, monkeypatch):
    """B'1.1 Test 2: die Rolle folgt allein dem normierten Pfad und der Ticket-Nummer."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    ablage = ts._ablage()
    papier = ts.papier_pfad("9001")
    assert ts.rolle_von_pfad("9001", papier) == "papier"
    # andere Schreibweise desselben Ordners (Rueckwaerts-Schraegstriche, Gross-/Kleinschreibung unter Windows)
    assert ts.rolle_von_pfad("9001", str(papier).replace("\\", "/")) == "papier"
    if os.name == "nt":
        assert ts.rolle_von_pfad("9001", str(papier).upper()) == "papier"
        assert ts.rolle_von_pfad("9001", str(papier).replace("/", "\\").lower()) == "papier"
    assert ts.rolle_von_pfad("9001", ablage / "hmdi" / "9001") == "werkstueck"
    # Papier eines ANDEREN Tickets ist nicht das Papier dieses Tickets
    assert ts.rolle_von_pfad("9001", ablage / "kalter-stern" / "9002") == "werkstueck"


@pytest.mark.parametrize("marke", ["projekt:kalter-stern", "projekt:Kalter-Stern", "projekt:KALTER-STERN",
                                   "projekt:kalter-stern.", "projekt:kalter-stern ", "projekt:ks-bau."])
def test_projekt_marke_kalter_stern_wird_abgelehnt(marke):
    """B'1.1 Test 3: der Papier-Name ist als Fremd-Projekt gesperrt, in jeder Schreibweise; ein Punkt am
    Ende ist kein Ordnername. Die gueltigen Namen (Ein-Zeichen-Name, Grossschreibung) bleiben unveraendert."""
    with pytest.raises(ValueError):
        ts._projekt_aus_marken([marke], "9001")
    for name in ("a", "ks-bau", "KS-Bau", "hmdi", "HMDI", "RTS-BR", "Idle-AI-Doomsday"):
        assert ts._projekt_aus_marken(["projekt:" + name], "9001") == name


@pytest.mark.parametrize("name", ["ks-bau", "KS-Bau", "ks-bau.", "KS-Bau "])
def test_cmd_werkstueck_ks_bau_legt_nichts_an(tmp_path, monkeypatch, name):
    """B'1.3 Test 13: beide Eintritte am Anlege-Punkt (CLI `werkstueck` und direkter Aufruf) legen fuer
    `ks-bau` keinen dritten Ordner an; `hmdi`/`HMDI` legen weiter an."""
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    protokoll = []
    monkeypatch.setattr(ts, "_ticket_projekt", lambda nr: name)
    monkeypatch.setattr(ts, "_ticket_ordner_zweig", lambda ordner, nr: None if "ablage" in str(ordner) else "ticket/9001-x")
    monkeypatch.setattr(ts, "_projekt_repo_erreichbar", lambda projekt: "owner/" + projekt)
    monkeypatch.setattr(ts, "_grundkopie_holen", lambda projekt, haupt: protokoll.append(("holen", projekt)))
    monkeypatch.setattr(ts, "_unterlauf", lambda *a: protokoll.append(("unterlauf", a)) or 0)
    args = types.SimpleNamespace(nr="9001", worktrees_dir=str(tmp_path / "basis"))
    with pytest.raises(SystemExit) as exc:
        ts.cmd_werkstueck(args)
    assert "Werkzeug ist Werkstück" in str(exc.value.code)
    with pytest.raises(SystemExit) as exc:
        ts._werkstueck_anlegen("9001", name, "ticket/9001-x")
    assert "Werkzeug ist Werkstück" in str(exc.value.code)
    assert protokoll == [] and not (tmp_path / "ablage").exists()
    for erlaubt in ("hmdi", "HMDI"):
        ts._werkstueck_anlegen("9001", erlaubt, "ticket/9001-x")
    assert [p[0] for p in protokoll] == ["holen", "unterlauf", "holen", "unterlauf"]


def test_ticket_projekt_liest_die_marke(monkeypatch):
    gerufen = []

    def gh(*args):
        gerufen.append(args)
        return json.dumps({"labels": [{"name": MARKE}]})

    monkeypatch.setattr(ts, "_gh", gh)
    assert ts._ticket_projekt("42") == PROJEKT
    assert gerufen == [("issue", "view", "42", "--json", "labels")]


def test_zwei_marken_landen_endet_mit_exit_2(w):
    fremd_ticket(w)
    ticket_setzen(w, "projekt:a", "projekt:b")
    p = lauf(w, "landen", "42")
    assert p.returncode == 2 and "mehrere projekt:-Marken" in p.stderr
    assert fremd_zweige(w) == [] and gh_state(w)["prs"] == []


def test_repo_nicht_erreichbar_landen_exit_2(w):
    fremd_ticket(w)
    state_setzen(w, repo_weg=True)
    p = lauf(w, "landen", "42")
    assert p.returncode == 2 and "gh repo" in p.stderr
    assert fremd_zweige(w) == []


# --- E2: auf und werkstueck -----------------------------------------------------------------------

def test_e8_werkstueck_startanleitung_erfuellt_plan_modell_pflicht(tmp_path, monkeypatch):
    """Der erzeugte Aufruf nennt den Autor statt ihn vom Bau-Modell zu erraten."""
    import shlex
    import graph_starter as gs
    import graph_teile as gt

    monkeypatch.setattr(ts, "_werkstueck_pfad", lambda projekt, nr: tmp_path / "werk stueck")
    monkeypatch.setattr(ts, "_projekt_repo", lambda projekt: "probe/" + projekt)
    text = ts._werkstueck_abschnitt(PROJEKT, "42", "Ticket #42")
    befehl = next(stueck for stueck in text.split("`")
                  if stueck.startswith("python scripts/graph_starter.py "))
    argv = shlex.split(befehl)[2:]
    argv.remove("…")  # Die Vorlage laesst die auftragsspezifischen Angaben offen.
    assert argv[argv.index("--plan-modell") + 1] == "<PLAN-AUTOR-MODELL>"
    argv[argv.index("--plan-modell") + 1] = "claude-sonnet-5-5"
    args = gs.build_parser().parse_args(argv)
    assert gt.plan_modell_fehler(vars(args), pruefung_laeuft=True) is None
    assert args.plan_modell == "claude-sonnet-5-5"
    assert args.workspace_root == str(tmp_path / "werk stueck")
    assert '--plan-modell keins --plan-modell-grund "<Grund im Wortlaut>"' in text
    assert "Mit `--plan-auftrag`" in text


def test_werkstueck_ist_wiederholbar(w):
    ticket_setzen(w, MARKE)
    assert auf_ersatz(w).returncode == 0
    p = lauf(w, "werkstueck", "42")
    assert p.returncode == 0 and "stand schon" in p.stdout
    assert aufrufe(w, "repo", "clone") and len(aufrufe(w, "repo", "clone")) == 1


def test_werkstueck_unbrauchbarer_rest_endet_laut_mit_pfad(w):
    ticket_setzen(w, MARKE)
    state_setzen(w, klon_fehler=True)
    auf_ersatz(w)
    state_setzen(w, klon_fehler=False)
    w["stueck"].mkdir(parents=True)
    (w["stueck"] / "rest.txt").write_text("x", encoding="utf-8")
    p = lauf(w, "werkstueck", "42")
    assert p.returncode != 0 and str(w["stueck"]) in p.stderr


def test_werkstueck_grundkopie_unbrauchbar_endet_laut_mit_pfad(w):
    ticket_setzen(w, MARKE)
    state_setzen(w, klon_fehler=True)
    auf_ersatz(w)
    state_setzen(w, klon_fehler=False)
    w["haupt"].mkdir(parents=True)
    p = lauf(w, "werkstueck", "42")
    assert p.returncode != 0 and str(w["haupt"]) in p.stderr


def test_werkstueck_ohne_marke_endet_laut(w):
    ticket_setzen(w)
    assert "keine Marke" in lauf(w, "werkstueck", "42").stderr


# --- E3-E5: Landung -------------------------------------------------------------------------------

def test_beispiel_1_landet_im_projekt_repo_ticket_bleibt_offen(w):
    fremd_ticket(w, echt=True)                  # dieser Test faehrt auch `auf` wirklich (kein Delta)
    p = lauf(w, "landen", "42", echt=True)      # Huellen-Test (V1): eigener Prozess
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert s["merges"] == [1] and len(s["prs"]) == 1
    assert s["prs"][0]["body"].startswith("Refs Hans-Henschel/kalter-stern#42\n")
    assert "Closes" not in s["prs"][0]["body"].partition("\n")[0]
    assert zustand(w) == "OPEN" and not aufrufe(w, "issue", "close")      # `landen` schliesst nie (Halt 8)
    # Der PR entsteht im Projekt-Repo, im Bau-System-Repo keiner.
    assert [ort(a["cwd"]) for a in aufrufe(w, "pr", "create")] == [ort(w["stueck"])]
    assert git(w["origin_fremd"], "log", "main", "--format=%s", "-1").stdout.startswith("Merge pull request")
    assert "wortzahl.py" in git(w["origin_fremd"], "ls-tree", "--name-only", "main").stdout
    assert not git(w["origin"], "ls-tree", "--name-only", "main", "wortzahl.py").stdout
    # E1: Ticket-Aufrufe sprechen mit dem Bau-System, egal wo der Ordner liegt.
    ticket_orte = {ort(a["cwd"]) for a in aufrufe(w, "issue")}
    assert ticket_orte == {ort(ts.SKRIPTE)}
    # W1a: die Lande-Telemetrie steht als EIGENER Kommentar, genau einmal (kein Schluss-Kommentar mehr).
    kommentare = [a["argv"] for a in aufrufe(w, "issue", "comment")]
    assert len(kommentare) == 1
    zeile = kommentare[0][kommentare[0].index("--body") + 1]
    assert zeile.startswith("LANDE-TELEMETRIE Ticket #42: ")
    assert "kein Bau-System-Testlauf (Fremd-Reihe)" in zeile
    assert "Abschluss-Baustein nicht geschrieben (Tracing aus)" in zeile
    assert "landen_tests_gruen nicht geschrieben" in zeile
    # E7.10e: weder Option noch Schliessen-Befehl aus der Ticket-Sitzung.
    assert "Option für Hans: Ticket schließen und archivieren" not in p.stdout
    assert ("gh issue close 42 --repo Hans-Henschel/kalter-stern --comment "
            "https://github.com/Hans-Henschel/ks-fremd-probe/pull/1") not in p.stdout


def test_legacy_fremd_schliessen_befehl_trifft_nur_das_bau_system_ticket(w, monkeypatch, capsys):
    """Legacy-Direktaufruf, NICHT landen: der alte Befehl ist ans Bau-System gebunden.
    Umbenannt aus test_fremd_schliessen_befehl_trifft_nur_das_bau_system_ticket (E7.10e: landen zeigt keine Schließen-Option mehr).
    E7.10e hat die Option vom Landeweg abgehaengt; die Funktion bleibt erhalten."""
    fremd_ticket(w)
    capsys.readouterr()
    ts._abschluss_option("42", types.SimpleNamespace(pr=1), {"fremd": True},
                         "Hans-Henschel/kalter-stern", "Hans-Henschel/ks-fremd-probe")
    zeilen = [z.strip() for z in capsys.readouterr().out.splitlines() if z.strip().startswith("gh issue close")]
    assert len(zeilen) == 1 and "--repo Hans-Henschel/kalter-stern" in zeilen[0]
    monkeypatch.chdir(w["klon"])
    for name, wert in w["env"].items():
        monkeypatch.setenv(name, wert)
    monkeypatch.setattr(ts, "SKRIPTE", w["steuer"] / "scripts")
    args = zeilen[0].split()[1:]
    ts._gh(*args[:-1], "Landung")                       # --comment-Text als ein Argument
    s = gh_state(w)
    assert s["issues"]["42"]["state"] == "CLOSED"
    assert s.get("fremd_issues", {}).get("42", {"state": "OPEN"})["state"] == "OPEN"


def test_fremd_reihe_nennt_das_weggelassene_und_laeuft_projekt_tests(w):
    fremd_ticket(w)
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "ENTFAELLT (Fremd-Repo): Integritaet, Papier, Testlisten-Waechter, Schrumpf, Grossdatei, Kern-Test" in p.stdout
    assert "gitleaks sauber" in p.stdout and "Projekt-Testlauf: " + sys.executable in p.stdout
    assert "Pflicht-Testlauf" not in p.stdout and "Integritaets-Pruefung sauber" not in p.stdout


def _nichts_gelandet(w):
    assert fremd_zweige(w) == [] and gh_state(w)["prs"] == []
    assert zustand(w) == "OPEN" and not aufrufe(w, "issue", "close")


def test_beispiel_2_roter_test_exit_2(w):
    fremd_ticket(w)
    (w["stueck"] / "tests" / "test_rot.py").write_text("def test_rot():\n    assert False\n", encoding="utf-8")
    git(w["stueck"], "add", ".")
    git(w["stueck"], "commit", "-m", "rot")
    p = lauf(w, "landen", "42")
    assert p.returncode == 2 and "Projekt-Testlauf ist rot (Exit 1)" in p.stderr
    _nichts_gelandet(w)


def test_beispiel_2_fehlende_projekt_datei_exit_2(w):
    fremd_ticket(w)
    git(w["stueck"], "rm", "ks-projekt.json")
    git(w["stueck"], "commit", "-m", "Projekt-Datei weg")
    p = lauf(w, "landen", "42")
    assert p.returncode == 2 and "ks-projekt.json" in p.stderr and "fehlt" in p.stderr
    _nichts_gelandet(w)


@pytest.mark.parametrize("inhalt, wort", [
    ("{kaputt", "nicht lesbar"),
    ('{"anders": 1}', "Feld `test`"),
    ('{"test": []}', "Feld `test`"),
    ('{"test": "python -m pytest"}', "Feld `test`"),
])
def test_projekt_datei_unbrauchbar_ist_mangel(tmp_path, inhalt, wort):
    (tmp_path / "ks-projekt.json").write_text(inhalt, encoding="utf-8")
    assert wort in ts._fremd_tests(tmp_path)


def test_testbefehl_nicht_startbar_ist_mangel(tmp_path):
    (tmp_path / "ks-projekt.json").write_text('{"test": ["ks-gibt-es-nicht-990"]}', encoding="utf-8")
    assert "nicht startbar" in ts._fremd_tests(tmp_path)


def test_python_wird_sys_executable_anderes_bleibt(tmp_path):
    (tmp_path / "ks-projekt.json").write_text('{"test": ["python", "-c", "pass"]}', encoding="utf-8")
    assert ts._fremd_testbefehl(tmp_path) == ([sys.executable, "-c", "pass"], None)
    (tmp_path / "ks-projekt.json").write_text('{"test": ["node", "python"]}', encoding="utf-8")
    assert ts._fremd_testbefehl(tmp_path) == (["node", "python"], None)


def test_pytest_exit_5_zaehlt_als_rot(w):
    fremd_ticket(w)
    (w["stueck"] / "ks-projekt.json").write_text(
        '{"test": ["python", "-m", "pytest", "-q", "-k", "gibtesnicht"]}\n', encoding="utf-8")
    git(w["stueck"], "add", "ks-projekt.json")
    git(w["stueck"], "commit", "-m", "kein Test")
    p = lauf(w, "landen", "42")
    assert p.returncode == 2 and "Exit 5" in p.stderr
    _nichts_gelandet(w)


def test_ohne_gitleaks_ist_es_im_fremd_weg_ein_mangel(tmp_path, monkeypatch):
    monkeypatch.setattr(ts.shutil, "which", lambda name: None)
    stand = {}
    maengel = list(ts._gitleaks_pruefen(tmp_path, "a..b", stand, pflicht=True))
    assert len(maengel) == 1 and "Programm fehlt" in maengel[0]
    assert "nicht_geprueft" not in stand


def test_ohne_gitleaks_bleibt_es_im_bau_system_nicht_geprueft(tmp_path, monkeypatch):
    monkeypatch.setattr(ts.shutil, "which", lambda name: None)
    stand = {}
    assert list(ts._gitleaks_pruefen(tmp_path, "a..b", stand)) == []
    assert stand["nicht_geprueft"] == ["gitleaks"]


def test_ohne_gitleaks_landung_endet_mit_exit_2(w):
    fremd_ticket(w)
    # PATH ohne gitleaks: nur Python und Git, die Attrappe faellt weg.
    pfade = {str(os.path.dirname(sys.executable)), os.path.dirname(shutil.which("git"))}
    w["env"]["PATH"] = os.pathsep.join(pfade)
    assert shutil.which("gitleaks", path=w["env"]["PATH"]) is None
    p = lauf(w, "landen", "42")
    assert p.returncode == 2 and "gitleaks nicht geprueft" in p.stderr
    _nichts_gelandet(w)


def test_beispiele_hans_go_mit_marke_endet_laut(w):
    fremd_ticket(w)
    p = lauf(w, "landen", "42", "--beispiele-hans-go", "Hans 2026-11-01: ja")
    assert p.returncode == 2 and "--beispiele-hans-go gilt nicht" in p.stderr
    _nichts_gelandet(w)


def test_beispiele_hans_go_gilt_der_papier_landung_eines_projekt_tickets(w):
    """SYS-FREMD-REPARATUR-01 W1 E2 (Abschnitt A c): die Sperre gilt an der
    Fremd-Reihe (`stand["fremd"]`); der Papier-Weg fuehrt die normale
    Bau-System-Reihe und schreibt den Vermerk am Issue."""
    fremd_ticket(w)
    (w["steuer"] / "antwort.txt").write_text("Antwort\n", encoding="utf-8")
    git(w["steuer"], "add", "antwort.txt")
    git(w["steuer"], "commit", "-m", "Antworten")
    p = lauf(w, "landen", "42", "--papier", "--beispiele-hans-go",
             "Hans 2026-11-01: ja, das Papier-Weg-Go zaehlt")
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"][0]["body"].startswith("Refs #42\n")
    assert [ort(a["cwd"]) for a in aufrufe(w, "pr", "create")] == [ort(w["steuer"])]
    assert "--beispiele-hans-go gilt nicht" not in p.stderr
    assert zustand(w) == "OPEN" and not aufrufe(w, "issue", "close")
    assert "ENTFAELLT" not in p.stdout


def test_tests_schalter_im_fremd_weg_endet_laut(w):
    fremd_ticket(w)
    p = lauf(w, "landen", "42", "--tests", "tests/test_ok.py")
    assert p.returncode == 2 and "--tests gilt nicht" in p.stderr
    _nichts_gelandet(w)


def test_werkstueck_fehlt_landen_nennt_den_befehl(w):
    ticket_setzen(w, MARKE)
    state_setzen(w, klon_fehler=True)
    auf_ersatz(w)
    uebergabe_schreiben(w)
    p = lauf(w, "landen", "42")
    assert p.returncode == 2 and "Werkstueck fehlt" in p.stderr and "werkstueck 42" in p.stderr


def test_nur_pruefen_faehrt_fremd_reihe_ohne_schreiben(w):
    fremd_ticket(w)
    p = lauf(w, "landen", "42", "--nur-pruefen")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "ENTFAELLT (Fremd-Repo)" in p.stdout and "Probelauf ohne Testlauf" in p.stdout
    assert "Projekt-Testlauf:" not in p.stdout
    _nichts_gelandet(w)


def test_halt_marke_laesst_das_ticket_offen(w):
    fremd_ticket(w, HALT)
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"][0]["body"].startswith("Refs Hans-Henschel/kalter-stern#42\n")
    assert s["merges"] == [1] and zustand(w) == "OPEN" and not aufrufe(w, "issue", "close")
    assert "Option für Hans" not in p.stdout            # Marke = Ticket nicht fertig, keine Option


def test_w1a_fremd_telemetrie_steht_genau_einmal(w):
    """W1a R5 (Audit 2): die LANDE-TELEMETRIE-Zeile steht als EIGENER Kommentar,
    genau einmal, und die Landung laeuft (`landen` schreibt keinen Schluss-Kommentar)."""
    fremd_ticket(w, HALT)
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["merges"] == [1] and zustand(w) == "OPEN"
    assert not aufrufe(w, "issue", "close")
    kommentare = [a["argv"] for a in aufrufe(w, "issue", "comment")]
    assert len(kommentare) == 1                      # genau EIN Kommentar
    body = kommentare[0][kommentare[0].index("--body") + 1]
    assert body.startswith("LANDE-TELEMETRIE Ticket #42: ")
    assert "kein Bau-System-Testlauf (Fremd-Reihe)" in body
    assert "Abschluss-Baustein nicht geschrieben (Tracing aus)" in body


def test_w1a_fremd_ausweichzweig_nennt_die_pr_angabe(w):
    """Runde 7: der eigene Kommentar im Ausweichzweig traegt den PR-Link."""
    fremd_ticket(w, HALT)
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    kommentare = [a["argv"] for a in aufrufe(w, "issue", "comment")]
    body = kommentare[0][kommentare[0].index("--body") + 1]
    assert body.count("PR/Landung: ") == 1
    assert "/pull/1" in body


# --- #1077: Aktivierungsmarke grund:aktivierung ----------------------------------------------------

def _abnahme_aufrufe(w):
    return [a["argv"] for a in aufrufe(w, "issue", "edit")
            if "--remove-label" in a["argv"] and HALT in a["argv"]]


def test_aktivierung_landet_mit_refs_nimmt_marken_ab_ticket_bleibt_offen(w):
    fremd_ticket(w, HALT, "grund:aktivierung",
                 body="## Ziel\nDas Ziel\n\n## Wartet auf Hans\nNur die Aktivierung der Warteschlange\n")
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"][0]["body"].startswith("Refs Hans-Henschel/kalter-stern#42\n")
    assert "grund:aktivierung" in p.stdout
    assert "schliesst das" not in p.stdout and "wartet laut Text auf Hans" not in p.stderr
    assert zustand(w) == "OPEN" and not aufrufe(w, "issue", "close")
    assert len(_abnahme_aufrufe(w)) == 1
    assert "Option für Hans: Ticket schließen und archivieren" not in p.stdout


@pytest.mark.parametrize("zweiter_grund", ["grund:ziel", "Grund:sperre"])
def test_aktivierung_mit_zweitem_grund_bleibt_refs(w, zweiter_grund):
    fremd_ticket(w, HALT, "grund:aktivierung", zweiter_grund)
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["prs"][0]["body"].startswith("Refs Hans-Henschel/kalter-stern#42\n")
    assert zustand(w) == "OPEN"
    assert not aufrufe(w, "issue", "close")
    assert _abnahme_aufrufe(w) == []


def test_aktivierung_mit_offenem_unter_ticket_bleibt_refs(w):
    fremd_ticket(w, HALT, "grund:aktivierung", subIssues=unter("OPEN"))
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["prs"][0]["body"].startswith("Refs Hans-Henschel/kalter-stern#42\n")
    assert zustand(w) == "OPEN" and not aufrufe(w, "issue", "close")
    assert _abnahme_aufrufe(w) == []


def test_nach_der_landung_werden_beide_marken_abgenommen(w):
    fremd_ticket(w, HALT, "grund:aktivierung")
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    abnahmen = _abnahme_aufrufe(w)
    assert len(abnahmen) == 1
    e = abnahmen[0]
    assert e[:3] == ["issue", "edit", "42"]
    assert e[e.index("--remove-label") + 1] == HALT
    assert e[e.index("--remove-label", e.index("--remove-label") + 1) + 1] == "grund:aktivierung"
    assert zustand(w) == "OPEN" and not aufrufe(w, "issue", "close")


def test_aktivierung_mit_nichts_kommentar_nimmt_beide_marken_ab_ticket_bleibt_offen(w):
    fremd_ticket(w, HALT, "grund:aktivierung", comments=[{"body": "Wartet auf Hans: Nichts"}])
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert zustand(w) == "OPEN" and not aufrufe(w, "issue", "close")
    abnahmen = _abnahme_aufrufe(w)
    assert len(abnahmen) == 1
    e = abnahmen[0]
    assert e[e.index("--remove-label") + 1] == HALT
    assert e[e.index("--remove-label", e.index("--remove-label") + 1) + 1] == "grund:aktivierung"


def test_abnehmen_scheitert_nur_warnung_exit_unveraendert(w):
    fremd_ticket(w, HALT, "grund:aktivierung")
    state_setzen(w, edit_fehler=True)
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "WARNUNG" in p.stderr and "Marken von Hand abnehmen" in p.stderr
    assert zustand(w) == "OPEN"


def test_blocked_nimmt_nichts_ab(w):
    fremd_ticket(w, HALT, "grund:aktivierung")
    state_setzen(w, mergify="KONFLIKT")
    p = lauf(w, "landen", "42")
    assert p.returncode == 2, p.stdout + p.stderr
    assert zustand(w) == "OPEN"
    assert not aufrufe(w, "issue", "close")
    assert _abnahme_aufrufe(w) == []


def test_offenes_unter_ticket_laesst_das_ticket_offen(w):
    fremd_ticket(w, subIssues=unter("OPEN"))
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert gh_state(w)["prs"][0]["body"].startswith("Refs Hans-Henschel/kalter-stern#42\n")
    assert zustand(w) == "OPEN" and not aufrufe(w, "issue", "close")


def test_nach_der_landung_scheitert_jeder_gh_aufruf_exit_0(w, monkeypatch, capsys):
    # Audit E5: nach LANDED darf kein Netzaufruf (auch kein `gh repo view`) den Weg verlassen; die Landung steht.
    fremd_ticket(w)
    monkeypatch.chdir(w["klon"])
    for name, wert in w["env"].items():
        monkeypatch.setenv(name, wert)
    monkeypatch.setattr(ts, "SKRIPTE", w["steuer"] / "scripts")
    monkeypatch.setattr(ts, "_board_abgleich", lambda: None)
    import welle_merge as wm
    echt_ts_gh, echt_wm_gh = ts._gh, wm._gh
    gelandet = {"ja": False}

    def pr_landen(*a, **k):
        gelandet["ja"] = True
        return types.SimpleNamespace(status="LANDED", message="gelandet", pr=7)

    def ts_gh(*a):
        if gelandet["ja"]:
            sys.exit("ABBRUCH: `gh %s` fehlgeschlagen: Netz weg" % " ".join(a[:2]))
        return echt_ts_gh(*a)

    def wm_gh(args_list, cwd):
        if gelandet["ja"]:
            return types.SimpleNamespace(returncode=1, stdout="", stderr="Netz weg")
        return echt_wm_gh(args_list, cwd)

    monkeypatch.setattr(wm, "pr_landen", pr_landen)
    monkeypatch.setattr(wm, "_gh", wm_gh)
    monkeypatch.setattr(ts, "_gh", ts_gh)
    rc = ts.main(["landen", "42", "--worktrees-dir", str(w["stueck"].parent)])
    assert rc == 0
    assert "Option für Hans: Ticket schließen und archivieren" not in capsys.readouterr().out


def test_graph_pfad_worktrees_dir_gewinnt_steuer_ist_der_skript_ordner(w, monkeypatch):
    fremd_ticket(w)
    # Der Graph ruft aus dem Steuer-Ordner: `landen <nr> --worktrees-dir <Ablage>/<projekt>`.
    monkeypatch.chdir(w["klon"])
    for name, wert in w["env"].items():
        monkeypatch.setenv(name, wert)
    monkeypatch.setattr(ts, "SKRIPTE", w["steuer"] / "scripts")
    monkeypatch.setattr(ts, "_board_abgleich", lambda: None)
    assert ts.main(["landen", "42", "--worktrees-dir", str(w["stueck"].parent)]) == 0
    assert gh_state(w)["merges"] == [1] and zustand(w) == "OPEN"


# --- E6: --papier und weg -------------------------------------------------------------------------

def test_papier_landet_den_steuer_ordner_mit_refs(w):
    fremd_ticket(w)
    (w["steuer"] / "antwort.txt").write_text("Antwort\n", encoding="utf-8")
    git(w["steuer"], "add", "antwort.txt")
    git(w["steuer"], "commit", "-m", "Antworten")
    p = lauf(w, "landen", "42", "--papier")
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"][0]["body"].startswith("Refs #42\n")
    assert [ort(a["cwd"]) for a in aufrufe(w, "pr", "create")] == [ort(w["steuer"])]
    assert "Integritaets-Pruefung" not in p.stdout and "ENTFAELLT" not in p.stdout
    assert zustand(w) == "OPEN" and not aufrufe(w, "issue", "close")
    assert "antwort.txt" in git(w["origin"], "ls-tree", "--name-only", "main").stdout
    assert fremd_zweige(w) == []


def test_papier_mit_werkstueck_angabe_endet_laut(w):
    p = lauf(w, "landen", "42", "--papier", "--worktrees-dir", str(w["stueck"].parent))
    assert p.returncode == 2 and "--papier gilt dem Steuer-Ordner" in p.stderr


# --- Beispiel 4: ohne Marke unveraendert -----------------------------------------------------------

def test_beispiel_4_ohne_marke_gleiche_reihe_pr_im_bau_system(w):
    ticket_setzen(w)
    assert auf_ersatz(w).returncode == 0
    uebergabe_schreiben(w)
    (w["steuer"] / "b.txt").write_text("b\n", encoding="utf-8")
    git(w["steuer"], "add", "b.txt")
    git(w["steuer"], "commit", "-m", "Arbeit")
    p = lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    s = gh_state(w)
    assert s["prs"][0]["body"].startswith("Refs #42\n")
    assert [ort(a["cwd"]) for a in aufrufe(w, "pr", "create")] == [ort(w["steuer"])]
    assert "Integritaets-Pruefung" not in p.stdout and "ENTFAELLT" not in p.stdout
    # E7.10e: kein Fremd-Schritt und kein Repo-Lesen fuer eine Schliessen-Option.
    assert [x["argv"] for x in aufrufe(w, "repo")] == []
    assert not aufrufe(w, "issue", "close")
    assert "gh issue close 42 --repo Hans-Henschel/kalter-stern" not in p.stdout
    assert not (w["tmp"] / "ablage").exists()
    assert "## Werkstück" not in (w["steuer"] / "Auftrag.md").read_text(encoding="utf-8")


# --- E1: fester Ort der gh-Aufrufe ------------------------------------------------------------------

def test_gh_laeuft_immer_im_skript_ordner(monkeypatch):
    gesehen = []

    def run(cmd, **kw):
        gesehen.append(kw["cwd"])
        return subprocess.CompletedProcess(cmd, 0, "ok", "")

    monkeypatch.delenv("KS_GH_BIN", raising=False)
    monkeypatch.setattr(ts.subprocess, "run", run)
    assert ts._gh("issue", "view", "1") == "ok"
    assert gesehen == [str(ts.SKRIPTE)]


# --- #2069 E1: Feld `nach_landen` in ks-projekt.json --------------------------------------------------

def _nach_feld(w, wert):
    """Feld `nach_landen` im Werkstueck setzen und committen (gelandeter Stand)."""
    pfad = w["stueck"] / "ks-projekt.json"
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    daten["nach_landen"] = wert
    pfad.write_text(json.dumps(daten) + "\n", encoding="utf-8")
    git(w["stueck"], "add", "ks-projekt.json")
    git(w["stueck"], "commit", "-m", "nach_landen")


def _landen_mit(w, monkeypatch, status="LANDED"):
    """`landen` im Test-Prozess mit gemockter Landung; liefert (rc, subprocess.run-Aufrufe)."""
    monkeypatch.chdir(w["klon"])
    for name, wert in w["env"].items():
        monkeypatch.setenv(name, wert)
    monkeypatch.setattr(ts, "SKRIPTE", w["steuer"] / "scripts")
    monkeypatch.setattr(ts, "_board_abgleich", lambda: None)
    import welle_merge as wm
    monkeypatch.setattr(wm, "pr_landen", lambda *a, **k: types.SimpleNamespace(status=status, message="m", pr=7))
    # SYS-FIXDIENST-01 (#4768): Der Aufrufer prueft den Kern-Schalter des Hauptordners vor pr_landen
    # (echter git-Aufruf im Fremd-Haupt, der hier die Aufruf-Zaehlung im _haupt verfaelschen wuerde);
    # pr_landen ist ersetzt, daher nur diese Eingangs-Pruefung ersetzen; Prüfung selbst in tests/test_welle_merge_kern_schalter.py
    monkeypatch.setattr(wm, "_haupt_kern_schalter", lambda *_: "")
    echt = subprocess.run
    aufr = []

    def spion(befehl, *a, **k):
        aufr.append((befehl, k.get("cwd")))
        if any(str(arg).endswith("praxis_lauf.py") for arg in befehl):
            # Systemgrenze Praxis-Prozess: kein echter Lauf/Netzzugriff in der Fake-Welt.
            return subprocess.CompletedProcess(befehl, 0)
        return echt(befehl, *a, **k)

    monkeypatch.setattr(ts.subprocess, "run", spion)
    rc = ts.main(["landen", "42", "--worktrees-dir", str(w["stueck"].parent)])
    return rc, aufr


def _im_haupt(w, aufr):
    return [a for a in aufr if a[1] is not None and ort(a[1]) == ort(w["haupt"])]


@pytest.mark.parametrize("status,anzahl,exit_code", [
    ("LANDED", 1, 0), ("NACHZUG_OFFEN", 0, 4),
])
def test_fremd_praxis_grundlauf_im_steuer_ordner(w, monkeypatch, status, anzahl, exit_code):
    """#3236: jedes gelandete Ticket bekommt den Grund-Lauf, erst nach LANDED."""
    fremd_ticket(w)
    rc, aufr = _landen_mit(w, monkeypatch, status=status)
    assert rc == exit_code
    praxis = [(argv, cwd) for argv, cwd in aufr
              if any(str(arg).endswith("praxis_lauf.py") for arg in argv)]
    assert len(praxis) == anzahl
    if anzahl:
        argv, cwd = praxis[0]
        assert argv == [sys.executable, "-X", "utf8", "-u",
                        str(w["steuer"] / "scripts" / "praxis_lauf.py"), "42", "--art", "papier"]
        assert ort(cwd) == ort(w["steuer"])
        assert ort(cwd) != ort(w["stueck"])


def test_nach_landen_feld_fehlt_nichts_neues(w, monkeypatch, capfd):
    fremd_ticket(w)
    rc, aufr = _landen_mit(w, monkeypatch)
    o = capfd.readouterr()
    assert rc == 0 and "nach_landen" not in o.out + o.err
    assert not _im_haupt(w, aufr)


def test_nach_landen_laeuft_im_hauptordner(w, monkeypatch, capfd):
    fremd_ticket(w)
    _nach_feld(w, ["python", "-c", "print('ok')"])
    rc, aufr = _landen_mit(w, monkeypatch)
    o = capfd.readouterr().out
    assert rc == 0 and "ok" in o and "nach_landen: Exit 0" in o
    assert len(_im_haupt(w, aufr)) == 1


def test_nach_landen_rot_gibt_exit_4(w, monkeypatch, capfd):
    fremd_ticket(w)
    _nach_feld(w, ["python", "-c", "import sys;sys.exit(3)"])
    rc, _ = _landen_mit(w, monkeypatch)
    assert rc == ts.EXIT_NACHZUG_OFFEN == 4
    assert "nach_landen: Exit 3" in capfd.readouterr().out


def test_nach_landen_nachzug_offen_fuehrt_nicht_aus(w, monkeypatch, capfd):
    fremd_ticket(w)
    _nach_feld(w, ["python", "-c", "print('ok')"])      # Feld nur im Werkstueck (Ersteinfuehrung)
    rc, aufr = _landen_mit(w, monkeypatch, status="NACHZUG_OFFEN")
    o = capfd.readouterr().out
    assert rc == 4 and "nach_landen uebersprungen: Nachzug offen - selbst ausfuehren:" in o
    zeile = [z for z in o.splitlines() if z.startswith("nach_landen uebersprungen")][0]
    assert "print('ok')" in zeile and zeile.endswith(" in " + str(ts._hauptordner(w["stueck"])))
    assert ort(zeile.rsplit(" in ", 1)[1]) == ort(w["haupt"]) and "nach_landen: Exit" not in o
    assert not _im_haupt(w, aufr)


def test_nach_landen_nachzug_offen_behaelt_argumentgrenzen(w, monkeypatch, capfd):
    import shlex
    fremd_ticket(w)
    _nach_feld(w, ["tools/mein nachlauf.py", "--name", "A B"])
    rc, _ = _landen_mit(w, monkeypatch, status="NACHZUG_OFFEN")
    zeile = [z for z in capfd.readouterr().out.splitlines() if z.startswith("nach_landen uebersprungen")][0]
    text = zeile.split("selbst ausfuehren: ", 1)[1].rsplit(" in ", 1)[0]
    if ts.os.name == "nt":
        assert text == '"tools/mein nachlauf.py" --name "A B"'
    else:
        assert shlex.split(text) == ["tools/mein nachlauf.py", "--name", "A B"]


@pytest.mark.parametrize("wert", ["python x.py", [], ["python", 3], ["bad\0program"]])
def test_nach_landen_ungueltiges_feld_laut(w, monkeypatch, capfd, wert):
    fremd_ticket(w)
    _nach_feld(w, wert)
    rc, aufr = _landen_mit(w, monkeypatch)
    assert rc == 4 and "nach_landen" in capfd.readouterr().err
    assert not _im_haupt(w, aufr)


def test_nach_landen_nicht_startbar(w, monkeypatch, capfd):
    fremd_ticket(w)
    _nach_feld(w, ["gibt-es-nicht-xyz"])
    rc, _ = _landen_mit(w, monkeypatch)
    assert rc == 4 and "nicht startbar" in capfd.readouterr().err


def test_nach_landen_papier_fuehrt_nicht_aus(w):
    fremd_ticket(w)
    _nach_feld(w, ["python", "-c", "print('ok')"])
    # E11: der Bau-System-Praxis-Lauf ist eine eigene Prozessgrenze, nicht
    # der hier verbotene Projekt-Nachlauf. Die Wegwerf-Welt liefert ihn gruen.
    skripte = w["steuer"] / "scripts"
    skripte.mkdir(exist_ok=True)
    (skripte / "praxis_lauf.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    (w["steuer"] / "antwort.txt").write_text("A\n", encoding="utf-8")
    git(w["steuer"], "add", "antwort.txt", "scripts/praxis_lauf.py")
    git(w["steuer"], "commit", "-m", "Antworten")
    p = lauf(w, "landen", "42", "--papier")
    # H3/V7: Der Temp-Pfad enthaelt den Testnamen ("nach_landen"); er ist kein
    # Nachlauf-Beleg. Die echten Nachlauf-Meldungen bleiben ausdruecklich verboten.
    assert p.returncode == 0, p.stdout + p.stderr
    ausgabe = p.stdout + p.stderr
    assert not any(z.startswith(("nach_landen:", "nach_landen uebersprungen:", "WARNUNG nach_landen:"))
                   for z in ausgabe.splitlines())
    assert "print('ok')" not in ausgabe


def test_gl26_vorwaermen_eigener_ordner_ohne_kindprozess(tmp_path, monkeypatch):
    import regeln_index as ri
    import ticket_sitzung as ts
    from test_regeln_index import _kopie_der_regel_welt
    _kopie_der_regel_welt(tmp_path, monkeypatch)
    (tmp_path / "scripts" / "regeln_index.py").write_text("# present\n", encoding="utf-8")
    monkeypatch.setattr(ts, "SKRIPTE", tmp_path / "scripts")
    monkeypatch.delenv("KS_WIEDER_VORWAERMEN_KIND", raising=False)
    calls = []
    original = ts.subprocess.run
    def record(argv, *args, **kwargs):
        if argv[0] == sys.executable:
            calls.append(argv)
        return original(argv, *args, **{**kwargs, **verborgen_kwargs()})
    monkeypatch.setattr(ts.subprocess, "run", record)
    assert ts._erzeugnisse_vorwaermen(tmp_path) is True
    paths = [tmp_path / "regeln" / "MEMORY.md", tmp_path / "scripts" / "regeln_lagen.json",
             ri._uebersicht_pfad()]
    assert all(p.is_file() for p in paths)
    before = [p.stat().st_mtime_ns for p in paths]
    assert ts._erzeugnisse_vorwaermen(tmp_path) is True
    assert [p.stat().st_mtime_ns for p in paths] == before
    assert calls == []


def test_gl26_vorwaermen_fremder_ordner_behaelt_kindprozess(tmp_path, monkeypatch):
    import shutil
    import ticket_sitzung as ts
    source = ts.SKRIPTE
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    # Real foreign generator needs a real Git root as well as repository markers:
    # wurzeln resolves --git-common-dir, even with KS_PAPIER_ROOT set.
    git(tmp_path, "init")
    (tmp_path / "agents").mkdir()
    for name in ("regeln_index.py", "wurzeln.py", "code_root.py", "regeln_lookup.json"):
        shutil.copyfile(source / name, scripts / name)
    shutil.copytree(source / "regeln_quellen", scripts / "regeln_quellen")
    shutil.copytree(source.parent / "regeln", tmp_path / "regeln",
                    ignore=shutil.ignore_patterns("MEMORY.md"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    monkeypatch.setenv("PYTHONPATH", str(source))
    calls = []
    original = ts.subprocess.run
    def record(argv, *args, **kwargs):
        calls.append((argv, kwargs["cwd"]))
        return original(argv, *args, **{**kwargs, **verborgen_kwargs()})
    monkeypatch.setattr(ts.subprocess, "run", record)
    assert ts._erzeugnisse_vorwaermen(tmp_path) is True
    assert len(calls) == 1 and calls[0][0][0] == sys.executable
    assert calls[0][1] == str(tmp_path)
    assert (tmp_path / "regeln" / "MEMORY.md").is_file()
    assert (scripts / "regeln_lagen.json").is_file()
    assert (tmp_path / "docs" / "referenz" / "REFERENZ_Regelkarte-Uebersicht.md").is_file()


def test_gl26_vorwaermen_fehler_bleibt_warnung(tmp_path, monkeypatch, capsys):
    import ticket_sitzung as ts
    import regeln_index as ri
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "regeln_index.py").write_text("# present\n", encoding="utf-8")
    monkeypatch.setattr(ts, "SKRIPTE", scripts)
    monkeypatch.delenv("KS_WIEDER_VORWAERMEN_KIND", raising=False)
    def fail():
        raise ri.ErzeugnisFehler("source unavailable")
    monkeypatch.setattr(ri, "stelle_erzeugnisse_bereit", fail)
    assert ts._erzeugnisse_vorwaermen(tmp_path) is False
    assert "WARNUNG" in capsys.readouterr().out


def test_nach_landen_ausgabe_und_erfolg_unter_verborgenem_start(tmp_path, monkeypatch, capfd):
    """#4329: Nachlauf unter CREATE_NO_WINDOW braucht gesetzte Std-Griffe (stdin=DEVNULL).
    Eingabe der Sitzung ist hier ein offenes, leeres Rohr; das Kind liest sie und meldet nach 5 s
    (eigene Wache im Kind, keine Test-Stoppuhr) Exit 7, wenn kein Ende der Eingabe kommt."""
    import contextlib
    kind = ("import os, sys, threading; print('NL-AUSGABE', flush=True); "
            "w = threading.Timer(5, lambda: os._exit(7)); w.daemon = True; w.start(); "
            "sys.exit(0 if sys.stdin.read() == '' else 1)")
    (tmp_path / "ks-projekt.json").write_text(
        json.dumps({"nach_landen": [sys.executable, "-c", kind]}), encoding="utf-8")
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    monkeypatch.setattr(ts.startkoordination, "einlass", lambda *a, **k: contextlib.nullcontext())
    lese, schreibe = os.pipe()
    os.set_inheritable(lese, True)
    alt = os.dup(0)
    try:
        os.dup2(lese, 0)
        rc = ts._nach_landen(tmp_path, haupt, types.SimpleNamespace(status="LANDED"))
    finally:
        os.dup2(alt, 0)
        os.close(alt)
        os.close(lese)
        os.close(schreibe)
    o = capfd.readouterr().out
    assert "NL-AUSGABE" in o and "nach_landen: Exit 0" in o and rc == 0
