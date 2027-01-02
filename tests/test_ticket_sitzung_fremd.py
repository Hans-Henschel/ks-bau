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

import test_schlank_w3_landen as _landen
from _im_prozess import Schritt, Vorlage, baum_entfernen, im_prozess
from test_schlank_w3_beispiele import SKRIPT, WURZEL, git
from test_ticketweg_e2 import issue_setzen, state_setzen, unter

welt = _landen.welt                                    # Fixture: Bau-System-Fixture wie die Nachbar-Tests
integritaet_im_main = _landen.integritaet_im_main      # autouse: sauberer Integritaets-Checker in main
gh_state = _landen.gh_state

sys.path.insert(0, str(WURZEL / "scripts"))
import ticket_sitzung as ts
from start_hilfe import verborgen_kwargs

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
                              check=False, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300, stdin=subprocess.DEVNULL, **verborgen_kwargs())
    return im_prozess(SKRIPT, argumente, cwd=w["klon"], env=w["env"],
                      fakes={w["tmp"] / "fake_gh.py": VORSATZ + _landen.FAKE})


def ticket_setzen(w, *marken, nr="42", **felder):
    werte = {"number": int(nr), "title": "Probe Ticket", "body": "Das Ziel", "state": "OPEN", "url": URL,
             "labels": [{"name": m} for m in marken]}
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
    assert args.build_cli is None and args.build_model is None
    assert "--build-cli" not in text and "--build-model" not in text
    assert args.workspace_root == str(tmp_path / "werk stueck")
    assert '--plan-modell keins --plan-modell-grund "<Grund im Wortlaut>"' in text
    assert "Mit `--plan-auftrag`" in text
    assert "entfällt `--plan-modell`" in text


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
            sys.exit("ABBRUCH: `gh {}` fehlgeschlagen: Netz weg".format(" ".join(a[:2])))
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
    zeile = next(z for z in o.splitlines() if z.startswith("nach_landen uebersprungen"))
    assert "print('ok')" in zeile and zeile.endswith(" in " + str(ts._hauptordner(w["stueck"])))
    assert ort(zeile.rsplit(" in ", 1)[1]) == ort(w["haupt"]) and "nach_landen: Exit" not in o
    assert not _im_haupt(w, aufr)


def test_nach_landen_nachzug_offen_behaelt_argumentgrenzen(w, monkeypatch, capfd):
    import shlex
    fremd_ticket(w)
    _nach_feld(w, ["tools/mein nachlauf.py", "--name", "A B"])
    _rc, _ = _landen_mit(w, monkeypatch, status="NACHZUG_OFFEN")
    zeile = next(z for z in capfd.readouterr().out.splitlines() if z.startswith("nach_landen uebersprungen"))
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
    # P-B'7b: Der Praxis-Stub ist absichtlich Teil des Papier-Testbaums;
    # geprueft wird der verbotene Projekt-Nachlauf, nicht die Werkzeug-Zuordnung.
    p = lauf(w, "landen", "42", "--papier", "--werkzeug-in-kalter-stern",
             "Papier-Testwelt braucht Praxis-Stub zur Abgrenzung vom Projekt-Nachlauf")
    # H3/V7: Der Temp-Pfad enthaelt den Testnamen ("nach_landen"); er ist kein
    # Nachlauf-Beleg. Die echten Nachlauf-Meldungen bleiben ausdruecklich verboten.
    assert p.returncode == 0, p.stdout + p.stderr
    ausgabe = p.stdout + p.stderr
    assert not any(z.startswith(("nach_landen:", "nach_landen uebersprungen:", "WARNUNG nach_landen:"))
                   for z in ausgabe.splitlines())
    assert "print('ok')" not in ausgabe


# B10-E3a: Auswahl allein im Modul. Abhaengigkeiten: Git, Prozess-/Dateisystemgrenze.
import messdaten_raeumen as mr

MESS_NOW = 2_000_000_000
ALT = "messprotokoll/20200101T120000Z-abcdef123456"


def _messdatei(werk, rel, groesse=10_000_000):
    p = werk / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("wb") as f:
        f.truncate(groesse)
    return p


def _messlaeufe(werk):
    for tag in (1, 2, 3):
        _messdatei(werk, f"messprotokoll/2020010{tag}T120000Z-abcdef123456/gross.bin")
    _messdatei(werk, ALT + "/klein.bin", 9_999_999)
    _messdatei(werk, ALT + "/merken/gross.bin", 12_000_000)
    (werk / ALT / "merken/BEHALTEN").touch()
    _messdatei(werk, "messprotokoll/ohne-muster.bin")


def _mess_m1():
    # Bestehende scharfe Attrappen binden ihre Freigabe an den Wegwerf-Ort.
    return [{"id": "M1", "mechanik": "messdaten", "stellung": "raeumen",
             "go": "Test-Ja", "wurzel": str(ts.wurzeln.systemorte().fremd_ordner / "RTS-BR")}]


@pytest.fixture
def messgrenzen(tmp_path, monkeypatch):
    import orca_ticket as ot
    monkeypatch.setattr(mr, "time", types.SimpleNamespace(time=lambda: MESS_NOW))
    monkeypatch.setattr(mr, "prozess_schnappschuss", list)
    monkeypatch.setattr(ts.wurzeln, "systemorte", lambda: types.SimpleNamespace(
        system_ort=tmp_path, hauptordner=tmp_path / "haupt",
        fremd_ordner=tmp_path / "Bau_System.fremd",
        arbeitsordner_dach=tmp_path / "Bau_System.worktrees",
        installierte_kopie=tmp_path / "ks-bau"))
    monkeypatch.setattr(ot, "raeum_liste_lesen", list)
    messdaten_kommando = mr._kommando
    def nur_namen(argv):
        assert argv[0] == "git" and "fetch" not in argv, "kein echtes gh/Netz"
        return messdaten_kommando(argv)
    monkeypatch.setattr(mr, "_kommando", nur_namen)
    return tmp_path / "haupt/_runtime/messdaten_raeumen"


def _messliste(werk, runtime, pfade=None):
    return mr.messdaten_liste("42", [werk], runtime, pfade=pfade)


# Plan Liste/Beispiel 9: Nachbar r7_cli_ohne_prozessmessung hat nur einen
# Projektpfad; neu: Projekt-Einstellung darf Tagesauswahl nicht einengen.
def test_n3_liste_und_landungszaehlung_ganze_tagesauswahl(messwelt, messgrenzen, monkeypatch, capsys):
    _messlaeufe(messwelt / "zusatz")
    with (messwelt / ".gitignore").open("a") as f:
        f.write("zusatz/\n")
    _messcli(monkeypatch, messwelt, messwelt)
    assert ts.main(["landen", "42", "--messdaten-liste"]) == 0
    assert "entfernbar 2" in capsys.readouterr().out
    ts._nach_landen_raeumen(messwelt, messwelt, "42", types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
    assert "entfernbar 2" in capsys.readouterr().out
    assert ts.main(["landen", "42", "--messdaten-liste", "messprotokoll"]) == 0
    out = capsys.readouterr().out
    assert "entfernbar 1" in out and "eingeschraenkt" in out


@pytest.mark.parametrize("abweichung", ["wurzel", "dach", "unpruefbar"])
def test_m1_landung_anderer_ort_zaehlt_nur(messwelt, messgrenzen, tmp_path, monkeypatch,
                                         abweichung, capsys):
    # Auftrag 1. Naechster: test_b10_e3_landung_mit_testfreigabe_raeumt_nur_alten_lauf;
    # nur neu: formal scharfes M1 an anderem Ort startet kein Kind, schreibt nichts.
    import orca_ticket as ot
    orte = ts.wurzeln.systemorte()
    m1 = _mess_m1()
    if abweichung == "wurzel":
        m1[0]["wurzel"] = str(tmp_path / "anders/RTS-BR")
    elif abweichung == "dach":
        orte.arbeitsordner_dach = tmp_path / "anders.worktrees"
    else:
        # Unpruefbarer Freigabe-Ort; Hauptordner fuer die reine Liste bleibt bekannt.
        del orte.fremd_ordner
    monkeypatch.setattr(ts.wurzeln, "systemorte", lambda: orte)
    monkeypatch.setattr(ot, "raeum_liste_lesen", lambda: m1)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda: True)
    monkeypatch.setattr(ts, "subprocess", types.SimpleNamespace(**{**vars(subprocess),
        "Popen": lambda *a, **k: pytest.fail("Ortsabweichung startet Kind")}))
    vor = _messbestand(messwelt)
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42",
        types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
    assert _messbestand(messwelt) == vor and not messgrenzen.exists()
    out = capsys.readouterr()
    assert "entfernbar" in out.out and not out.err


