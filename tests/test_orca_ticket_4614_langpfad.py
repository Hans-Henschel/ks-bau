"""Ticket #4614 (SYS-FIXDIENST-01): `ende` raeumt Werkstuecke mit ueberlangen Pfaden und
Rest-Ordner nach Teil-Abbruch (Plan Fassung 5, Etappen E1-E4).

Testgeruest: echtes Git in `tmp_path` (lange Pfade per `\\\\?\\`-Praefix angelegt wie in M1),
Orca/gh/Tafel ueber die Fake-Naht aus `tests/test_orca_ticket.py`. Die Langpfad-Grenze
(260 Zeichen, MAX_PATH) gibt es nur unter Windows; deshalb tragen nur die Tests, die wirklich
Pfade ueber 260 Zeichen brauchen, den Plattform-Skip mit Begruendung (Plan „Testliste fuer den
Bau“, H8-Ausnahme Plattformbedingung). Schutz- und Warnungstests ohne lange Pfade laufen
plattformunabhaengig.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_orca_ticket as alt
import ticket_sitzung as ts
from start_hilfe import flags_verborgen

from scripts import orca_ticket as ot

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echtes Git in tmp_path fuer Langpfad- und Rest-Wiederholung; "
                         "die Fake-Naht aus test_orca_ticket.py deckt Orca/gh ab.",
    zustaendig="ticket-4614 / SYS-FIXDIENST-01",
)

WINDOWS_MAXPATH = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Diese Tests brauchen Pfade ueber 260 Zeichen (Windows MAX_PATH/Filename too long, "
           "E1/M1/M2); die 260-Zeichen-Grenze gibt es nur unter Windows.",
)

NR = "2118"
ZWEIG = "ticket/2118-x"
WARN = "warning: could not open directory 'x/': Permission denied"



def _lang(pfad):
    text = os.path.abspath(str(pfad))
    praefix = chr(92) * 2 + "?" + chr(92)
    if text.startswith(praefix):
        return text
    return praefix + text


def _write_lang(pfad, daten=b"x"):
    os.makedirs(_lang(pfad.parent), exist_ok=True)
    with open(_lang(pfad), "wb") as datei:
        datei.write(daten)


def _long_rel(basis="Library"):
    # 6 * 50 = 300 Zeichen + tmp_path > 260 (M1/M2: 371-372 Zeichen).
    return basis + "/" + "/".join("L" + "x" * 49 for _ in range(6)) + "/datei.asset"


def _git_direct(cwd, *args, erlaubt=(0,)):
    p = subprocess.run(["git", *args], check=False, cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60,
                       creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    assert p.returncode in erlaubt, (args, p.returncode, p.stderr, p.stdout)
    return p


class Welt(alt.Fake):
    """Wegwerf-Welt mit echtem Git in `tmp_path`; Orca/gh/Tafel sind Fakes.

    Naht-Git laeuft ueber `Naht.prozess`, damit E1 (Langpfad-Umgebung) wirklich
    geprueft wird und auf dem alten Stand rot ist.
    """

    def __init__(self, basis, monkeypatch, *, langdatei=True):
        basis = Path(basis)
        basis.mkdir(parents=True, exist_ok=True)
        super().__init__(basis, monkeypatch)
        self.root = basis
        self.ablage = basis / "ablage"
        self.projekt = "projekt"
        self.haupt = self.ablage / self.projekt / "_haupt"
        self.wt = self.ablage / self.projekt / NR
        self.steuer = basis / "steuer"
        self.wt_branch = ZWEIG
        monkeypatch.setenv("KS_FREMD_ABLAGE", str(self.ablage))
        self.legacy = ts
        self.wt_id = "wt-id"
        self.wt_entry = True
        self.steuer_entry = True
        self.wt_children = []
        self.wt_parent = "steuer-id"
        self.wt_override = {}
        self.wt_rm_verweigert = False
        self.wt_rm_ohne_wirkung = False
        self.control_rm_verweigert = False
        self.orca_calls = []
        self.git_haken = None
        # M1 (#4614): die ungefilterten Lesungen (`agent list`/`terminal list` ohne Selektor)
        # tragen diese ausgelassenen Fremdhosts; Tests setzen sie, um den Beleg-Weg zu pruefen.
        self.omitted_hosts = []
        # Inhalte der UNGEFILTERTEN Lesung (M1-Fallback); ohne Sitzung/Terminal leer.
        self.sitzungen_ohne_selektor = []
        self.terminals_ohne_selektor = []
        self.gekuerzt_ohne_selektor = False
        # Fehler-Code des Selektor-Lesens ohne Eintrag zum Pfad (echte Form:
        # "selector_not_found", gemessen 2026-12-21); Tests setzen einen anderen Code,
        # um "jeder andere Fehler bleibt Abbruch" zu pruefen.
        self.selektor_fehler_code = "selector_not_found"
        self.state = "CLOSED"
        self.st = "an"
        self._baue_repos()
        if langdatei:
            _write_lang(self.wt / _long_rel(), b"lang")
        self.repos = [
            {"path": str(self.haupt), "id": "repo-werkstueck"},
            {"path": str(self.ks), "id": "repo-ks"},
        ]

    # --- Aufbau -----------------------------------------------------------
    def _baue_repos(self):
        self.ks_origin = self.root / "ks-origin.git"
        self.ks = self.root / "ks-repo"
        self.werk_origin = self.root / "werk-origin.git"
        _git_direct(self.root, "init", "--bare", str(self.ks_origin))
        _git_direct(self.root, "init", "-b", "main", str(self.ks))
        for repo in (self.ks,):
            _git_direct(repo, "config", "user.name", "Test")
            _git_direct(repo, "config", "user.email", "test@example.invalid")
        _git_direct(self.ks, "commit", "--allow-empty", "-m", "init")
        _git_direct(self.ks, "remote", "add", "origin", str(self.ks_origin))
        _git_direct(self.ks, "push", "-u", "origin", "main")
        _git_direct(self.ks, "fetch", "origin")
        _git_direct(self.ks, "worktree", "add", "-b", "ticket/2118-steuer", str(self.steuer))

        self.haupt.parent.mkdir(parents=True, exist_ok=True)
        _git_direct(self.root, "init", "--bare", str(self.werk_origin))
        _git_direct(self.root, "init", "-b", "main", str(self.haupt))
        _git_direct(self.haupt, "config", "user.name", "Test")
        _git_direct(self.haupt, "config", "user.email", "test@example.invalid")
        (self.haupt / ".gitignore").write_text("Library/\n", encoding="utf-8")
        (self.haupt / "a.txt").write_text("a\n", encoding="utf-8")
        (self.haupt / "sub").mkdir()
        (self.haupt / "sub" / ".gitignore").write_text("Temp/\n", encoding="utf-8")
        _git_direct(self.haupt, "add", "-A")
        _git_direct(self.haupt, "commit", "-m", "init")
        _git_direct(self.haupt, "remote", "add", "origin", str(self.werk_origin))
        _git_direct(self.haupt, "push", "-u", "origin", "main")
        _git_direct(self.haupt, "fetch", "origin")
        _git_direct(self.haupt, "worktree", "add", "-b", self.wt_branch, str(self.wt))

    def baue_rest(self, *, ungelandet=False, behalte_registrierung=False):
        if ungelandet:
            _git_direct(self.wt, "commit", "--allow-empty", "-m", "ungelandet")
        registrierung = self.haupt / ".git" / "worktrees" / self.wt.name
        for name in (".gitignore", "a.txt", "sub/.gitignore"):
            datei = self.wt / name
            if datei.exists():
                datei.unlink()
        (self.wt / ".git").unlink()
        if registrierung.exists() and not behalte_registrierung:
            shutil.rmtree(registrierung)

    def baue_ordner_weg(self):
        _git_direct(self.haupt, "worktree", "remove", "--force", str(self.wt))

    def baue_nur_orca(self, *, remote_ungelandet=False):
        self.baue_ordner_weg()
        _git_direct(self.haupt, "branch", "-D", self.wt_branch)
        if remote_ungelandet:
            klon = self.root / "pushklon"
            _git_direct(self.root, "clone", str(self.werk_origin), str(klon))
            _git_direct(klon, "config", "user.name", "Test")
            _git_direct(klon, "config", "user.email", "test@example.invalid")
            _git_direct(klon, "checkout", "-b", "ticket/2118-ungelandet")
            _git_direct(klon, "commit", "--allow-empty", "-m", "ungelandet")
            _git_direct(klon, "push", "origin", "ticket/2118-ungelandet")
            _git_direct(self.haupt, "fetch", "origin")

    # --- Naht -------------------------------------------------------------
    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,), umgebung=None):
        if cwd is None or Path(cwd) == Path(ot.ROOT):
            wo = self.ks
        else:
            wo = Path(cwd)
        argv = ["git", *args]
        if umgebung is None:
            p = ot.Naht.prozess(self, argv, str(wo), erlaubt)
        else:
            p = ot.Naht.prozess(self, argv, str(wo), erlaubt, umgebung=umgebung)
        if self.git_haken is not None:
            neu = self.git_haken(args, wo, p, umgebung)
            if neu is not None:
                p = neu
        return p

    def werkstuecke(self, nr):
        return ts._werkstuecke(nr)

    def grundkopie_pfad(self, projekt):
        # B'7.3c: ks ist das bisherige Steuer-/Papier-Repo, kein separater Code-Klon.
        # Sonst liest worktrees() dieselben Ziele erneut als code und verlangt Papier.
        if projekt == ts.WERKZEUG_PROJEKT:
            return getattr(self, "code_klon", self.ablage / projekt / "_haupt")
        if projekt == ts.PAPIER_PROJEKT:
            return getattr(self, "papier_repo", self.ks)
        return self.ablage / projekt / "_haupt"

    def _entries(self):
        entries = []
        if self.steuer_entry:
            entries.append({
                "id": "steuer-id", "path": str(self.steuer),
                "branch": "refs/heads/ticket/2118-steuer", "repoId": "repo-ks",
                "childWorktreeIds": [self.wt_id] if self.wt_entry else [],
                "parentWorktreeId": None, "hostId": "local",
            })
        if self.wt_entry:
            e = {
                "id": self.wt_id, "path": str(self.wt),
                "branch": "refs/heads/" + self.wt_branch, "repoId": "repo-werkstueck",
                "childWorktreeIds": list(self.wt_children),
                "parentWorktreeId": self.wt_parent, "hostId": "local",
            }
            if self.wt_override and not self.wt.exists():
                e.update(self.wt_override)
            entries.append(e)
        return entries

    def orca(self, *args):
        self.calls.append(("orca", *args))
        self.orca_calls.append(("orca", *args))
        if args[:2] == ("worktree", "list"):
            return {"worktrees": self._entries(), "truncated": False,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("repo", "list"):
            return {"repos": list(self.repos)}
        if args[:2] == ("agent", "list"):
            return self._agent_liste(args)
        if args[:2] == ("terminal", "list"):
            return self._terminal_liste(args)
        if args[:3] == ("worktree", "rm", "--worktree"):
            kennung = args[3].removeprefix("id:")
            self.effects.append(("orca", *args))
            if kennung == "steuer-id":
                if self.control_rm_verweigert:
                    raise ot.Abbruch("Orca verweigert rm")
                _git_direct(self.ks, "worktree", "remove", "--force", str(self.steuer))
                if "--delete-branch" in args:
                    _git_direct(self.ks, "branch", "-D", "ticket/2118-steuer")
                self.steuer_entry = False
                return {}
            if kennung == self.wt_id:
                if self.wt_rm_verweigert:
                    raise ot.Abbruch("Ordner belegt")
                if not self.wt_rm_ohne_wirkung:
                    self.wt_entry = False
                return {}
            raise AssertionError(args)
        raise AssertionError(args)

    # --- M1: die echten Naht-Lesungen - Selektor-Versuch und Fallback laufen ueber
    # `Naht.sitzungen_im`/`Naht.terminale_im`, nicht ueber ersetzte Methoden.
    def sitzungen_im(self, ordner, selektor=(), zeit=None, **kw):
        return ot.Naht.sitzungen_im(self, ordner, selektor=selektor, zeit=zeit, **kw)

    def terminale_im(self, ordner, **kw):
        return ot.Naht.terminale_im(self, ordner, **kw)

    def _selektor_pfad(self, args):
        """`--worktree path:<p>` aus den Orca-Argumenten; None = ungefilterte Lesung."""
        if len(args) >= 4 and args[2] == "--worktree" and str(args[3]).startswith("path:"):
            return str(args[3])[len("path:"):]
        return None

    def _selektor_treffer(self, pfad):
        return [e for e in self._entries() if ot.norm(e["path"]) == ot.norm(pfad)]

    def _selektor_unbekannt(self, selektor_text):
        """Echte Orca-Fehlerform (gemessen 2026-12-21, Exit 1): ok:false mit
        `error.code: selector_not_found` - die Meldung bleibt JSON, kein freier Text."""
        raise ot.OrcaAusfall("orca: " + json.dumps({
            "ok": False,
            "error": {"code": self.selektor_fehler_code, "message": self.selektor_fehler_code,
                       "data": {"selector": selektor_text}},
        }, ensure_ascii=False))

    def _agent_liste(self, args):
        pfad = self._selektor_pfad(args)
        if pfad is not None:
            if not self._selektor_treffer(pfad):
                self._selektor_unbekannt(args[3])
            folge = self.sitzungen_folge.get(ot.norm(pfad))
            wert = folge.pop(0) if folge else self.sitzungen.get(ot.norm(pfad), [])
            agenten = []
            for s in wert:
                eintrag = dict(s) if isinstance(s, dict) else s
                if isinstance(eintrag, dict) and not eintrag.get("worktreeId"):
                    eintrag["worktreeId"] = "repo-werkstueck::" + pfad
                agenten.append(eintrag)
            return {"agents": agenten, "truncated": False, "hostScope": {"omittedHostIds": []}}
        return {"agents": [dict(a) for a in self.sitzungen_ohne_selektor],
                "truncated": self.gekuerzt_ohne_selektor,
                "hostScope": {"omittedHostIds": list(self.omitted_hosts)}}

    def _terminal_liste(self, args):
        pfad = self._selektor_pfad(args)
        if pfad is not None:
            if not self._selektor_treffer(pfad):
                self._selektor_unbekannt(args[3])
            terminale = []
            for t in self.terminale.get(ot.norm(pfad), []):
                eintrag = dict(t) if isinstance(t, dict) else t
                if isinstance(eintrag, dict) and not eintrag.get("worktreePath"):
                    eintrag["worktreePath"] = pfad
                terminale.append(eintrag)
            return {"terminals": terminale, "truncated": False, "hostScope": {"omittedHostIds": []}}
        return {"terminals": [dict(t) for t in self.terminals_ohne_selektor],
                "truncated": self.gekuerzt_ohne_selektor,
                "hostScope": {"omittedHostIds": list(self.omitted_hosts)}}

    # --- Pruef-Helfer -----------------------------------------------------
    def lauf(self, *args):
        return ot.main(["ende", "--ticket", NR, *args], naht=self)

    def wt_rm_aufrufe(self):
        return [c for c in self.orca_calls
                if c[0] == "orca" and c[1:3] == ("worktree", "rm")
                and len(c) > 4 and c[4] == "id:" + self.wt_id]

    def zweig_da(self, zweig=None):
        out = _git_direct(self.haupt, "branch", "--list", zweig or self.wt_branch,
                          erlaubt=(0, 1)).stdout
        return bool(out.strip())


def _handgriffe_abfangen(monkeypatch):
    # Nur die Referenz in orca_ticket ersetzen; der echte Start laeuft ohne Konsolenfenster.
    liste = []

    def abfangen(argv, *a, **k):
        if any("halte_tafel" in str(x) for x in argv):
            liste.append([str(x) for x in argv])
            return subprocess.CompletedProcess(argv, 0, "", "")
        k.pop("creationflags", None)
        return subprocess.run(argv, *a, **k, creationflags=flags_verborgen())

    ersatz = SimpleNamespace(**vars(subprocess))
    ersatz.run = abfangen
    monkeypatch.setattr(ot, "subprocess", ersatz)
    return liste


def _mit_fremdhost(w, host_id=None, nur_pfad=None):
    """Orca-Worktree-Liste mit ausgelassenem Fremdhost (`hostScope.omittedHostIds`); optional
    tragen alle Eintraege (oder nur der zu `nur_pfad`) die gegebene `hostId`."""
    orca = w.orca

    def mit_host(*args):
        daten = orca(*args)
        if args[:2] == ("worktree", "list"):
            daten["hostScope"]["omittedHostIds"] = ["runtime:x"]
            if host_id is not None:
                for e in daten["worktrees"]:
                    if nur_pfad is None or ot.norm(e["path"]) == ot.norm(nur_pfad):
                        e["hostId"] = host_id
        return daten

    return mit_host


def _papier_grundkopie(w, zweig="ticket/2118-papier"):
    """Echte Papier-Grundkopie ausserhalb der Ablage (im Betrieb Hauptordner), mit Ticket-Zweig
    (Zweig steht auf main, `origin/main` ist gepusht und gefetcht) und ohne Ordner/ Eintrag
    unter `<Ablage>/kalter-stern/<nr>`."""
    # Nur die Zwei-Repo-Faelle machen den bisherigen Steuerklon zum Code-Klon;
    # deren Papier-Repo ist ein eigener, frischer Wegwerf-Git-Baum (keine Doppelanlage).
    w.code_klon = w.ks
    w.papier_repo = haupt = w.root / "papier-repo"
    origin = w.root / "papier-origin.git"
    _git_direct(w.root, "init", "--bare", str(origin))
    _git_direct(w.root, "init", "-b", "main", str(haupt))
    for repo in (haupt,):
        _git_direct(repo, "config", "user.name", "Test")
        _git_direct(repo, "config", "user.email", "test@example.invalid")
    _git_direct(haupt, "commit", "--allow-empty", "-m", "init")
    _git_direct(haupt, "remote", "add", "origin", str(origin))
    _git_direct(haupt, "push", "-u", "origin", "main")
    _git_direct(haupt, "fetch", "origin")
    _git_direct(haupt, "branch", zweig)
    assert _git_direct(haupt, "merge-base", "--is-ancestor", zweig, "origin/main",
                       erlaubt=(0, 1)).returncode == 0
    return haupt, zweig


def _m1_welt(w):
    """Werkzeug-Lage: Orca traegt den Werkstueck-Eintrag nach dem Git-Teil-Abbruch selbst aus
    (Messung #4934), und die ungefilterten Lesungen lassen die dauerhaften Fremdhosts
    (hans-mini, razer) aus."""
    w.wt_entry = False
    w.omitted_hosts = ["runtime:hans-mini", "runtime:razer"]
    return w


@WINDOWS_MAXPATH
def test_werkstueck_langpfad_raeumt(tmp_path, monkeypatch, capsys):
    """T1: Erstlauf bricht mit "Filename too long" ab, `.git` weg, Rest bleibt (alt: rot).
Rueckverfolgung: Testliste T1 | „Erstlauf bricht mit „Filename too long“ ab, `.git` weg, Rest bleibt (alt: rot)“
Nachbar: test_e711b_ende_raeumt_werkstueck_im_eigenen_repo_vor_steuer (tests/test_orca_ticket.py:5034) · nur dieser fängt: der echte Git-Aufruf am >300-Zeichen-Pfad bricht mit „Filename too long“ ab, weil Naht.prozess ohne core.longpaths laeuft - der Nachbar raeumt ueber Fake-Effekte ohne echtes Git
"""
    w = Welt(tmp_path / "t1", monkeypatch)
    assert w.lauf("--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Ticket zu" in aus and "Ordner weg" in aus and "Zweig weg" in aus
    assert "Orca-Eintrag weg" in aus
    assert not w.wt.exists()
    assert not w.zweig_da()
    assert not w.steuer.exists()
    assert not _git_direct(w.ks, "branch", "--list", "ticket/2118-steuer").stdout.strip()
    assert w.steuer_entry is False and w.wt_entry is False


@WINDOWS_MAXPATH
def test_werkstueck_langpfad_ungesichert_bleibt(tmp_path, monkeypatch, capsys):
    """T2: unversionierte Datei in langem Pfad wuerde uebersehen (alt: rot).
Rueckverfolgung: Testliste T2 | „unversionierte Datei in langem Pfad wird übersehen, Urteil „raeumbar“ statt „Werkstueck ungesichert“ (alt: rot)“
Nachbar: test_e711b_ende_schaden_laesst_das_paar_stehen[ungesichert] (tests/test_orca_ticket.py:5048) · nur dieser fängt: die unversionierte Datei liegt >300 Zeichen tief; ohne Langpfad-Lesung meldet echtes Git nur den Abbruch-Fehler und das Urteil faellt „raeumbar“ statt „Werkstueck ungesichert“
"""
    w = Welt(tmp_path / "t2", monkeypatch)
    rel = _long_rel("Ungesichert")
    _write_lang(w.wt / rel, b"arbeit")
    assert w.lauf("--hans-wort", "ja") == 1
    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert "Werkstueck ungesichert" in text
    assert "datei.asset" in text
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


@WINDOWS_MAXPATH
def test_werkstueck_langpfad_ignorierte_gelistet(tmp_path, monkeypatch):
    """T3: unbekannte ignorierte Datei in langem Pfad fehlt in w.ignoriert (alt: rot).
Rueckverfolgung: Testliste T3 | „unbekannte ignorierte Datei in langem Pfad fehlt in `w.ignoriert`, S4 greift nicht (alt: rot)“
Nachbar: test_ungesichert_liste_und_keine_wirkung (tests/test_orca_ticket.py:709) · nur dieser fängt: die unbekannte ignorierte Datei liegt im Langpfad; ohne core.longpaths ist die Ignoriert-Liste leer und die Bekannt-Regel (S4) greift nicht
"""
    w = Welt(tmp_path / "t3", monkeypatch)
    w.st = "aus"
    rel = _long_rel()
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "", True, repo_wurzeln={})
    assert b.urteil == ot.UNBEKANNT_BLEIBT
    assert [f.rolle for f in b.werkstuecke] == ["werkstueck"]
    pfade = [p for p, _, _ in b.werkstuecke[0].ignoriert]
    assert rel in pfade
    assert any(not bekannt for _, _, bekannt in b.werkstuecke[0].ignoriert)


def test_prozess_longpaths_umgebung_fortgezaehlt(tmp_path, monkeypatch):
    """T4: vorhandenes GIT_CONFIG_COUNT wird fortgezaehlt, argv unveraendert.
Rueckverfolgung: Testliste T4 | „vorhandenes `GIT_CONFIG_COUNT` wird überschrieben oder `argv` verändert“
Nachbar: keiner (Suche: grep -rn "GIT_CONFIG_COUNT" tests/test_orca_ticket*.py -> 0 Treffer ausser 4614) · nur dieser fängt: Naht.prozess ueberschreibt eine vorhandene GIT_CONFIG_COUNT-Umgebung oder veraendert argv, statt selbst fortzuzaehlen
"""
    naht = ot.Naht.__new__(ot.Naht)
    gesehen = []

    def fake_run(argv, *a, **kw):
        gesehen.append((list(argv), dict(kw["env"])))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(ot.subprocess, "run", fake_run)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "2")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.autocrlf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "false")
    monkeypatch.setenv("GIT_CONFIG_KEY_1", "user.name")
    monkeypatch.setenv("GIT_CONFIG_VALUE_1", "Test")
    ot.Naht.prozess(naht, ["git", "status"], str(tmp_path), (0,))
    argv, env = gesehen[-1]
    assert argv == ["git", "status"]
    assert env["GIT_CONFIG_COUNT"] == "3"
    assert env["GIT_CONFIG_KEY_2"] == "core.longpaths"
    assert env["GIT_CONFIG_VALUE_2"] == "true"
    assert env["GIT_CONFIG_KEY_0"] == "core.autocrlf" and env["GIT_CONFIG_VALUE_1"] == "Test"
    # Nicht-Git-Aufruf bleibt ohne Zusatz
    gesehen.clear()
    ot.Naht.prozess(naht, ["orca", "worktree", "list"], str(tmp_path), (0,))
    _, env2 = gesehen[-1]
    assert env2["GIT_CONFIG_COUNT"] == "2" and "GIT_CONFIG_KEY_2" not in env2
    # unlesbarer Wert -> fail-closed
    monkeypatch.setenv("GIT_CONFIG_COUNT", "kaputt")
    with pytest.raises(ot.Abbruch, match="GIT_CONFIG_COUNT"):
        ot.Naht.prozess(naht, ["git", "status"], str(tmp_path), (0,))


def test_rest_kein_start_kein_verwerfen(tmp_path, monkeypatch):
    """T11: `werkstueck_starten`/`verworfen_vorpruefung` nehmen einen Rest nie als Werkstueck (I8).
Rueckverfolgung: Testliste T11 | „`werkstueck_starten`/`verworfen_vorpruefung` nehmen einen Rest als Werkstück an (I8)“
Nachbar: test_werkstueck_starten_ks_bau_legt_nichts_an (tests/test_orca_ticket.py:5423) und test_t28 (verworfen_vorpruefung-Regression, tests/test_orca_ticket_ruhen.py:614) · nur dieser fängt: werkstueck_starten/verworfen_vorpruefung nehmen einen Rest ohne .git als Werkstueck an (I8) - die Nachbarn pruefen Start/Verwerfen nur gegen normale Ordner
"""
    w = Welt(tmp_path / "t11", monkeypatch, langdatei=False)
    w.baue_rest()
    ziel = ot.Ziel(w.steuer, "ticket/2118-steuer")
    with pytest.raises(ot.Abbruch):
        ot.werkstueck_starten(w, w.projekt, ziel, pruefen=True)
    with pytest.raises(ot.Abbruch):
        ot.verworfen_vorpruefung(w, ziel, NR)
    assert w.wt.exists() and w.steuer.exists()
    assert sorted(p.name for p in (w.ablage / w.projekt).iterdir()) == ["2118", "_haupt"]


@WINDOWS_MAXPATH
def test_rest_vorschau_schreibt_nicht(tmp_path, monkeypatch, capsys):
    """T15: Vorschau und Wirklauf ohne Freigabe veraendern Rest und Grundkopie nicht (I9);
    die unbekannte ignorierte lange Datei haelt den Rest ohne Wort stehen.
Rueckverfolgung: Invariante I9 | „Die erste und einzige Wirkung am Rest ist die Löschung in `werkstueck_raeumen()` nach Freigabe (I7) und frischer Lesung (I6).“
Nachbar: test_e711b_pruefen_urteil_wie_steuer_ordner (tests/test_orca_ticket.py:5306) · nur dieser fängt: Vorschau --pruefen und Wirklauf ohne Freigabe schreiben in Rest oder Grundkopie (Index-mtime, git status, worktree list); der Nachbar prueft nur das Urteil, keine Schreibwirkung (I9)
"""
    w = Welt(tmp_path / "t15", monkeypatch)
    w.baue_rest()

    def schnappschuss():
        dateien = {}
        basis = _lang(w.wt)
        for ordner, _, namen in os.walk(basis):
            for name in namen:
                voll = Path(ordner) / name
                st = os.lstat(voll)
                rel = os.path.relpath(str(voll), basis)
                dateien[rel] = (st.st_size, st.st_mtime_ns)
        return dateien

    vorher = schnappschuss()
    assert not (w.wt / ".gitignore").exists()
    status_vorher = _git_direct(w.haupt, "status", "--porcelain").stdout
    wt_liste_vorher = _git_direct(w.haupt, "worktree", "list", "--porcelain").stdout
    idx_vorher = (w.haupt / ".git" / "index").stat().st_mtime_ns
    assert w.lauf("--pruefen", "--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Rest ohne Git-Verknüpfung, räumbar beim Wirklauf" in aus
    assert schnappschuss() == vorher
    assert (w.haupt / ".git" / "index").stat().st_mtime_ns == idx_vorher
    assert _git_direct(w.haupt, "status", "--porcelain").stdout == status_vorher
    assert _git_direct(w.haupt, "worktree", "list", "--porcelain").stdout == wt_liste_vorher
    assert not (w.wt / ".gitignore").exists()

    # Wirklauf ohne Freigabe: semi ohne Wort, ignorierte lange Datei ist unbekannt -> loeschen false.
    # Der direkte `git status` oben refresht den Index; Bezugspunkt fuer den Wirklauf neu nehmen.
    idx_vorher = (w.haupt / ".git" / "index").stat().st_mtime_ns
    w.st = "semi"
    assert w.lauf() == 0
    capsys.readouterr()
    assert schnappschuss() == vorher
    assert (w.haupt / ".git" / "index").stat().st_mtime_ns == idx_vorher
    assert _git_direct(w.haupt, "status", "--porcelain").stdout == status_vorher
    assert not (w.wt / ".gitignore").exists()
    assert w.wt.exists() and w.wt_rm_aufrufe() == []


def test_rest_schreibgeschuetzte_datei(tmp_path, monkeypatch, capsys):
    """T14: schreibgeschuetzte Datei im Rest laesst die Loeschung nicht scheitern.
Rueckverfolgung: Testliste T14 | „schreibgeschützte Datei im Rest lässt die Löschung scheitern“
Nachbar: keiner (Suche: grep -rn -e S_IREAD -e chmod tests/test_orca_ticket*.py -> 0 Treffer ausser 4614) · nur dieser fängt: eine schreibgeschuetzte Datei im Rest laesst die Loeschung scheitern; nur der neue Test setzt per os.chmod eine schreibgeschuetzte Datei und verlangt die Raeumung
"""
    w = Welt(tmp_path / "t14", monkeypatch, langdatei=False)
    w.baue_rest()
    gesperrt = w.wt / "Library" / "readonly.txt"
    gesperrt.parent.mkdir(parents=True, exist_ok=True)
    gesperrt.write_text("ro", encoding="utf-8")
    os.chmod(gesperrt, stat.S_IREAD)
    assert w.lauf("--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Rest ohne Git-Verknüpfung geräumt" in aus
    assert not w.wt.exists() and not w.zweig_da() and not w.steuer.exists()


def test_langpfad_unc_form(monkeypatch):
    """T31: `langpfad()` setzt bei UNC-Pfaden `\\\\?\\UNC\\server\\freigabe...` voran und
    laesst bereits praefixierte Pfade unveraendert (Windows-Form; plattformunabhaengig geprueft).
Nachbar: keiner (Suche: grep -rn -e langpfad -e UNC tests/test_orca_ticket*.py -> 0 Treffer ausser 4614; test_umlaut_schreibweise_gleich in test_orca_ticket_doppel.py:174 prueft nur Namens-Schreibweise) · nur dieser fängt: langpfad() setzt bei UNC-Pfaden kein \\\\?\\UNC\\-Praefix oder veraendert bereits praefixierte Pfade -> Groessenlesung/Loeschung scheitern an erreichbaren Pfaden

    Rueckverfolgung: tests/test_orca_ticket_4614_langpfad.py::test_langpfad_unc_form
    | Audit Runde 8, gpt-6.1-terra, Einwand zu scripts/orca_ticket.py:260 | „Größenlesung oder
    Rest-Löschung scheitert trotz erreichbarem Pfad.“"""
    monkeypatch.setattr(ot, "os", SimpleNamespace(
        name="nt", path=SimpleNamespace(abspath=lambda p: p)))
    unc = r"\\server\freigabe\ordner\datei.txt"
    assert ot.langpfad(unc) == r"\\?\UNC\server\freigabe\ordner\datei.txt"
    schon_unc = r"\\?\UNC\server\freigabe\datei.txt"
    assert ot.langpfad(schon_unc) == schon_unc
    schon = r"\\?\C:\ordner\datei.txt"
    assert ot.langpfad(schon) == schon
    assert ot.langpfad(r"C:\ordner\datei.txt") == r"\\?\C:\ordner\datei.txt"


def test_zweig_quelle_ohne_werkzeug_grundkopie(tmp_path, monkeypatch, capsys):
    """T33: die Grundkopie des Werkzeug-Projekts (`<Ablage>/ks-bau/_haupt`) ist keine Zweig-Quelle;
    ein dort stehender `ticket/<nr>-*`-Zweig ergibt keinen Werkstueck-Fund (kein Abbruch
    „Mehrere Werkstuecke“). Eigene `ticket/*`-Zweige des Werkzeugs sind keine Werkstuecke.
Nachbar: test_b5_sammel_lauf_raeumt_ks_bau_ticket_nie (tests/test_orca_ticket_raeum_b5.py:476) · nur dieser fängt: ein eigener ticket/*-Zweig in der ks-bau-Grundkopie (<Ablage>/ks-bau/_haupt) erzeugt einen Schein-Werkstueck-Fund -> Abbruch „Mehrere Werkstuecke“; der Nachbar schuetzt das KS-Bau-Ticket im Sammel-Lauf, nicht die Zweig-Quellen-Suche

    Rueckverfolgung: tests/test_orca_ticket_4614_langpfad.py::test_zweig_quelle_ohne_werkzeug_grundkopie
    | Code-Review cr-2c354024f71b-81fe178-3 | „Die ks-bau-Grundkopie wird als Zweig-Quelle genommen“"""
    w = Welt(tmp_path / "t33", monkeypatch, langdatei=False)
    ks_haupt = w.ablage / "ks-bau" / "_haupt"
    ks_haupt.mkdir(parents=True)
    _git_direct(w.root, "init", "-b", "main", str(ks_haupt))
    _git_direct(ks_haupt, "config", "user.name", "Test")
    _git_direct(ks_haupt, "config", "user.email", "test@example.invalid")
    _git_direct(ks_haupt, "commit", "--allow-empty", "-m", "init")
    _git_direct(ks_haupt, "branch", "ticket/2118-ksbau")
    assert _git_direct(ks_haupt, "branch", "--list", "ticket/2118-*").stdout.strip()

    wurzeln = {ot.norm(w.haupt): "repo-werkstueck", ot.norm(ks_haupt): "repo-ksbau"}
    funde = ot.zweig_werkstuecke(w, NR, repo_wurzeln=wurzeln, steuer_repo=w.steuer)
    assert set(funde) == {ot.norm(w.wt)}
    assert funde[ot.norm(w.wt)][1] == ZWEIG
    assert ot.norm(w.ablage / "ks-bau" / NR) not in funde


def test_ordner_weg_lokaler_eintrag_bei_fremdhost_geraeumt(tmp_path, monkeypatch, capsys):
    """T37: Ordner weg mit STEHENDEM lokalem Orca-Eintrag (`hostId: local`) und ausgelassenem
    Fremdhost -> bisher Abbruch „Orca-Liste unvollstaendig; Werkstueck ... nicht nachweislich
    lokal; nichts geaendert“ vor jeder Wirkung (`lokal_belegt` verlangt `is_dir` am fehlenden
    Ordner, `lokal_belegt_ohne_eintrag` lehnt einen vorhandenen Eintrag ab); neu belegt genau
    dieser Eintrag + fehlender Ordner + lokale, frisch lesbare Grundkopie den Fund (T12-/T20-
    Lage), und der Lauf räumt Werkstück, Zweig, Eintrag und Steuer-Ordner. Ein Eintrag mit
    fremder `hostId` bleibt Abbruch; echte Fremdhosts (Ordner dort) sind hier nicht
    nachstellbar - der Fund entsteht nur aus dem lokalen Dateisystem.
Nachbar: test_rest_ordner_weg_zweig_da (tests/test_orca_ticket_4614_langpfad.py:475, T12) · nur dieser fängt: derselbe Ordner-weg-Fund mit stehendem lokalem Orca-Eintrag bricht bei ausgelassenem Fremdhost mit „nicht nachweislich lokal“ ab; T12 läuft ohne ausgelassenen Fremdhost und deckt den Beleg-Weg nicht

    Rueckverfolgung: tests/test_orca_ticket_4614_langpfad.py::test_ordner_weg_lokaler_eintrag_bei_fremdhost_geraeumt
    | Audit-Lauf 20261221T032252-35a9ed9f, Einwand zu scripts/orca_ticket.py:3875 | „Bei
    ausgelassenen Fremdhosts bricht `ende` jeden Ordner-weg-Fall mit stehendem lokalem
    Orca-Eintrag vor jeder Wirkung ab.“"""
    # (a) T12-Lage: Ordner weg, Zweig gelandet da, lokaler Eintrag steht, HEAD der Grundkopie
    #     weicht ab (weiterer main-Commit nach der Landung) -> geraeumt.
    w = Welt(tmp_path / "t37a", monkeypatch, langdatei=False)
    w.baue_ordner_weg()
    (w.haupt / "a.txt").write_text("main-a\n", encoding="utf-8")
    _git_direct(w.haupt, "commit", "-am", "main weiter")
    assert not w.wt.exists() and w.zweig_da()
    assert _git_direct(w.haupt, "rev-parse", "HEAD").stdout \
        != _git_direct(w.haupt, "rev-parse", w.wt_branch).stdout
    monkeypatch.setattr(w, "orca", _mit_fremdhost(w))
    assert w.lauf("--hans-wort", "ja") == 0
    aus = capsys.readouterr().out
    assert "Ordner weg" in aus and "Zweig weg" in aus and "Orca-Eintrag weg" in aus
    assert "nicht nachweislich lokal" not in aus
    assert not w.wt.exists() and not w.zweig_da() and not w.steuer.exists()
    rm = w.wt_rm_aufrufe()
    assert len(rm) == 1 and "--force" not in rm[0] and "--delete-branch" not in rm[0]
    assert w.wt_entry is False and w.steuer_entry is False

    # (b) T20-Lage: Ordner und Zweig weg, nur der lokale Eintrag steht (I11b) -> geraeumt.
    w2 = Welt(tmp_path / "t37b", monkeypatch, langdatei=False)
    w2.baue_nur_orca()
    monkeypatch.setattr(w2, "orca", _mit_fremdhost(w2))
    assert w2.lauf("--hans-wort", "ja") == 0
    aus2 = capsys.readouterr().out
    assert "Ordner weg" in aus2 and "Zweig weg" in aus2 and "Orca-Eintrag weg" in aus2
    assert "nicht nachweislich lokal" not in aus2
    assert len(w2.wt_rm_aufrufe()) == 1 and w2.wt_entry is False and not w2.steuer.exists()

    # (c) Eintrag mit fremder hostId -> weiter Abbruch, nichts geraeumt.
    w3 = Welt(tmp_path / "t37c", monkeypatch, langdatei=False)
    w3.baue_ordner_weg()
    monkeypatch.setattr(w3, "orca", _mit_fremdhost(w3, host_id="fremder-host", nur_pfad=w3.wt))
    assert w3.lauf("--hans-wort", "ja") == 1
    text3 = "".join(capsys.readouterr())
    assert "nicht nachweislich lokal" in text3, text3
    assert w3.wt_rm_aufrufe() == []
    assert w3.steuer.exists() and w3.zweig_da() and w3.wt_entry is True


def test_rest_repo_id_ohne_zuordnung_abbruch(tmp_path, monkeypatch, capsys):
    """R16: Rest-Klassifizierung lehnt einen Orca-Eintrag ab, dessen `repoId` sich nicht auf
    die Grundkopie belegen laesst, BEVOR Ordner oder Zweig geloescht werden (Audit
    356a4e644ddd-e6-0 #4614): steht die Grundkopie nicht in `orca repo list` und traegt der
    Eintrag keine `repoId`, galt `None == None` als Uebereinstimmung - Ordner und Zweig wurden
    geloescht und erst der spaetere Orca-Nachweis brach ab; neu fail-closed.
Nachbar: test_werkstueck_orca_nachweis_fehlt_kein_rm[repo_fremd] (tests/test_orca_ticket_4614_langpfad.py:610) · nur dieser fängt: die fehlende Repo-Zuordnung bricht schon in der Rest-Klassifizierung ab, bevor Ordner und Zweig geloescht werden; der Nachbar prueft die Nachweis-Lesung erst NACH dem Raeumen und deckt den Klassifizierungs-Abbruch nicht
Rueckverfolgung: tests/test_orca_ticket_4614_langpfad.py::test_rest_repo_id_ohne_zuordnung_abbruch
    | Audit-Lauf 356a4e644ddd-e6-0 (Runde 2), Einwand zu scripts/orca_ticket.py:1374-1376 | „Die
    Repo-Zuordnung des Rest-Orca-Eintrags ist nicht fail-closed: ... gelten als
    Übereinstimmung, wenn die Grundkopie nicht in `orca repo list` steht und dem Eintrag
    `repoId` fehlt (`None == None`)."""
    # (a) Eintrag ohne `repoId` und Grundkopie nicht in `orca repo list` (None == None):
    #     Rest-Ordner wird auf dem alten Stand geraeumt, Abbruch erst am spaeteren Nachweis.
    w = Welt(tmp_path / "r16a", monkeypatch, langdatei=False)
    w.baue_rest()
    w.repos = [{"path": str(w.ks), "id": "repo-ks"}]
    entries_original = w._entries

    def entries_ohne_repo_id():
        feld = entries_original()
        for e in feld:
            e["repoId"] = None
        return feld

    monkeypatch.setattr(w, "_entries", entries_ohne_repo_id)
    assert w.lauf("--hans-wort", "ja") == 1
    text = "".join(capsys.readouterr())
    assert "Grundkopie-Repo" in text, text
    assert "nichts geraeumt" in text, text
    assert w.wt.exists(), "Rest-Ordner wurde trotz fehlender Repo-Zuordnung geloescht"
    assert w.zweig_da(), "Zweig wurde trotz fehlender Repo-Zuordnung geloescht"
    assert w.steuer.exists() and w.wt_entry is True
    assert w.wt_rm_aufrufe() == []

    # (b) Eintrag mit `repoId`, Grundkopie nicht in `orca repo list`: Abbruch
    #     (auch auf dem alten Stand, kein `None == None`).
    w2 = Welt(tmp_path / "r16b", monkeypatch, langdatei=False)
    w2.baue_rest()
    w2.repos = [{"path": str(w2.ks), "id": "repo-ks"}]
    assert w2.lauf("--hans-wort", "ja") == 1
    text2 = "".join(capsys.readouterr())
    assert "nichts geraeumt" in text2, text2
    assert w2.wt.exists() and w2.zweig_da() and w2.steuer.exists() and w2.wt_rm_aufrufe() == []


def test_rest_loeschung_ohne_lokalen_beleg_abbruch(tmp_path, monkeypatch):
    """K1: Fehlender lokaler Beleg bleibt trotz erfolgreichem merge-base falsch.
    Nachbar: test_rest_orca_kennt_pfad_nicht_geraeumt · nur dieser fängt: False wird
    durch das wahre Git-Ergebnis ersetzt und ausgelassene Fremdhosts werden uebergangen.
    Rueckverfolgung: Plan I6 | „I1–I5 werden unmittelbar vor der Löschung neu gelesen“
    """
    w = _m1_welt(Welt(tmp_path / "k1", monkeypatch, langdatei=False))
    w.baue_rest()
    monkeypatch.setattr(w, "orca", _mit_fremdhost(w))
    funde = ot.werkstuecke_finden(w, ot.Ziel(w.steuer, "ticket/2118-steuer"),
                                 ot.orca_eintraege(w, lokaler_pfad=w.steuer), None, True)
    assert len(funde) == 1 and funde[0].rest
    funde[0].ignoriert = ot.rest_werkstueck_lesen(w, funde[0])[1]
    with pytest.raises(ot.Abbruch, match="omittedHostIds"):
        ot.rest_ordner_loeschen(w, funde[0], False)
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
    assert w.wt_rm_aufrufe() == []


def test_vorschau_rest_orca_kennt_pfad_nicht_raeumbar(tmp_path, monkeypatch):
    """K2: Vorschau traegt den lokalen Beleg an den unbekannten Rest-Selektor weiter.
    Nachbar: test_vorschau_rest_nennt_terminal_und_halter · nur dieser fängt: Vorschau
    meldet ohne Orca-Eintrag bei ausgelassenem Fremdhost ungesichert statt raeumbar.
    Rueckverfolgung: Messung #4614 2026-12-21, ks-fremd-probe/4934 | „selector_not_found“
    """
    w = _m1_welt(Welt(tmp_path / "k2", monkeypatch, langdatei=False))
    w.baue_rest()
    monkeypatch.setattr(w, "orca", _mit_fremdhost(w))
    def schnappschuss():
        return {str(p.relative_to(w.root)): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in w.root.rglob("*") if p.is_file()}
    vorher = schnappschuss()
    effekte = list(w.effects)
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b.urteil == "raeumbar", (b.urteil, b.unsauber)
    assert schnappschuss() == vorher
    assert w.effects == effekte and w.wt_rm_aufrufe() == []
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()


def test_rest_orca_kennt_pfad_nicht_geraeumt(tmp_path, monkeypatch, capsys):
    """M1: Orca kennt den `path:`-Selektor des Rests nicht (`selector_not_found`, gemessen
    2026-12-21 an `Bau_System.fremd/ks-fremd-probe/4859` und `.../4934`); `ende` liest ohne
    Selektor neu, filtert auf den Ordner und raeumt Rest, Zweig und Steuer-Ordner - Ordner
    da wie weg.
Nachbar: test_rest_lokal_belegt_ohne_orca_eintrag_bei_fremdhost (tests/test_orca_ticket_4614_langpfad.py:1312, T32) · nur dieser fängt: das Selektor-Lesen am Rest scheitert mit der echten Orca-Fehlerform (selector_not_found aus dem JSON gelesen) und die Lesungen laufen ueber die echten Naht.sitzungen_im/terminale_im; T32 beantwortet die Lesungen fuer jeden Pfad mit einer leeren Liste ohne Selektor-Versuch

    Rueckverfolgung: tests/test_orca_ticket_4614_langpfad.py::test_rest_orca_kennt_pfad_nicht_geraeumt
    | Messung #4614 2026-12-21, `orca agent list --worktree path:.../ks-fremd-probe/4934` |
    „Exit 1 und „code": "selector_not_found"“"""
    for lage in ("rest", "ordner_weg"):
        w = _m1_welt(Welt(tmp_path / ("m1-" + lage), monkeypatch, langdatei=False))
        monkeypatch.setattr(w, "orca", _mit_fremdhost(w))
        if lage == "rest":
            w.baue_rest()
            erwartet_text = "Rest ohne Git-Verknüpfung geräumt"
        else:
            w.baue_ordner_weg()
            erwartet_text = "Ordner weg"
        assert w.lauf("--hans-wort", "ja") == 0, (lage, capsys.readouterr())
        aus = capsys.readouterr().out
        assert erwartet_text in aus and "Zweig weg" in aus and "Orca-Eintrag weg" in aus
        assert not w.wt.exists() and not w.zweig_da() and not w.steuer.exists()
        assert w.wt_rm_aufrufe() == []          # kein Eintrag -> kein Werkstueck-rm
        assert w.steuer_entry is False
        # Beleg des neuen Wegs: Selektor-Versuch UND ungefilterte Neulesung je Lesung.
        selektor_agent = [c for c in w.orca_calls
                          if c[1:3] == ("agent", "list") and "--worktree" in c]
        ohne_selektor_agent = [c for c in w.orca_calls
                               if c[1:3] == ("agent", "list") and "--worktree" not in c]
        selektor_terminal = [c for c in w.orca_calls
                             if c[1:3] == ("terminal", "list") and "--worktree" in c]
        ohne_selektor_terminal = [c for c in w.orca_calls
                                  if c[1:3] == ("terminal", "list") and "--worktree" not in c]
        assert selektor_agent and ohne_selektor_agent, (lage, w.orca_calls)
        # Terminal-Lesungen gibt es nur am Rest-Ordner selbst (Ordner weg: keine).
        if lage == "rest":
            assert selektor_terminal and ohne_selektor_terminal, (lage, w.orca_calls)


def test_rest_orca_kennt_pfad_nicht_sitzung_blockiert(tmp_path, monkeypatch, capsys):
    """M1, Gegenfaelle: eine Sitzung oder ein Terminal im Rest in der UNGEFILTERTEN Liste, eine
    gekuerzte Liste oder ein anderer Fehlercode -> nichts geloescht.
Nachbar: test_werkstueck_orca_nachweis_fehlt_kein_rm[sitzung] (tests/test_orca_ticket_4614_langpfad.py:610, T18) · nur dieser fängt: der Blocker steckt in der UNGEFILTERTEN Lesung nach dem Selektor-Fallback (bzw. der Fallback ist ungeeignet) und haelt Rest, Zweig und Steuer-Ordner an; der Nachbar liest mit passendem Selektor und deckt den Fallback nicht

    Rueckverfolgung: tests/test_orca_ticket_4614_langpfad.py::test_rest_orca_kennt_pfad_nicht_sitzung_blockiert
    | Plan I6, BAUPLAN_SYS-FIXDIENST-01_ende-langpfad.md | „I1-I5 werden unmittelbar vor der
    Loeschung neu gelesen“"""
    for fall in ("sitzung", "terminal", "gekuerzt", "anderer_fehler"):
        w = _m1_welt(Welt(tmp_path / ("m1b-" + fall), monkeypatch, langdatei=False))
        monkeypatch.setattr(w, "orca", _mit_fremdhost(w))
        w.baue_rest()
        if fall == "sitzung":
            w.sitzungen_ohne_selektor = [{"orcaSessionId": "s1", "state": "working",
                                          "worktreeId": "repo-werkstueck::" + str(w.wt)}]
            erwartet = "arbeitet"
        elif fall == "terminal":
            w.terminals_ohne_selektor = [{"worktreeId": "repo-werkstueck::" + str(w.wt),
                                          "worktreePath": str(w.wt),
                                          "connected": True, "orphaned": False}]
            erwartet = "lebendes Terminal"
        elif fall == "gekuerzt":
            w.gekuerzt_ohne_selektor = True
            erwartet = "truncated ist true"
        else:
            w.selektor_fehler_code = "selector_disabled"
            erwartet = "selector_disabled"
        assert w.lauf("--hans-wort", "ja") == 1, (fall, capsys.readouterr())
        text = "".join(capsys.readouterr())
        assert erwartet in text, (fall, text)
        assert w.wt.exists() and w.zweig_da() and w.steuer.exists()
        assert w.wt_rm_aufrufe() == [] and w.steuer_entry is True


def test_nur_zweig_kein_hindernis_fuer_start_und_verwerfen(tmp_path, monkeypatch, capsys):
    """M2: ein uebriger Ticket-Zweig ohne Ordner und ohne Orca-Eintrag blockiert `auf`
    (Werkstueck-Pruefung) und `ende --verworfen`/`ruhen` (Verworfen-Vorpruefung) nicht mehr,
    weil die Zweig-Quelle nur im Loesch-Weg abgefragt wird; der Loesch-Weg findet den Fund
    weiter (Plan I8 unveraendert: ein Rest-ORDNER bleibt kein Arbeitsort).
Nachbar: test_rest_kein_start_kein_verwerfen (tests/test_orca_ticket_4614_langpfad.py:438, T11) · nur dieser fängt: der ZWEIG-Fund ohne Ordner und Eintrag blockiert auf/verworfen nicht mehr; T11 prueft den Rest-ORDNER (I8), der weiter abbricht

    Rueckverfolgung: tests/test_orca_ticket_4614_langpfad.py::test_nur_zweig_kein_hindernis_fuer_start_und_verwerfen
    | Code-Review cr-b9c9e7748b04-270cfb0-5 | „`auf`, `ruhen` und `ende --verworfen`“"""
    w = Welt(tmp_path / "m2", monkeypatch, langdatei=False)
    w.wt_entry = False
    w.baue_ordner_weg()
    assert not w.wt.exists() and w.zweig_da()
    ziel = ot.Ziel(w.steuer, "ticket/2118-steuer")
    eintraege = ot.orca_eintraege(w, lokaler_pfad=w.steuer)
    # Start/Verwerfen: ohne rest_erlaubt keine Zweig-Quelle -> kein Fund, Lauf geht weiter.
    assert ot.werkstuecke_finden(w, ziel, eintraege) == []
    assert ot.werkstueck_starten(w, w.projekt, ziel, pruefen=True) is None
    assert ot.verworfen_vorpruefung(w, ziel, NR, praxis=False) \
        == "Praxis-Tor entfaellt: ruhen schliesst das Ticket nicht"
    # Loesch-Weg: derselbe Fund bleibt (keine Abschwaechung von T28/T36).
    funde = ot.werkstuecke_finden(w, ziel, eintraege, None, True)
    assert len(funde) == 1 and funde[0].nur_zweig and funde[0].ziel.zweig == w.wt_branch


def test_vorschau_rest_nennt_terminal_und_halter(tmp_path, monkeypatch, capsys):
    """M3: der Rest-Zweig der Vorschau liest Sitzung, Terminal und Halter (nur lesend) und
    meldet nicht „raeumbar“, wenn einer davon blockiert; die frische Lesung vor der Loeschung
    bleibt.
Nachbar: test_rest_aendert_sich_vor_loeschung (tests/test_orca_ticket_4614_langpfad.py:456, T10) · nur dieser fängt: die VORSCHAU nennt Terminal und Halter am Rest, statt „räumbar“ zu melden; T10 prueft die frische Lesung erst im Wirklauf vor der Loeschung

    Rueckverfolgung: tests/test_orca_ticket_4614_langpfad.py::test_vorschau_rest_nennt_terminal_und_halter
    | Code-Review cr-b9c9e7748b04-270cfb0-7 | „Vorschau“"""
    # Basis: Rest ohne Terminal und ohne Halter bleibt in der Vorschau raeumbar.
    w = Welt(tmp_path / "m3-basis", monkeypatch, langdatei=False)
    w.baue_rest()
    b = ot.pruefen(w, ot.Ziel(w.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b.urteil == "raeumbar", (b.urteil, b.unsauber)

    # Terminal im Rest: die Vorschau nennt es, statt raeumbar zu melden.
    w2 = Welt(tmp_path / "m3-terminal", monkeypatch, langdatei=False)
    w2.baue_rest()
    w2.terminale[ot.norm(w2.wt)] = [{"worktreeId": "repo-werkstueck::" + str(w2.wt),
                                     "worktreePath": str(w2.wt),
                                     "connected": True, "orphaned": False}]
    b2 = ot.pruefen(w2, ot.Ziel(w2.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b2.urteil != "raeumbar", (b2.urteil, b2.unsauber)
    assert "lebendes Terminal" in b2.unsauber and str(w2.wt) in b2.unsauber
    assert w2.wt.exists() and w2.zweig_da() and w2.steuer.exists()

    # Halter im Rest: die Vorschau nennt ihn.
    w3 = Welt(tmp_path / "m3-halter", monkeypatch, langdatei=False)
    w3.baue_rest()
    w3.halter = SimpleNamespace(treffer=[(4711, "editor.exe")], fehler=[],
                                nicht_lesbar=0, nicht_lesbar_eigen=0, dateien=0)
    b3 = ot.pruefen(w3, ot.Ziel(w3.steuer, "ticket/2118-steuer"), "ja", True, repo_wurzeln={})
    assert b3.urteil != "raeumbar", (b3.urteil, b3.unsauber)
    assert "Halter" in b3.unsauber and "editor.exe" in b3.unsauber
    assert w3.wt.exists() and w3.zweig_da() and w3.steuer.exists()


@WINDOWS_MAXPATH
def test_halter_langpfad_exklusiv_gemessen(tmp_path):
    """Nachbar: test_langpfad_unc_form; nur dieser prueft echte Halter-Lesung.
    Rueckverfolgung: Messung #4614 2026-12-21 | „Restart Manager: Registrierung rc=29“
    """
    p = tmp_path / _long_rel()
    _write_lang(p)
    vorher = os.stat(_lang(p)).st_mtime_ns
    os.chmod(_lang(p), stat.S_IREAD)
    try:
        fehler = []
        dateien = ot.halter_dateien(tmp_path, fehler)
        assert str(p) in dateien and not fehler
        assert ot.restart_manager_halter(ot._RmWindows(), dateien) == []
        assert os.stat(_lang(p)).st_mtime_ns == vorher
    finally:
        os.chmod(_lang(p), stat.S_IWRITE)


@WINDOWS_MAXPATH
def test_halter_langpfad_gehalten_blockiert(tmp_path):
    """Nachbar: test_halter_langpfad_exklusiv_gemessen; nur dieser haelt ein echtes Handle.
    Rueckverfolgung: Plan I4 | „Halter“
    """
    p = tmp_path / _long_rel()
    _write_lang(p)
    # V1: Kindprozess erforderlich, damit ein fremder Prozess das Handle haelt.
    for modus in ('rb', 'r+b'):
        kind = subprocess.Popen(
            [sys.executable, '-u', '-c',
             'import sys; f=open(sys.argv[1],sys.argv[2]); print("bereit",flush=True); sys.stdin.read()',
             _lang(p), modus], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, creationflags=flags_verborgen())
        try:
            # Ausgabe signalisiert das geoeffnete Handle; kein zeitbasierter Schlaf.
            assert kind.stdout.readline().strip() == 'bereit'
            treffer = ot.restart_manager_halter(ot._RmWindows(), [str(p)])
            meldung = ' '.join(name for _, name in treffer)
            assert treffer and str(p) in meldung and 'Prozess unbekannt' in meldung
        finally:
            kind.communicate(input='', timeout=60)


@pytest.mark.parametrize('blocker', ['terminal', 'halter', 'ordner-weg'])
def test_rest_terminal_oder_halter_vor_dem_schliessen(tmp_path, monkeypatch, capsys, blocker):
    """Nachbar: test_vorschau_rest_nennt_terminal_und_halter; nur dieser prueft Wirklauf.
    Rueckverfolgung: Code-Review cr-1cadaba04469-bb6d667-1 | „before anything is closed“
    """
    w = Welt(tmp_path, monkeypatch, langdatei=False)
    w.baue_rest()
    if blocker == 'ordner-weg':
        shutil.rmtree(w.wt)
    if blocker == 'halter':
        w.halter = SimpleNamespace(treffer=[(4711, 'editor.exe')], fehler=[],
                                  nicht_lesbar=0, nicht_lesbar_eigen=0, dateien=0)
    else:
        w.terminale[ot.norm(w.wt)] = [{'worktreeId': 'repo-werkstueck::' + str(w.wt),
                                      'worktreePath': str(w.wt), 'connected': True, 'orphaned': False}]
    b = ot.pruefen(w, ot.Ziel(w.steuer, 'ticket/2118-steuer'), 'ja', False, repo_wurzeln={})
    assert b.urteil != 'raeumbar', (b.urteil, b.unsauber)
    assert ('Terminal' in b.unsauber if blocker != 'halter' else 'Halter' in b.unsauber)
    assert w.zweig_da() and w.steuer.exists()


def test_nur_orca_eintrag_bei_fremdhost_ausgetragen(tmp_path, monkeypatch, capsys):
    """Nachbar: test_wiederholung_nur_orca_eintrag; nur dieser laesst Fremdhosts aus.
    Rueckverfolgung: Code-Review cr-1cadaba04469-bb6d667-2 | „can never be cleared“
    """
    w = Welt(tmp_path, monkeypatch, langdatei=False)
    w.baue_rest()
    shutil.rmtree(w.wt)
    w.git('branch', '-D', ZWEIG, cwd=w.haupt)
    w.omitted_hosts = ['fremd']
    assert w.lauf('--hans-wort', 'ja') == 0
    assert not w.wt_entry and not w.steuer.exists()


@pytest.mark.parametrize('aenderung', [{'parentWorktreeId': None}, {'hostId': 'fremd'}])
def test_rest_ohne_eltern_oder_fremder_host_vor_wirkung_abbruch(
        tmp_path, monkeypatch, capsys, aenderung):
    """Nachbar: test_werkstueck_orca_nachweis_fehlt_kein_rm; nur dieser prueft VOR Loeschung.
    Rueckverfolgung: Code-Review cr-1cadaba04469-bb6d667-4 | „before any effect“
    """
    w = Welt(tmp_path, monkeypatch, langdatei=False)
    w.baue_rest()
    original = w._entries
    def entries():
        daten = original()
        daten[1].update(aenderung)
        if aenderung.get('parentWorktreeId', 'steuer-id') is None:
            daten[0]['childWorktreeIds'] = []
        return daten
    monkeypatch.setattr(w, '_entries', entries)
    with pytest.raises(ot.Abbruch):
        ot.pruefen(w, ot.Ziel(w.steuer, 'ticket/2118-steuer'), 'ja', False, repo_wurzeln={})
    assert w.wt.exists() and w.zweig_da() and w.steuer.exists()


def test_unverknuepfter_eintrag_mit_zweig_wird_genannt(tmp_path, monkeypatch):
    """Nachbar: test_zweig_ohne_ordner_und_eintrag_gefunden; nur dieser hat einen verwaisten Eintrag.
    Rueckverfolgung: Code-Review cr-b9c9e7748b04-270cfb0-3 | „Orca“
    """
    w = Welt(tmp_path, monkeypatch, langdatei=False)
    w.baue_rest()
    shutil.rmtree(w.wt)
    w.wt_override['parentWorktreeId'] = None
    daten = w.orca('worktree', 'list')
    daten['worktrees'][0]['childWorktreeIds'] = []
    with pytest.raises(ot.Abbruch):
        ot.werkstuecke_finden(w, ot.Ziel(w.steuer, 'ticket/2118-steuer'),
                              daten['worktrees'], rest_erlaubt=True)


def test_git_ausgabe_sprachneutral(tmp_path, monkeypatch):
    """Nachbar: test_prozess_longpaths_umgebung_fortgezaehlt; nur dieser prueft Git-Sprache.
    Rueckverfolgung: Code-Review cr-8c3a178c2ec7-47ed3a1-4 | „LC_ALL“
    """
    gesehen = []
    def run(argv, **kw):
        gesehen.append((argv, kw['env']))
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    monkeypatch.setattr(subprocess, 'run', run)
    monkeypatch.setenv('LC_ALL', 'de_DE')
    monkeypatch.setenv('LANGUAGE', 'de')
    ot.Naht.prozess(None, ['git', 'status'], tmp_path)
    assert gesehen[0][0] == ['git', 'status']
    assert gesehen[0][1]['LC_ALL'] == gesehen[0][1]['LANGUAGE'] == 'C'