def test_m1_kind_erbt_bestimmte_orte(messwelt, messgrenzen, tmp_path, monkeypatch):
    # Auftrag 2. Naechster: test_b10_n3_hintergrund_aus_installierter_kopie;
    # nur neu: echtes harmloses Kind importiert wurzeln aus einer installierten Kopie.
    # Kein Raeumskript wird gestartet. 30 s: H6-Haengerschutz, keine Synchronisationspause.
    import shutil
    from pathlib import Path

    import orca_ticket as ot
    haupt = tmp_path / "haupt"
    fremd = tmp_path / "Bau_System.fremd"
    dach = tmp_path / "Bau_System.worktrees"
    installiert = tmp_path / "ks-bau-installiert"
    for p in (haupt, fremd, dach, installiert / "scripts", installiert / "agents"):
        p.mkdir(parents=True, exist_ok=True)
    git(installiert, "init")
    (installiert / "scripts/messdaten_raeumen.py").touch()
    shutil.copy2(ts.wurzeln.__file__, installiert / "scripts/wurzeln.py")
    shutil.copy2(Path(ts.wurzeln.__file__).with_name("code_root.py"),
                 installiert / "scripts/code_root.py")
    orte = types.SimpleNamespace(system_ort=tmp_path, hauptordner=haupt,
        fremd_ordner=fremd, arbeitsordner_dach=dach, installierte_kopie=installiert)
    for key in ("KS_SYSTEM_ORT", "KS_MAIN_ROOT", "MAIN_ROOT", "KS_WORKTREES_ROOT",
                "KS_TICKET_WORKTREES", "KS_FREMD_ABLAGE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(ts.wurzeln, "systemorte", lambda: orte)
    monkeypatch.setattr(ot, "raeum_liste_lesen", lambda: [{"id": "M1", "mechanik": "messdaten",
        "stellung": "raeumen", "go": "Test", "wurzel": str(fremd / "RTS-BR")}])
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda: True)
    def starten(argv, **kw):
        code = ("import sys,json; sys.path.insert(0,sys.argv[1]); import wurzeln; "
                "o=wurzeln.systemorte(); print(json.dumps([o.hauptordner,"
                "o.arbeitsordner_dach,o.fremd_ordner,o.installierte_kopie]))")
        kind = subprocess.Popen(
            [sys.executable, "-c", code, str(installiert / "scripts")],
            cwd=kw["cwd"], env=kw["env"], stdin=kw["stdin"],
            stdout=kw["stdout"], stderr=kw["stderr"], **verborgen_kwargs())
        assert kind.wait(timeout=30) == 0
        return kind
    monkeypatch.setattr(ts, "subprocess", types.SimpleNamespace(
        **{**vars(subprocess), "Popen": starten}))
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42",
        types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
    logs = list(messgrenzen.glob("landung_42_*.log"))
    assert len(logs) == 1
    assert [Path(p) for p in json.loads(logs[0].read_text(encoding="utf-8"))] == [
        haupt, dach, fremd, installiert]
    assert "KS_SYSTEM_ORT" not in os.environ and "KS_FREMD_ABLAGE" not in os.environ


# Plan Landung: Nachbar landung_mit_testfreigabe prueft Ergebnis, nicht
# Startorte. Neu: installierte Kopie, Hauptordner-CWD; kein Rueckfall.
# Testgrenze: prueft Startpfad/CWD und fehlendes Skript, nicht das echte Kind.
@pytest.mark.parametrize("skriptort", ["fehlt", "installiert", "nur_hauptordner"])
def test_b10_n3_hintergrund_aus_installierter_kopie(messwelt, messgrenzen, tmp_path, monkeypatch, capsys, skriptort):
    from pathlib import Path

    import orca_ticket as ot
    haupt = tmp_path / "haupt"
    skript = tmp_path / "ks-bau/scripts/messdaten_raeumen.py"
    haupt.mkdir(exist_ok=True)
    if skriptort != "fehlt":
        vorhanden = skript if skriptort == "installiert" else haupt / "scripts/messdaten_raeumen.py"
        vorhanden.parent.mkdir(parents=True)
        vorhanden.touch()
    monkeypatch.setattr(ot, "raeum_liste_lesen", _mess_m1)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda: True)
    aufrufe = []
    monkeypatch.setattr(ts, "subprocess", types.SimpleNamespace(
        **{**vars(subprocess), "Popen": lambda argv, **kw: aufrufe.append((argv, kw))}))
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42", types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
    out = capsys.readouterr()
    if skriptort == "installiert":
        assert len(aufrufe) == 1
        argv, kw = aufrufe[0]
        assert Path(argv[1]) == skript and Path(kw["cwd"]) == haupt
    else:
        assert not aufrufe and not messgrenzen.exists()
        assert len((out.out + out.err).strip().splitlines()) == 1
        assert "fehlt" in out.out + out.err


def _messcache(runtime, text):
    b = mr.Belege(stand=MESS_NOW - 30)
    b.lesen(text)
    runtime.mkdir(parents=True, exist_ok=True)
    mr._cache_schreiben(runtime / "cache.json", {"format": mr.CACHE_FORMAT, "belege": b.daten()})


def _messcli(monkeypatch, werk, steuer):
    monkeypatch.setattr(ts, "_landeordner_suchen", lambda *_: steuer)
    monkeypatch.setattr(ts, "_ticket_projekt", lambda *_: "RTS-BR")
    monkeypatch.setattr(ts, "_fremd_orte", lambda *_: (werk, steuer))
@pytest.fixture
def messwelt(tmp_path, messgrenzen):
    """E3-1: drei gleiche Arten; auch Anlagezeit ist mit injizierter Uhr alt."""
    werk = tmp_path / "werk"
    werk.mkdir()
    git(werk, "init", "-q")
    (werk / ".gitignore").write_text("messprotokoll/\nfremd/\n", encoding="utf-8")
    (werk / "ks-projekt.json").write_text(json.dumps({
        "nach_landen_raeumen": {"pfade": ["messprotokoll"], "ab_mb": 10}
    }), encoding="utf-8")
    _messlaeufe(werk)
    _messdatei(werk, ALT + "/versioniert.bin")
    _messdatei(werk, "fremd/gross.bin")
    git(werk, "add", ".")
    git(werk, "add", "-f", ALT + "/versioniert.bin")
    return werk


def test_e4_fix9_liste_ohne_projektmarke(messwelt, messgrenzen, monkeypatch, capsys):
    # E4 Liste/Beispiel 9; Nachbar e4_liste_fremdes_projekt_ohne_feld:
    # nur neu: fehlende Marke statt fehlendem Feld; kein None.rstrip-Traceback.
    monkeypatch.setattr(ts, "_landeordner_suchen", lambda *_: messwelt)
    monkeypatch.setattr(ts, "_ticket_projekt", lambda *_: None)
    assert ts.main(["landen", "42", "--messdaten-liste"]) == 2
    err = capsys.readouterr().err
    assert "ABBRUCH" in err and "Projekt-Marke" in err


@pytest.mark.parametrize("pfade", [[], ["messprotokoll"]])
def test_e4_liste_fehlendes_werkstueck_abbruch(tmp_path, messgrenzen, monkeypatch, capsys, pfade):
    # Fehler vorab (E4 Liste/Beispiel 9): fehlendes Werkstueck wird als leere
    # Erfolgsliste ausgegeben. Nachbar e4_liste_fremdes_projekt_ohne_feld:
    # dort fehlt nur die Projekt-Datei in einem vorhandenen Werkstueck.
    werk = tmp_path / "fehlendes-werkstueck"
    _messcli(monkeypatch, werk, tmp_path / "steuer")
    assert ts.main(["landen", "42", "--messdaten-liste", *pfade]) == 2
    ausgabe = capsys.readouterr()
    assert "ABBRUCH" in ausgabe.err and str(werk) in ausgabe.err
    assert "entfernbar" not in ausgabe.out
    assert not werk.exists() and not messgrenzen.exists()


def test_e4_nachlauf_fehlendes_werkstueck_still(tmp_path, messgrenzen, monkeypatch, capsys):
    # E4-1/Entschieden 7, Beispiel 7: Nachlauf kippt nie die Landung.
    # Nachbar e4_nachlauf_ohne_objekt_still: nur neu fehlt auch das Werkstueck.
    werk = tmp_path / "fehlendes-werkstueck"
    monkeypatch.setattr(mr, "messdaten_liste", lambda *a, **k: pytest.fail("Kein Objekt"))
    ts._nach_landen_raeumen(werk, tmp_path / "steuer", "42",
                           types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
    ausgabe = capsys.readouterr()
    assert not ausgabe.out and not ausgabe.err
    assert not werk.exists() and not messgrenzen.exists()


@pytest.mark.parametrize("nachlauf", [False, True])
def test_e4_fix9_eingebetteter_steuerordner_einmal(messwelt, messgrenzen, monkeypatch, capsys, nachlauf):
    # E4 Liste/Nachlauf, Beispiel 9; Nachbar n3_liste_und_landungszaehlung_ganze_tagesauswahl:
    # nur neu: Steuer/_runtime im Werkstueck (ks-bau), keine Doppelzaehlung.
    _messlaeufe(messwelt / "_runtime")
    with (messwelt / ".gitignore").open("a") as f:
        f.write("_runtime/\n")
    _messcli(monkeypatch, messwelt, messwelt)
    monkeypatch.setattr(ts, "_ticket_projekt", lambda *_: "ks-bau")
    if nachlauf:
        ts._nach_landen_raeumen(messwelt, messwelt, "42", types.SimpleNamespace(status="LANDED"), projekt="ks-bau")
    else:
        assert ts.main(["landen", "42", "--messdaten-liste"]) == 0
    out = capsys.readouterr()
    assert "entfernbar 2" in out.out and not out.err
    assert ts._messdaten_kontext(messwelt, messwelt)[0] == [messwelt]


def _messbestand(werk):
    return {p.relative_to(werk).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in werk.rglob("*") if p.is_file()}


def _mess_landeprojekt(w, daten, monkeypatch):
    (w["stueck"] / "ks-projekt.json").write_text(json.dumps(daten), encoding="utf-8")
    ignore = w["stueck"] / ".gitignore"
    ignore.write_text(ignore.read_text(encoding="utf-8") + "\nmessprotokoll/\n", encoding="utf-8")
    git(w["stueck"], "add", "ks-projekt.json", ".gitignore")
    git(w["stueck"], "commit", "-m", "Messdaten-Konfiguration in Wegwerf-Welt")
    # Erst nach dem Aufbau: Landung liest Marken in _ticket_lage statt _ticket_projekt.
    monkeypatch.setattr(ts, "_projekt_aus_marken", lambda *_: "RTS-BR")


def test_b10_e2_5_landung_listet_ohne_loeschen(w, messgrenzen, monkeypatch, capfd):
    # Beispiel 5/E3-1: drei Laeufe statt Festname; ohne M1 auch keine Listenablage.
    fremd_ticket(w)
    _nach_feld(w, ["python", "-c", "pass"])
    daten = json.loads((w["stueck"] / "ks-projekt.json").read_text(encoding="utf-8"))
    daten["nach_landen_raeumen"] = {"pfade": ["messprotokoll"], "ab_mb": 10}
    _mess_landeprojekt(w, daten, monkeypatch)
    _messlaeufe(w["stueck"])
    monkeypatch.setattr(ts, "_ticket_projekt", lambda *_: "RTS-BR")
    monkeypatch.setattr(ts, "_fremd_orte", lambda *_: (w["stueck"], w["steuer"]))
    vor = _messbestand(w["stueck"] / "messprotokoll")
    rc, _ = _landen_mit(w, monkeypatch)
    assert rc == 0
    out = capfd.readouterr().out
    assert "entfernbar 1 (0.010000 GB belegt)" in out and "Obergrenze" in out
    assert _messbestand(w["stueck"] / "messprotokoll") == vor
    assert not messgrenzen.exists()
    assert not (w["steuer"] / "_runtime/42/messdaten_raeumen.json").exists()


def test_b10_e2_6_auswahl_schuetzt_nachweis_klein_versioniert_behalten(messwelt, messgrenzen):
    # Beispiel 6 ersetzt durch E3-1/3/8: Hash schuetzt eine Datei statt E2-Pfadvergleich.
    import hashlib
    genannt = _messdatei(messwelt, ALT + "/genannt.bin", 11_000_000)
    _messcache(messgrenzen, hashlib.sha256(genannt.read_bytes()).hexdigest())
    cache = mr._cache_lesen(messgrenzen / "cache.json")
    mr.pruefsumme(genannt, genannt.stat(), cache)
    mr._cache_schreiben(messgrenzen / "cache.json", cache)
    vor = _messbestand(messwelt)
    liste = _messliste(messwelt, messgrenzen)
    assert [x["rel"] for x in liste["entfernbar"]] == [ALT + "/gross.bin"]
    assert liste["schutz"]["Pruefsumme genannt"]["anzahl"] == 1
    assert {"unter 10 MB", "BEHALTEN", "nicht ignoriert/versioniert", "in keinem Lauf"} <= liste["schutz"].keys()
    assert not liste["fehler"] and _messbestand(messwelt) == vor


def test_b10_e2_7_prozess_haelt_auswahl_landung_bleibt(w, messgrenzen, monkeypatch, capfd):
    # Beispiel 7/E3-5: Halter im alten Lauf statt Sperre des gesamten Messpfads.
    fremd_ticket(w)
    daten = json.loads((w["stueck"] / "ks-projekt.json").read_text(encoding="utf-8"))
    daten["nach_landen_raeumen"] = {"pfade": ["messprotokoll"], "ab_mb": 10}
    _mess_landeprojekt(w, daten, monkeypatch)
    _messlaeufe(w["stueck"])
    monkeypatch.setattr(ts, "_ticket_projekt", lambda *_: "RTS-BR")
    monkeypatch.setattr(ts, "_fremd_orte", lambda *_: (w["stueck"], w["steuer"]))
    monkeypatch.setattr(mr, "prozess_schnappschuss", lambda: [{"name": "probe", "pfade": [str(w["stueck"] / ALT)]}])
    vor = _messbestand(w["stueck"] / "messprotokoll")
    rc, _ = _landen_mit(w, monkeypatch)
    assert rc == 0 and "Halter" in capfd.readouterr().out
    assert _messbestand(w["stueck"] / "messprotokoll") == vor


def test_b10_e2_8_verknuepfung_wird_nicht_verfolgt(messwelt, messgrenzen, tmp_path):
    # Beispiel 8/E3-8: Link jetzt im sonst raeumbaren alten Lauf.
    aussen = tmp_path / "aussen"
    datei = _messdatei(aussen, "fremd.bin")
    link = messwelt / ALT / "link"
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(aussen), str(link))
    else:
        link.symlink_to(aussen, target_is_directory=True)
    vor = datei.stat()
    liste = _messliste(messwelt, messgrenzen)
    assert [x["rel"] for x in liste["entfernbar"]] == [ALT + "/gross.bin"]
    assert any(x["grund"] == "Verknuepfung" for x in liste["uebersprungen"])
    assert (datei.stat().st_size, datei.stat().st_mtime_ns) == (vor.st_size, vor.st_mtime_ns)


def test_b10_e2_9_cli_gleiche_liste_schreibfrei(messwelt, messgrenzen, tmp_path, monkeypatch, capsys):
    # Beispiel 9: scharfe Liste bleibt beim Listenabruf wirkungslos, auch kein neuer Cache.
    import orca_ticket as ot
    steuer = tmp_path / "steuer"
    steuer.mkdir()
    monkeypatch.setattr(ot, "raeum_liste_lesen", _mess_m1)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda: True)
    _messcli(monkeypatch, messwelt, steuer)
    def verboten(*a, **k):
        pytest.fail("Liste erreicht Landung oder Netz")
    monkeypatch.setattr(ts, "_landeordner_pruefen", verboten)
    monkeypatch.setattr(mr, "belege_bauen", verboten)
    vor = (_messbestand(messwelt), _messbestand(steuer))
    liste = _messliste(messwelt, messgrenzen)
    assert ts.main(["landen", "42", "--messdaten-liste"]) == 0
    out = capsys.readouterr().out
    for x in liste["entfernbar"]:
        assert f"{x['pfad']} {x['bytes']} Byte" in out
    assert "entfernbar 1 (0.010000 GB belegt)" in out
    assert ts.main(["landen", "42", "--messdaten-liste", "messprotokoll"]) == 0
    assert (_messbestand(messwelt), _messbestand(steuer)) == vor
    assert not messgrenzen.exists()


# Nachbesserung 1 / Plan Landeerfolg: Nachbar nachlauf_fehler behandelt
# ValueError, nicht SystemExit aus der Produktionsort-Ermittlung.
def test_n2_landung_systemexit_bleibt_erfolgreich(messwelt, messgrenzen, tmp_path, monkeypatch):
    monkeypatch.setattr(ts, "_messdaten_kontext", lambda *a: (_ for _ in ()).throw(SystemExit(2)))
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42",
                           types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")


@pytest.fixture
def messkind(messwelt, messgrenzen, tmp_path, monkeypatch):
    """Nur Prozessgrenze ersetzen; Kind faehrt echten CLI-/Quellschutzweg.

    Vertragsaenderung Punkt 1: Landung meldet nur Logpfad, Ergebnis steht im Log.
    Naechster alter Nachlauf-Test fuhr Modul.lauf direkt im Elternteil.
    """
    from contextlib import redirect_stdout
    andere = tmp_path / "43"
    andere.mkdir()
    # Installations-Grenze: nur Existenz fuer den Start, Ausfuehrung bleibt
    # an der Prozessnaht simuliert und liest nie echte Ticket-/Netzquellen.
    skript = tmp_path / "ks-bau/scripts/messdaten_raeumen.py"
    skript.parent.mkdir(parents=True, exist_ok=True)
    skript.touch()
    aufrufe = []
    # E4: umgebung liefert die Projektidentitaet auch fuer reine Steuerwurzeln.
    tickets = mr.TicketOrte()
    tickets.update({"42": [messwelt], "43": [andere]})
    tickets.ziele = dict(tickets)
    tickets.projekte = {"42": "RTS-BR", "43": "RTS-BR"}
    monkeypatch.setattr(mr, "umgebung", lambda *a, **k: (
        tickets, [], messgrenzen, _mess_m1(), True))
    def starten(argv, **kw):
        aufrufe.append((argv, kw))
        assert argv[2:] == ["--nr", "42", "--ausfuehren", "--json"]
        assert kw["stdin"] == subprocess.DEVNULL and kw["stderr"] == subprocess.STDOUT
        assert kw["start_new_session"] == (os.name != "nt")
        if os.name == "nt":
            assert kw["creationflags"] & subprocess.CREATE_NO_WINDOW
            assert kw["creationflags"] & subprocess.CREATE_NEW_PROCESS_GROUP
        # Echte Auswahl, kein echtes Kind und kein echtes Netz.
        with redirect_stdout(kw["stdout"]):
            mr.main(argv[2:])
        return types.SimpleNamespace(pid=123)
    prozess_api = dict(vars(ts.subprocess))
    prozess_api["Popen"] = starten
    monkeypatch.setattr(ts, "subprocess", types.SimpleNamespace(**prozess_api))
    return aufrufe, andere


def test_b10_e3_landung_sperre_belegt_ueberspringt(messwelt, messgrenzen, messkind, tmp_path, monkeypatch, capsys):
    # Plan Sperre/Landung: Nachbar test_plan_sperre_belegt_landung_ueberspringt
    # prueft nur Modul.lauf; neuer Vertrag: Kind wartet abgekoppelt, Elternteil nie.
    # In diesem Test bekommt nur das simulierte Kind warten=False, damit die
    # echte belegte Sperre sofort antwortet; Produktion wartet im Hintergrund.
    messdaten_lauf = mr.lauf
    monkeypatch.setattr(mr, "lauf", lambda *a, **lauf_kwargs: messdaten_lauf(
        *a, **lauf_kwargs, warten=False, schnappschuss=list))
    import orca_ticket as ot
    monkeypatch.setattr(ot, "raeum_liste_lesen", _mess_m1)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda: True)
    def verboten(*a, **k):
        pytest.fail("Belegte Sperre darf keine Quellen lesen")
    monkeypatch.setattr(mr, "belege_bauen", verboten)
    vor = _messbestand(messwelt)
    messgrenzen.mkdir(parents=True)
    with mr.lauf_sperre(messgrenzen, "raeumen.lock"):
        ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42", types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
    out = capsys.readouterr()
    assert out.out.count("Hintergrund-Nachlauf gestartet") == 1 and not out.err
    assert len(messkind[0]) == 1
    assert _messbestand(messwelt) == vor
    logs = list(messgrenzen.glob("landung_42_*.log"))
    assert len(logs) == 1 and str(logs[0]) in out.out
    assert json.loads(logs[0].read_text())["uebersprungen"][0]["grund"] == "belegt"
    assert {p.name for p in messgrenzen.iterdir()} == {"raeumen.lock", logs[0].name}


def test_b10_e3_landung_mit_testfreigabe_raeumt_nur_alten_lauf(messwelt, messgrenzen, messkind, tmp_path, monkeypatch, capsys):
    # Beispiel 6/E3-1/8/10: Nachbar e2_6 prueft nur die Liste; neu: der echte
    # Nachlauf fuehrt Auswahl, Sperre, Umbenennen und Loeschen in tmp_path aus.
    import orca_ticket as ot
    monkeypatch.setattr(ot, "raeum_liste_lesen", _mess_m1)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda: True)
    # Nur die externe Quellen-Grenze ersetzt; keine echte gh-/fetch-Verbindung.
    monkeypatch.setattr(mr, "belege_bauen", lambda *a, **k: mr.Belege(stand=MESS_NOW))
    vor = _messbestand(messwelt / "messprotokoll")
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42", types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
    out = capsys.readouterr()
    assert "Hintergrund-Nachlauf gestartet" in out.out and not out.err
    logs = list(messgrenzen.glob("landung_42_*.log"))
    assert len(messkind[0]) == 1 and len(logs) == 1 and str(logs[0]) in out.out
    assert len(json.loads(logs[0].read_text())["geraeumt"]) == 1
    nach = _messbestand(messwelt / "messprotokoll")
    assert set(vor) - set(nach) == {ALT.removeprefix("messprotokoll/") + "/gross.bin"}
    assert all(nach[p] == vor[p] for p in nach)
    assert len(list(messgrenzen.glob("*.jsonl"))) == 1
    assert (messgrenzen / "cache.json").exists()


# Nachbesserung 1/2 / E3-8: Nachbar landung_mit_testfreigabe beweist
# Loeschung, nicht Quellschutz aus einem anderen Ticket im echten Kind-CLI.
def test_n2_landung_kind_sieht_fremden_link(messwelt, messgrenzen, messkind, tmp_path, monkeypatch, capsys):
    import orca_ticket as ot
    monkeypatch.setattr(ot, "raeum_liste_lesen", _mess_m1)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda: True)
    monkeypatch.setattr(mr, "belege_bauen", lambda *a, **k: mr.Belege(stand=MESS_NOW))
    link = messkind[1] / "verweis"
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(messwelt / ALT), str(link))
    else:
        link.symlink_to(messwelt / ALT, target_is_directory=True)
    vor = _messbestand(messwelt)
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42", types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
    assert len(messkind[0]) == 1
    logs = list(messgrenzen.glob("landung_42_*.log"))
    result = json.loads(logs[0].read_text())
    assert set(result["eintraege"]) == {"42"} and not result["geraeumt"]
    assert _messbestand(messwelt) == vor
    assert str(logs[0]) in capsys.readouterr().out


@pytest.mark.parametrize("zustand", ["datei_fehlt", "feld_fehlt", "false"])
def test_e4_nachlauf_ohne_objekt_still(messwelt, messgrenzen, tmp_path, monkeypatch, capsys, zustand):
    # P6/E4-1/Entschieden 7. Nachbar andere_projekte_nie_raeumen:
    # fehlende Datei und false bei RTS-BR duerfen auch keine Warnung erzeugen.
    projektdatei = messwelt / "ks-projekt.json"
    if zustand == "datei_fehlt":
        projektdatei.rename(messwelt / "projekt.geparkt")
    else:
        projektdatei.write_text('{}' if zustand == "feld_fehlt" else
                               '{"nach_landen_raeumen":false}', encoding="utf-8")
    monkeypatch.setattr(mr, "messdaten_liste", lambda *a, **k: pytest.fail("Kein Objekt"))
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42",
                           types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
    ausgabe = capsys.readouterr()
    assert not ausgabe.out and not ausgabe.err and not messgrenzen.exists()


@pytest.mark.parametrize("zustand", ["datei_fehlt", "feld_fehlt", "false"])
def test_e4_liste_fremdes_projekt_ohne_feld(messwelt, messgrenzen, monkeypatch, capsys, zustand):
    # P6/E4-1/Beispiel 9; Nachbar b10_e2_9_cli_gleiche_liste_schreibfrei:
    # dort RTS-BR mit Objekt, neu anderes Projekt auch ohne Datei/Feld.
    projektdatei = messwelt / "ks-projekt.json"
    if zustand == "datei_fehlt":
        projektdatei.rename(messwelt / "projekt.geparkt")
    else:
        projektdatei.write_text('{}' if zustand == "feld_fehlt" else
                               '{"nach_landen_raeumen":false}', encoding="utf-8")
    _messcli(monkeypatch, messwelt, messwelt)
    monkeypatch.setattr(ts, "_ticket_projekt", lambda *_: "Neu-Spiel")
    vor = _messbestand(messwelt)
    assert ts.main(["landen", "42", "--messdaten-liste"]) == 0
    assert "entfernbar 1" in capsys.readouterr().out
    assert _messbestand(messwelt) == vor and not messgrenzen.exists()


def test_e4_nachlauf_fremdes_objekt_startet(messwelt, messgrenzen, monkeypatch, tmp_path):
    # P6/Entschieden 7; Nachbar b10_n3_hintergrund_aus_installierter_kopie:
    # dessen Objekt aktiviert nur RTS-BR; jetzt beliebiges freigegebenes Projekt.
    from pathlib import Path

    import orca_ticket as ot
    orte = ts.wurzeln.systemorte()
    skript = Path(orte.installierte_kopie) / "scripts/messdaten_raeumen.py"
    skript.parent.mkdir(parents=True)
    skript.touch()
    Path(orte.hauptordner).mkdir()
    m1 = _mess_m1()
    m1[0]["wurzel"] = str(orte.fremd_ordner)
    monkeypatch.setattr(ot, "raeum_liste_lesen", lambda: m1)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda: True)
    aufrufe = []
    monkeypatch.setattr(ts, "subprocess", types.SimpleNamespace(**{**vars(subprocess),
        "Popen": lambda argv, **kw: aufrufe.append((argv, kw))}))
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42",
                           types.SimpleNamespace(status="LANDED"), projekt="Neu-Spiel")
    assert len(aufrufe) == 1
    assert "--ausfuehren" in aufrufe[0][0]
    assert aufrufe[0][1].get("creationflags", 0) == ((subprocess.CREATE_NO_WINDOW
        | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0)


def test_b10_e3_andere_projekte_nie_raeumen(messwelt, messgrenzen, tmp_path, monkeypatch):
    # V7: E4 ersetzt den festen Projektausschluss durch M1-Umfang.
    # Die Zusicherung bleibt: ausserhalb M1 kein Loeschen/Kindstart/Schreiben;
    # neu erlaubt ist die streng lesende Liste bei einem Objekt-Feld.
    import orca_ticket as ot
    monkeypatch.setattr(ot, "raeum_liste_lesen", _mess_m1)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda: True)
    monkeypatch.setattr(ts, "subprocess", types.SimpleNamespace(**{**vars(subprocess),
        "Popen": lambda *a, **k: pytest.fail("Fremdes Projekt startet Raeum-Kind")}))
    vor = _messbestand(messwelt)
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42", types.SimpleNamespace(status="LANDED"), projekt=PROJEKT)
    assert not messgrenzen.exists() and _messbestand(messwelt) == vor


# R7 notwendigkeit: muss. Betroffen: beide Kernskripte und ihre Testdateien.
# Abhaengigkeiten: lastsicht.messe_prozessbaum, Windows-Fehlerabbildung;
# sonstige Lande-Schritte und Auswahl unveraendert, Doku nur bei falscher Aussage.
def test_b10_e2_r7_cli_ohne_prozessmessung(messwelt, messgrenzen, tmp_path, monkeypatch, capsys):
    # Beispiel 9: Schreibfreiheit der CPU-Messung bleibt; drei Laeufe statt Festname.
    textfile = tmp_path / "textfile-r7"
    textfile.mkdir()
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(textfile))
    monkeypatch.delenv("KS_CPU_JOB", raising=False)
    monkeypatch.delenv("KS_CPU_MESSUNG", raising=False)
    _messcli(monkeypatch, messwelt, messwelt)
    def messen(*a):
        pytest.fail("Liste startet Prozessmessung")
    monkeypatch.setattr(ts.lastsicht, "messe_prozessbaum", messen)
    vor = _messbestand(messwelt)
    for pfade in ([], ["messprotokoll"]):
        assert ts.main(["landen", "42", "--messdaten-liste", *pfade]) == 0
        assert "entfernbar 1" in capsys.readouterr().out
    assert _messbestand(messwelt) == vor and not list(textfile.iterdir())


def test_b10_e2_r7_echte_landung_startet_prozessmessung(monkeypatch):
    """Absicherung R7.2: nur der Listenabruf darf die Messung umgehen.

    Nachbar: test_b10_e2_5_landung_listet_ohne_loeschen prueft die Liste,
    nicht den unveraenderten Mess-Aufruf im Befehlsrahmen (Beispiel 5).
    """
    aufrufe = []
    monkeypatch.setattr(ts.lastsicht, "messe_prozessbaum",
                        lambda art: aufrufe.append(art))
    monkeypatch.setattr(ts, "cmd_landen", lambda args: aufrufe.append(args.nr) or 0)
    assert ts.main(["landen", "42"]) == 0
    assert aufrufe == ["landen", "42"]


@pytest.mark.parametrize("wert", [None, {}, {"pfade": ["../fremd"], "ab_mb": 10},
                                  {"pfade": ["/tmp"], "ab_mb": 10},
                                  {"pfade": ["D:/fremd"], "ab_mb": 10},
                                  {"pfade": ["."], "ab_mb": 10},
                                  {"pfade": [], "ab_mb": 10},
                                  {"pfade": ["messprotokoll"], "ab_mb": -1}])
def test_b10_e2_feld_fehlt_oder_ungueltig_nichts_geschrieben(messwelt, messgrenzen, tmp_path, capsys, wert):
    # Beispiel 5/Plan Projektfeld: keine Seiteneffekte bei fehlender/ungueltiger Konfiguration.
    (messwelt / "ks-projekt.json").write_text(json.dumps({} if wert is None else {"nach_landen_raeumen": wert}), encoding="utf-8")
    vor = _messbestand(messwelt)
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42", types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
    out = capsys.readouterr()
    assert not (tmp_path / "steuer").exists() and not messgrenzen.exists()
    assert _messbestand(messwelt) == vor
    if wert is None:
        assert not out.out and not out.err
    else:
        assert "nach_landen_raeumen" in out.err


@pytest.mark.parametrize("art", ["datei", "ordner"])
def test_b10_e2_verschwunden_zaehlt_fehler_und_laeuft_weiter(messwelt, messgrenzen, monkeypatch, art):
    # E3-4/Plan Dateistand: E3 sperrt die unlesbare Einheit statt E2-Teilsumme.
    messdaten_inventar = mr.inventar
    def rennen(wurzel):
        ds, ls, schutz = messdaten_inventar(wurzel)
        if art == "datei":
            (messwelt / ALT / "gross.bin").unlink()
        else:
            shutil.rmtree(messwelt / ALT)
        return ds, ls, schutz
    monkeypatch.setattr(mr, "inventar", rennen)
    liste = _messliste(messwelt, messgrenzen)
    assert liste["fehler"] and not liste["entfernbar"]
    assert (messwelt / "messprotokoll/20200103T120000Z-abcdef123456/gross.bin").exists()


@pytest.mark.parametrize("fehler", ["feld", "ablage", "abbruch", "defektes-log"])
def test_b10_e2_listenfehler_aendert_landeexit_nicht(w, messgrenzen, monkeypatch, capfd, fehler):
    # Beispiel 5/7: Schreibablage entfaellt; Fehler jetzt an der Modul-Systemgrenze.
    fremd_ticket(w)
    daten = json.loads((w["stueck"] / "ks-projekt.json").read_text(encoding="utf-8"))
    daten["nach_landen_raeumen"] = {"pfade": ["../fremd"] if fehler == "feld" else ["messprotokoll"], "ab_mb": 10}
    _mess_landeprojekt(w, daten, monkeypatch)
    monkeypatch.setattr(ts, "_ticket_projekt", lambda *_: "RTS-BR")
    monkeypatch.setattr(ts, "_fremd_orte", lambda *_: (w["stueck"], w["steuer"]))
    class DefekterFehler(OSError):
        def __str__(self):
            raise ValueError("Fehlertext nicht lesbar")
    def nicht_lesbar(*a, **k):
        if fehler == "defektes-log":
            raise DefekterFehler()
        if fehler == "abbruch":
            raise KeyboardInterrupt("Listenabruf abgebrochen")
        raise OSError("Modul nicht lesbar")
    if fehler != "feld":
        monkeypatch.setattr(mr, "messdaten_liste", nicht_lesbar)
    rc, _ = _landen_mit(w, monkeypatch)
    assert rc == 0 and "nach_landen_raeumen" in capfd.readouterr().err


def test_b10_e2_binaerer_nachweis_und_git_budget(messwelt, messgrenzen, monkeypatch):
    # E3-2/Plan Liste: binaere Kennung kommt aus bestehendem Verzeichnis; kein erneutes Inhaltslesen.
    _messcache(messgrenzen, "\x00" + ALT + "\x00")
    aufrufe = []
    messdaten_git = mr.git
    def zaehlen(repo, *a):
        aufrufe.append(a)
        return messdaten_git(repo, *a)
    monkeypatch.setattr(mr, "git", zaehlen)
    liste = _messliste(messwelt, messgrenzen, ["messprotokoll", ALT + "/merken"])
    assert not liste["entfernbar"] and not liste["fehler"]
    assert liste["schutz"]["Lauf-Kennung genannt"]["anzahl"] >= 1
    assert len(aufrufe) == 2 and all(a[0] == "ls-files" for a in aufrufe)


def test_b10_e2_9_expliziter_pfad_vor_projektfeld(messwelt, messgrenzen, monkeypatch, capsys):
    # Beispiel 9: explizite Pfade funktionieren weiter vor dem Projektfeld; E3 erkennt nur Laeufe.
    (messwelt / "ks-projekt.json").write_text("{}", encoding="utf-8")
    _messcli(monkeypatch, messwelt, messwelt)
    vor = _messbestand(messwelt)
    assert ts.main(["landen", "42", "--messdaten-liste", "messprotokoll"]) == 0
    assert "entfernbar 1 (0.010000 GB belegt)" in capsys.readouterr().out
    assert _messbestand(messwelt) == vor and not messgrenzen.exists()


@pytest.mark.parametrize("status", ["NACHZUG_OFFEN", "BLOCKED"])
def test_b10_e2_nur_landed_erzeugt_liste(messwelt, messgrenzen, tmp_path, status):
    # Beispiel 5: weiterhin kein Nachlauf bei NACHZUG_OFFEN/BLOCKED, auch kein Cache.
    ts._nach_landen_raeumen(messwelt, tmp_path / "steuer", "42", types.SimpleNamespace(status=status), projekt="RTS-BR")
    assert not (tmp_path / "steuer").exists() and not messgrenzen.exists()


@pytest.mark.parametrize("variante", ["case", "nfd", "json", "json-doppelt", "utf16", "utf16-le", "utf16-be", "farbe"])
def test_b10_e2_r2_nachweis_schreibweisen(messwelt, messgrenzen, variante):
    # Fehler: bisheriger Nachbar test_b10_e2_binaerer_nachweis_und_git_budget
    # prueft keine Schreibvarianten/UTF-16/Farb-Konfiguration (Beispiel 6).
    import unicodedata
    # E3-2: wirklich raeumbarer alter Lauf; Gegenprobe vor jedem Beleg.
    rel = ALT + "/Gr\u00f6\u00dfe.bin"
    with (messwelt / rel).open("wb") as f:
        f.truncate(10_000_000)
    text = rel
    if variante == "case":
        text = rel.upper().replace("/", "\\")
    elif variante == "nfd":
        text = unicodedata.normalize("NFD", rel)
    elif variante == "json":
        text = json.dumps({"pfad": rel.replace("/", "\\")})
    elif variante == "json-doppelt":
        text = json.dumps({"pfad": rel}).replace("\\u", "\\\\u")
    elif variante == "farbe":
        git(messwelt, "config", "color.grep", "always")
    (messwelt / "beleg-r2.txt").write_text(text, encoding=variante.replace("utf16", "utf-16") if variante.startswith("utf16") else "utf-8")
    git(messwelt, "add", "beleg-r2.txt")
    assert rel in [x["rel"] for x in _messliste(messwelt, messgrenzen)["entfernbar"]]
    # Echter Arbeitsdatei-Leser statt textlosem Cache; UTF-16/NUL-Normalisierung.
    cache = {}
    belege = mr.belege_bauen([], [messwelt], cache)
    assert not belege.arbeitsfehler
    messgrenzen.mkdir(parents=True, exist_ok=True)
    mr._cache_schreiben(messgrenzen / "cache.json", cache)
    liste = _messliste(messwelt, messgrenzen)
    assert rel not in [x["rel"] for x in liste["entfernbar"]]
    assert liste["schutz"]["Lauf-Kennung genannt"]["anzahl"] >= 2
    assert (messwelt / rel).exists() and not liste["fehler"]


@pytest.mark.parametrize("art", ["zugriff", "fehlend", "leer"])
def test_b10_e2_r2_unlesbarer_nachweis_sperrt_auswahl(messwelt, messgrenzen, monkeypatch, art):
    # Nachbar: binaerer_nachweis_und_git_budget; neu: Lesefehler statt stiller Entwarnung (6).
    from pathlib import Path
    # E3-4: frische Quellen scheitern laut; streng lesende Liste ohne Cache
    # nennt hingegen ausdruecklich die ungepruefte Obergrenze (Plan Liste).
    (messwelt / "beleg.json").write_bytes(b"" if art == "leer" else b"Beleg")
    git(messwelt, "add", "beleg.json")
    if art == "fehlend":
        (messwelt / "beleg.json").unlink()
    # R4 liest blockweise via open; dieselbe OS-Lesegrenze und dieselbe
    # strikte Fehlersperre wie zuvor, keine Abschwaechung der Pruefung.
    original_open = Path.open
    def gesperrt(p, *a, **kw):
        if p.name == "beleg.json" and art != "fehlend":
            raise PermissionError("Test: Nachweis gesperrt")
        return original_open(p, *a, **kw)
    monkeypatch.setattr(Path, "open", gesperrt)
    if art == "fehlend":
        # Geloeschte Arbeitsdateien sind keine Quelle; unlesbare Refs prueft
        # test_e3_4_gh_seite_und_ref_unlesbar im Modul-Test.
        liste = _messliste(messwelt, messgrenzen)
        assert not liste["belege_geprueft"] and liste["obergrenze"]
    else:
        # Arbeitsdateifehler wird mit Quellpfad erfasst; frische Raeumlaeufe
        # sperren damit alle Tickets, reine Listen bleiben Obergrenzen.
        b = mr.belege_bauen([], [messwelt], {})
        assert str(messwelt.absolute()) in b.arbeitsfehler
        assert "Nachweis gesperrt" in b.arbeitsfehler[str(messwelt.absolute())]
    assert (messwelt / ALT / "gross.bin").exists()


def test_b10_e2_r2_fehlender_messordner_leer(messwelt, messgrenzen, monkeypatch, capsys):
    # Nachbar: verschwunden_zaehlt_fehler_und_laeuft_weiter; neu: fehlt schon vor Beginn (9).
    # Beispiel 9: kein versionierter Nachweis entfernt; drei Test-Laeufe raeumen.
    git(messwelt, "rm", "--cached", "-f", ALT + "/versioniert.bin")
    shutil.rmtree(messwelt / "messprotokoll")
    _messcli(monkeypatch, messwelt, messwelt)
    vor = _messbestand(messwelt)
    assert ts.main(["landen", "42", "--messdaten-liste"]) == 0
    assert "entfernbar 0" in capsys.readouterr().out
    assert _messbestand(messwelt) == vor


def test_b10_e2_r2_nested_repo_nicht_untersucht(messwelt, messgrenzen, capsys):
    # Nachbar: verknuepfung_wird_nicht_verfolgt; neu: Git-Verzeichnis statt Verknuepfung (8/9).
    kopie = messwelt / "messprotokoll/kopie"
    kopie.mkdir()
    git(kopie, "init", "-q")
    with (kopie / "gross.bin").open("wb") as f:
        f.truncate(10_000_000)
    vor = _messbestand(messwelt)
    # E3-8: fest benanntes Repo liegt in keinem Lauf und bleibt.
    liste = _messliste(messwelt, messgrenzen)
    ts._messdaten_ausgeben(liste, dateien=True)
    assert "in keinem Lauf" in capsys.readouterr().out
    assert "messprotokoll/kopie/gross.bin" not in [d["rel"] for d in liste["entfernbar"]]
    assert not liste["fehler"]
    assert _messbestand(messwelt) == vor


def test_b10_e2_r2_pipe_sonderzeichen(messwelt, messgrenzen, monkeypatch):
    # Nachbar: cli_gleiche_liste_schreibfrei; neu: echte cp1252-Pipe statt UTF-8-Capture (9).
    import io
    # Beispiel 9: Sonderzeichen muss wirklich in der Kandidaten-Ausgabe stehen.
    rel = ALT + "/a\u2192b.bin"
    with (messwelt / rel).open("wb") as f:
        f.truncate(10_000_000)
    _messcli(monkeypatch, messwelt, messwelt)
    puffer = io.BytesIO()
    with io.TextIOWrapper(puffer, encoding="cp1252") as pipe:
        monkeypatch.setattr(sys, "stdout", pipe)
        assert ts.main(["landen", "42", "--messdaten-liste"]) == 0
        pipe.flush()
        assert str(messwelt / rel) in puffer.getvalue().decode("utf-8")
        assert (messwelt / rel).exists()
        assert "nur Liste, nichts geloescht" in puffer.getvalue().decode("utf-8")


@pytest.mark.parametrize("text", [r"messprotokoll\u2024_lauf\gross.bin",
                                  r"messprotokoll\\u2024_lauf\\gross.bin"])
def test_b10_e2_r3_literal_u_nachweis(messwelt, messgrenzen, text):
    # Fehler vorab: r2_nachweis_schreibweisen prueft Escapes, nicht literale u2024-Namen (6).
    rel = ALT + "/u2024_lauf/gross.bin"
    text = text.replace("messprotokoll", ALT.replace("/", "\\\\"))
    p = messwelt / rel
    p.parent.mkdir()
    with p.open("wb") as f:
        f.truncate(10_000_000)
    (messwelt / "beleg.json").write_text(text, encoding="utf-8")
    assert rel in [x["rel"] for x in _messliste(messwelt, messgrenzen)["entfernbar"]]
    cache = {}
    b = mr.belege_bauen([], [messwelt], cache)
    assert not b.arbeitsfehler
    messgrenzen.mkdir(parents=True, exist_ok=True)
    mr._cache_schreiben(messgrenzen / "cache.json", cache)
    liste = _messliste(messwelt, messgrenzen)
    assert rel not in [x["rel"] for x in liste["entfernbar"]]
    assert liste["schutz"]["Lauf-Kennung genannt"]["anzahl"] >= 2
    assert (messwelt / rel).exists()


@pytest.mark.parametrize("trenner", [r"\/", "//", r"/\\/"])
def test_b10_e2_r3_gemischte_trenner(messwelt, messgrenzen, trenner):
    # Fehler vorab: r2_nachweis_schreibweisen prueft keine JSON-escapten Slashes (6).
    # Eigenen Beleg hinzufuegen: der Fixture-Beleg fuer genannt.bin bleibt
    # erhalten; die strikte Leer-Auswahl prueft weiterhin beide Schutzfaelle.
    (messwelt / "trenner.json").write_text(
        ALT.replace("/", trenner) + trenner + "gross.bin", encoding="utf-8")
    git(messwelt, "add", "trenner.json")
    # E3-2: Kennung schuetzt unabhaengig von Trennern aus bestehendem Cache.
    _messcache(messgrenzen, (messwelt / "trenner.json").read_text(encoding="utf-8"))
    liste = _messliste(messwelt, messgrenzen)
    assert liste["schutz"]["Lauf-Kennung genannt"]["anzahl"] >= 1
    assert not liste["entfernbar"]


def test_b10_e2_r3_pfad_case_echte_schreibweise(messwelt, messgrenzen):
    # Beispiel 9: neuer Pfadfilter darf mit anderer Schreibweise nicht leer sein.
    liste = _messliste(messwelt, messgrenzen, ["MessProtokoll"])
    assert [d["rel"] for d in liste["entfernbar"]] == [ALT + "/gross.bin"]
    assert not liste["fehler"]


def test_b10_e2_r3_ohne_kandidaten_keine_inhalte(messwelt, messgrenzen, monkeypatch):
    # Fehler vorab: r2_fehlender_messordner prueft nicht Git-interne Inhaltslesung (9).
    echtes_git = mr.git
    aufrufe = []
    def git_nur_namen(*a, **kw):
        aufrufe.append(a)
        assert a[1] == "ls-files", "Liste darf keine Blobs lesen"
        return echtes_git(*a, **kw)
    def verboten(*a, **kw):
        pytest.fail("Ohne Kandidaten duerfen keine Nachweisinhalte gelesen werden")
    # Beispiel 9/E3 Liste: Cache lesen erlaubt, neue Nachweisinhalte nie.
    monkeypatch.setattr(mr, "git", git_nur_namen)
    monkeypatch.setattr(mr, "_text_datei", verboten)
    monkeypatch.setattr(mr, "_blobs", verboten)
    liste = _messliste(messwelt, messgrenzen, ["nie-angelegt"])
    assert not liste["entfernbar"] and not liste["fehler"]
    assert len(aufrufe) == 2 and all(a[1] == "ls-files" for a in aufrufe)


# R4, notwendigkeit: muss. Betroffen: diese Tests, ticket_sitzung.py,
# docs/tech/scripts/11c_ticket_sitzung.md. Abhaengigkeiten unveraendert:
# Git-Index, prozess_halter, utils; ende/wegwerf und weitere Dateien: leer.
# Blockbudget: 64 KiB (R4 begrenzter Speicher); Ueberlappung in bereits
# normalisierten Bytes = laengster Kandidatenpfad, unabhaengig von UTF-16/Trennerzahl.
def test_b10_e2_r4_sonderzeichen_eigene_gruppe(messwelt, messgrenzen, capsys):
    # Fehler vorab: r2_nachweis_schreibweisen schuetzt nur bei Treffer im Text;
    # neu: Nicht-ASCII ohne Nachweis bleibt immer erhalten (Beispiel 6).
    rel = "messprotokoll/Gr\u00f6\u00dfe.bin"
    with (messwelt / rel).open("wb") as f:
        f.truncate(10_000_000)
    # E3-8 ersetzt die alte Zeichen-Erlaubtliste durch Lauf-Erkennung.
    liste = _messliste(messwelt, messgrenzen)
    assert rel not in [x["rel"] for x in liste["entfernbar"]]
    assert liste["schutz"]["in keinem Lauf"]["anzahl"] >= 2
    ts._messdaten_ausgeben(liste, dateien=True)
    assert "in keinem Lauf" in capsys.readouterr().out
    assert (messwelt / rel).exists() and not liste["fehler"]


@pytest.mark.parametrize("kodierung,versatz", [("ascii", 0), ("utf-16-le", 1), ("utf-16-be", 1)])
def test_b10_e2_r4_rohbytes_ohne_dekodieren(messwelt, messgrenzen, kodierung, versatz):
    # Fehler vorab: binaerer_nachweis_und_git_budget deckt weder ungeraden
    # UTF-16-Versatz noch ungueltige BOM-Binaerdaten ab (Beispiel 6).
    text = ALT.replace("/", r"\/\\") + r"\/\\gross.bin"
    (messwelt / "beleg-r4.bin").write_bytes(
        b"\xff\xfe\xff" + b"x" * versatz + text.encode(kodierung) + b"\xff")
    git(messwelt, "add", "beleg-r4.bin")
    # E3-2: Beleg-Verzeichnis extrahiert Kennungen auch aus binaerem UTF-16.
    _messcache(messgrenzen, (messwelt / "beleg-r4.bin").read_bytes().decode("utf-8", "replace"))
    liste = _messliste(messwelt, messgrenzen)
    assert not liste["fehler"] and not liste["entfernbar"]
    assert liste["schutz"]["Lauf-Kennung genannt"]["anzahl"] >= 1


def test_b10_e2_r4_blockweise_mit_ueberlappung(messwelt, messgrenzen, monkeypatch):
    # Fehler vorab: r3_ohne_kandidaten prueft keine Speichergrenze mit Kandidaten;
    # neu: nur begrenzte reads, Treffer ueber Blockgrenze trotz UTF-16/Trennern (6).
    from pathlib import Path
    pfad = messwelt / "beleg-block.bin"
    text = (ALT + "/gross.bin").encode("utf-16-be")
    pfad.write_bytes(b"x" * (64 * 1024 - 15) + text + b"x" * (2 * 64 * 1024))
    git(messwelt, "add", pfad.name)
    original_open = Path.open
    groessen = []
    class BlockLeser:
        def __enter__(self):
            self.datei = original_open(pfad, "rb")
            return self
        def __exit__(self, *args):
            self.datei.close()
        def read(self, n=-1):
            # E3 liest einmal je Blob/Arbeitsdatei, nicht mehr E2s 64-KiB-Suche.
            groessen.append(n)
            return self.datei.read(n)
    def oeffnen(p, *a, **kw):
        return BlockLeser() if p == pfad else original_open(p, *a, **kw)
    monkeypatch.setattr(Path, "open", oeffnen)
    # E3-2: der ueber der alten Blockgrenze liegende Nachweis bleibt wirksam.
    belege = mr.belege_bauen([], [messwelt], {})
    assert groessen
    _messcache(messgrenzen, " ".join(belege.kennungen))
    liste = _messliste(messwelt, messgrenzen)
    assert not liste["fehler"] and not liste["entfernbar"]


def test_b10_e2_r4_untermodul_nicht_oeffnen(messwelt, messgrenzen, monkeypatch, capsys):
    # Fehler vorab: r2_nested_repo prueft ignoriertes Repo, nicht Index-Modus 160000 (8/9).
    from pathlib import Path
    modul = messwelt / "vendor"
    modul.mkdir()
    git(modul, "init", "-q")
    (modul / "datei.txt").write_text("Untermodul", encoding="utf-8")
    git(modul, "add", ".")
    git(modul, "-c", "user.name=probe", "-c", "user.email=probe@invalid", "commit", "-qm", "Probe")
    git(messwelt, "add", "vendor")
    assert "160000" in git(messwelt, "ls-files", "--stage", "vendor").stdout
    original_open = Path.open
    def oeffnen(p, *a, **kw):
        assert p != modul, "Untermodul darf nicht geoeffnet werden"
        return original_open(p, *a, **kw)
    monkeypatch.setattr(Path, "open", oeffnen)
    # Beispiel 8/9: reine Liste oeffnet keine Beleg-Inhalte, auch kein Untermodul.
    liste = _messliste(messwelt, messgrenzen)
    assert not liste["fehler"]
    assert [x["rel"] for x in liste["entfernbar"]] == [ALT + "/gross.bin"]
    ts._messdaten_ausgeben(liste)
    assert "Obergrenze" in capsys.readouterr().out


@pytest.mark.parametrize("rel", ["SECRET.KEY", "sub/.ENV", "sub/a.KEY", "sub/.EnV.local",
                                   "sub/.SsH/config", ".AwS/config", "sub/.AzUrE/config"])
def test_b10_e2_r4_zugangsdaten_nie_oeffnen(messwelt, messgrenzen, monkeypatch, rel):
    # Fehler vorab: r2_unlesbarer_nachweis deckt keine Ausschluesse ab;
    # neu: Namenpruefung vor jedem Oeffnen, auch Gross-/Mischschreibung (6).
    from pathlib import Path
    p = messwelt / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    # Ausschliesslich synthetischer Testinhalt im Wegwerf-Ordner, keine Zugangsdaten.
    p.write_text("synthetischer Platzhalter", encoding="ascii")
    git(messwelt, "add", "-f", rel)
    original_open = Path.open
    def oeffnen(pfad, *a, **kw):
        assert pfad != p, "Geschuetzter Pfad darf nicht geoeffnet werden"
        return original_open(pfad, *a, **kw)
    monkeypatch.setattr(Path, "open", oeffnen)
    # E3-4/Plan Geheimnisse: frische Arbeits-Belege und reine Liste bleiben sicher.
    mr.belege_bauen([], [messwelt], {})
    liste = _messliste(messwelt, messgrenzen)
    assert not liste["fehler"]
    assert [x["rel"] for x in liste["entfernbar"]] == [ALT + "/gross.bin"]


def test_b10_e2_r4_utils_frischer_prozess(messwelt, messgrenzen, tmp_path):
    # Fehler vorab: 5_landung_listet hat utils bereits importiert; neu: isolierter
    # Importpfad im frischen Prozess. V1-Abweichung: genau diese Prozess-Isolation
    # ist der geforderte Schutz, im gemeinsamen Testprozess nicht belegbar (5).
    steuer = tmp_path / "steuer-frisch"
    code = '''
import sys, types
from pathlib import Path
scripts, werk, steuer = sys.argv[1:]
sys.path.insert(0, scripts)
import ticket_sitzung as ts
import orca_ticket as ot
# Beispiel 5/9: keine E2-Listenablage mehr; Nachlauf bleibt auch ohne utils lesend.
sys.modules.pop("utils", None)
sys.path[:] = [p for p in sys.path if p and Path(p).resolve() != ts.SKRIPTE.parent]
ts.wurzeln.systemorte = lambda: types.SimpleNamespace(hauptordner=Path(steuer), installierte_kopie=Path(steuer) / "ks-bau")
ot.raeum_liste_lesen = lambda: []
ts.messdaten_raeumen.prozess_schnappschuss = lambda: []
ts.messdaten_raeumen.time = types.SimpleNamespace(time=lambda: 2_000_000_000)
ts._nach_landen_raeumen(Path(werk), Path(steuer), "42", types.SimpleNamespace(status="LANDED"), projekt="RTS-BR")
assert not Path(steuer).exists(), "Streng lesender Nachlauf hat geschrieben"
'''
    p = subprocess.run([sys.executable, "-I", "-c", code, str(ts.SKRIPTE), str(messwelt), str(steuer)],
                       check=False, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    assert p.returncode == 0, p.stdout + p.stderr
    assert "entfernbar 1" in p.stdout and "WARNUNG" not in p.stderr


# R5: notwendigkeit muss. Nur ticket_sitzung.py, diese Tests und 11c-Doku;
# Abhaengigkeiten Git/prozess_halter/utils unveraendert, weitere Stellen leer.
@pytest.mark.parametrize("name", ["a&b.bin", "a'b.bin", "a[b].bin", "a+b.bin", "Gr\u00f6sse.bin"])
def test_b10_e2_r5_erlaubtliste_sonderzeichen(messwelt, messgrenzen, capsys, name):
    # Fehler vorab: r4_sonderzeichen_eigene_gruppe schuetzt nur Nicht-ASCII;
    # neu: auch ASCII ausserhalb der Erlaubtliste bleibt erhalten (Beispiel 6).
    rel = "messprotokoll/" + name
    with (messwelt / rel).open("wb") as f:
        f.truncate(10_000_000)
    erlaubt = ALT + "/Az 09._- datei.bin"
    with (messwelt / erlaubt).open("wb") as f:
        f.truncate(10_000_000)
    # E3-8 statt E2-Zeichenliste: Festname bleibt, nur alter Lauf ist raeumbar.
    liste = _messliste(messwelt, messgrenzen)
    assert rel not in {x["rel"] for x in liste["entfernbar"]}
    assert {x["rel"] for x in liste["entfernbar"]} == {erlaubt, ALT + "/gross.bin"}
    ts._messdaten_ausgeben(liste, dateien=True)
    out = capsys.readouterr().out
    assert "in keinem Lauf" in out and not liste["fehler"]
    assert (messwelt / rel).stat().st_size == 10_000_000


@pytest.mark.parametrize("kodierung", ["ascii", "utf-16-le", "utf-16-be"])
def test_b10_e2_r5_markdown_escape_ohne_trenner(messwelt, messgrenzen, kodierung):
    # Fehler vorab: r3_gemischte_trenner prueft keine Markdown-Escapes vor _;
    # neu: Treffer ueber 64-KiB-Grenze ohne Trenner auf beiden Seiten (6).
    rel = "messprotokoll/lauf_1/gross.bin"
    (messwelt / "messprotokoll/lauf_1").mkdir()
    with (messwelt / rel).open("wb") as f:
        f.truncate(10_000_000)
    # E3-2: die Laufkennung ersetzt den kompletten Pfadvergleich aus E2.
    text = ALT.replace("/", r"\/") + r"/LAUF\_1\\GROSS.BIN"
    (messwelt / "markdown.bin").write_bytes(
        b"x" * (64 * 1024 - 15) + text.encode(kodierung))
    git(messwelt, "add", "markdown.bin")
    _messcache(messgrenzen, (messwelt / "markdown.bin").read_bytes().decode("utf-8", "replace"))
    liste = _messliste(messwelt, messgrenzen)
    assert not liste["entfernbar"] and not liste["fehler"]
    assert liste["schutz"]["Lauf-Kennung genannt"]["anzahl"] >= 1
    assert (messwelt / rel).stat().st_size == 10_000_000


@pytest.mark.parametrize("grund", ["BEHALTEN", "Verknuepfung", "ausserhalb"])
def test_b10_e2_r5_uebersprungener_messordner_mit_grund(messwelt, messgrenzen, tmp_path, monkeypatch, capsys, grund):
    # Fehler vorab: r2_nested_repo meldet nur verschachteltes Git, nicht
    # komplett geschuetzte konfigurierte Messpfade (Beispiele 6/8/9).
    from pathlib import Path
    pfad = "messprotokoll/geschuetzt"
    ziel = messwelt / pfad
    ziel.mkdir()
    if grund == "BEHALTEN":
        (ziel / "BEHALTEN").touch()
    else:
        aussen = tmp_path / "aussen-r5"
        aussen.mkdir()
        (aussen / "fremd.bin").write_bytes(b"unveraendert")
        if grund == "Verknuepfung":
            # Leeres eigenes Testverzeichnis durch echte Junction/Symlink ersetzen.
            ziel.rmdir()
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(str(aussen), str(ziel))
            else:
                ziel.symlink_to(aussen, target_is_directory=True)
        else:
            # OS-Grenze: resolve meldet einen echten Ort ausserhalb, ohne
            # eine Verknuepfung vorzutäuschen; prueft den separaten Lage-Schutz.
            original_resolve = Path.resolve
            monkeypatch.setattr(Path, "resolve", lambda p, *a, **k:
                                aussen if p == ziel else original_resolve(p, *a, **k))
    # E3-8: Link/BEHALTEN werden absolut gemeldet; ohne Link ist ein
    # synthetisches resolve-Ziel wirkungslos, da lstat den echten Weg prueft.
    liste = _messliste(messwelt, messgrenzen, [pfad])
    assert liste["entfernbar"] == [] and not liste["fehler"]
    ts._messdaten_ausgeben(liste, dateien=True)
    out = capsys.readouterr().out
    if grund != "ausserhalb":
        assert {"pfad": str(ziel), "grund": grund} in liste["uebersprungen"]
        assert grund in out and str(ziel) in out
    if grund == "BEHALTEN":
        assert (ziel / "BEHALTEN").exists()
    else:
        assert (aussen / "fremd.bin").read_bytes() == b"unveraendert"


# R6: notwendigkeit muss. Betroffen: ticket_sitzung.py, lastwaechter.py,
# diese Tests und 11c-Doku; keine neuen Abhaengigkeiten.
def test_b10_e2_r6_gemeinsame_messfunktion_und_belegt(messwelt, messgrenzen, monkeypatch, capsys):
    """Beispiel 5/9 | B10_SATZ_5/9. Nachbar test_b10_e2_6: prueft nur st_size.
    Faengt: Liste nutzt nicht die gemeinsame Messfunktion oder Texte ohne belegt.
    """
    import lastwaechter as lw

    def messen(pfad, info=None):
        return 2_000_000

    # E3-1/Plan belegter_platz: das Modul importiert die gemeinsame Funktion direkt.
    assert mr.belegter_platz is lw.belegter_platz
    monkeypatch.setattr(mr, "belegter_platz", messen)
    liste = _messliste(messwelt, messgrenzen)
    assert [(x["rel"], x["bytes"]) for x in liste["entfernbar"]] == [(ALT + "/gross.bin", 2_000_000)]
    assert liste["schutz"]["unter 10 MB"]["anzahl"] >= 1
    ts._messdaten_ausgeben(liste, dateien=True)
    out = capsys.readouterr().out
    assert "gross.bin 2000000 Byte belegt" in out
    assert "entfernbar 1 (0.002000 GB belegt)" in out


@pytest.mark.parametrize("fehlerklasse", [PermissionError, FileNotFoundError])
def test_b10_e2_r6_unlesbarer_platz_fehler_und_weiter(messwelt, messgrenzen, monkeypatch, fehlerklasse):
    """Beispiel 5 | B10_SATZ_5. Nachbar test_b10_e2_r6_gemeinsame_messfunktion_und_belegt:
    nur neu: unlesbarer belegter Platz folgt der Regel fuer unlesbare Stellen.
    """
    from pathlib import Path

    import lastwaechter as lw
    echter_platz = lw.belegter_platz

    def messen(pfad, info=None):
        if Path(pfad).name == "gross.bin":
            raise fehlerklasse("NICHT_PROTOKOLLIEREN")
        return echter_platz(pfad, info)

    # E3-4: unvollstaendiges Inventar sperrt jetzt die Auswahl, kein Teilzaehlen.
    monkeypatch.setattr(mr, "belegter_platz", messen)
    liste = _messliste(messwelt, messgrenzen)
    assert liste["entfernbar"] == []
    assert liste["fehler"] and (messwelt / ALT / "gross.bin").exists()


def test_b10_e2_r6_hardlink_ausserhalb_null(messwelt, messgrenzen, tmp_path, capsys):
    """Beispiel 6/9 | B10_SATZ_6/9. Nachbar test_b10_e2_r8_verknuepfung: nur Pfad-Link.
    Faengt: Entfernbares mit Verknuepfung ausserhalb der Auswahl zaehlt vollen Platz.
    """
    aussen = tmp_path / "aussen-kopie.bin"
    # Beispiel 6/9: gleicher Hardlink-Schutz, nun in altem erkanntem Lauf.
    os.link(messwelt / ALT / "gross.bin", aussen)
    liste = _messliste(messwelt, messgrenzen)
    assert [(d["rel"], d["bytes"]) for d in liste["entfernbar"]] == [(ALT + "/gross.bin", 0)]
    ts._messdaten_ausgeben(liste, dateien=True)
    out = capsys.readouterr().out
    assert "entfernbar 1 (0.000000 GB belegt)" in out
    assert aussen.exists()


def test_b10_e2_r6_hardlink_beide_in_auswahl_einmal(messwelt, messgrenzen, capsys):
    """Beispiel 6/9 | B10_SATZ_6/9. Nachbar test_b10_e2_r6_hardlink_ausserhalb_null:
    nur neu: liegen beide Verknuepfungen in der Auswahl, zaehlt der Platz einmal.
    """
    # Beispiel 6/9: beide Links im selben alten Lauf statt in festem Ordner.
    zweit = messwelt / ALT / "zweit.bin"
    os.link(messwelt / ALT / "gross.bin", zweit)
    liste = _messliste(messwelt, messgrenzen)
    pfade = {x["rel"]: x["bytes"] for x in liste["entfernbar"]}
    assert set(pfade) == {ALT + "/gross.bin", ALT + "/zweit.bin"}
    assert sum(pfade.values()) == (messwelt / ALT / "gross.bin").stat().st_size
    ts._messdaten_ausgeben(liste, dateien=True)
    assert "entfernbar 2 (0.010000 GB belegt)" in capsys.readouterr().out


def test_b10_e2_r6_komprimiert_oder_hineingereicht(messwelt, messgrenzen, monkeypatch):
    """Beispiel 6/9 | B10_SATZ_6/9. Nachbar test_b10_e2_r6_hardlink_ausserhalb_null:
    nur neu: echte NTFS-Komprimierung, sonst hineingereichte Messfunktion (kein skip).
    """
    from pathlib import Path

    import lastwaechter as lw
    # Beispiel 6/9: Kompression im alten Lauf bleibt an logischer 10-MB-Grenze.
    rel = ALT + "/komp/gross.bin"
    ziel = messwelt / rel
    ziel.parent.mkdir()
    ziel.write_bytes(b"A" * 10_000_000)
    groesse = ziel.stat().st_size
    belegt = None
    if os.name == "nt":
        try:
            rc = subprocess.run(["compact", "/c", "/q", str(ziel)],
                                check=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=120, **verborgen_kwargs()).returncode
        except OSError:
            rc = 1
        if rc == 0:
            wert = lw.belegter_platz(ziel)
            if 0 <= wert < groesse:
                belegt = wert
    if belegt is None:
        def messen(pfad, info=None):
            if Path(pfad) == ziel:
                return 654_321
            return info.st_size if info is not None else Path(pfad).stat().st_size
        monkeypatch.setattr(mr, "belegter_platz", messen)
        belegt = 654_321
    liste = _messliste(messwelt, messgrenzen)
    assert [x["bytes"] for x in liste["entfernbar"] if x["rel"] == rel] == [belegt]
    assert belegt < groesse


@pytest.mark.parametrize("text", ["messprotokoll/Spiel%20Kopie/gross.bin",
                                  "[Beleg](messprotokoll/Spiel%20Kopie/gross.bin)"])
def test_b10_e2_r6_url_leerzeichen_schuetzt(messwelt, messgrenzen, text):
    """Beispiel 6 | B10_SATZ_6. Nachbar test_b10_e2_r5_markdown_escape: prueft keine
    URL-kodierten Leerzeichen; sonst rutscht ein verlinkter Pfad in entfernbar.
    """
    rel = ALT + "/Spiel Kopie/gross.bin"
    text = text.replace("messprotokoll/", ALT + "/")
    ziel = messwelt / rel
    ziel.parent.mkdir()
    with ziel.open("wb") as f:
        f.truncate(10_000_000)
    (messwelt / "beleg-url.txt").write_text(text, encoding="utf-8")
    git(messwelt, "add", "beleg-url.txt")
    assert rel in [x["rel"] for x in _messliste(messwelt, messgrenzen)["entfernbar"]]
    cache = {}
    b = mr.belege_bauen([], [messwelt], cache)
    assert not b.arbeitsfehler
    messgrenzen.mkdir(parents=True, exist_ok=True)
    mr._cache_schreiben(messgrenzen / "cache.json", cache)
    liste = _messliste(messwelt, messgrenzen)
    assert rel not in [x["rel"] for x in liste["entfernbar"]]
    assert (messwelt / rel).exists() and liste["schutz"]["Lauf-Kennung genannt"]["anzahl"] >= 2


def test_b10_e2_r6_verknuepfter_elternpfad_uebersprungen(tmp_path, messgrenzen):
    """Beispiel 8/9 | B10_SATZ_8/9. Nachbar test_b10_e2_r5_uebersprungener_messordner:
    prueft Link am Ende, nicht Link in einem Elternsegment eines mehrteiligen Pfads.
    """
    werk = tmp_path / "werk-r6"
    werk.mkdir()
    git(werk, "init", "-q")
    (werk / ".gitignore").write_text("messprotokoll/\n", encoding="utf-8")
    aussen = tmp_path / "aussen-r6"
    aussen.mkdir()
    link = werk / "messprotokoll"
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(aussen), str(link))
    else:
        link.symlink_to(aussen, target_is_directory=True)
    # Beispiel 8/9: Inventar prueft die verknuepfte Wurzel vor jedem Unterpfad.
    liste = _messliste(werk, messgrenzen, ["messprotokoll/sub"])
    assert liste["entfernbar"] == [] and not liste["fehler"]
    assert liste["uebersprungen"] == [
        {"pfad": str(link), "grund": "Verknuepfung"}]
    assert aussen.is_dir() and not any(aussen.iterdir())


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
    import regeln_index as ri
    import ticket_sitzung as ts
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
