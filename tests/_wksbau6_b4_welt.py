"""Gemeinsame Attrappe der Beispiel- und Landungs-Tests von W-KSBAU-6 B'4 (`Welt`): Attrappen an den
Nahtstellen von `cmd_landen`, KEIN Kindprozess und KEIN `git init` (leicht, ohne Marke `schwer`).
Ausgelagert aus `test_wksbau6_b4_beispiele.py`, damit `test_wksbau6_b4_landung.py` nicht dessen
Wegwerf-Git-Tests (Kindprozesse) importiert; Inhalt und Verhalten unveraendert."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

NR = "9301"
ZWEIG = "ticket/9301-x"
TICKET_REPO = "Hans-Henschel/kalter-stern"
PAPIER = "docs/vorhaben/BAUPLAN_B4_Probe.md"


SHA_CODE = "c0de" * 10
SHA_PAPIER = "9a9e" * 10
# `fetch` fehlt absichtlich: ein lesendes `git fetch origin` vor dem Stopp ist plankonform (L3, B'4.2).
MUTIEREND = {"rebase", "push", "commit", "add", "merge", "reset", "checkout", "worktree"}


LESEND = {"rev-list", "rev-parse", "log", "merge-base", "fetch", "diff", "status", "show", "ls-tree", "cat-file",
          "for-each-ref"}


def _kern(args):
    """Git-Argumente ohne vorangestellte Optionen `-c <k=v>` und `-C <dir>` (echte Aufrufe tragen sie,
    z. B. `git -c core.quotePath=false log --no-renames --name-only ...`)."""
    a = list(args)
    while len(a) >= 2 and a[0] in ("-c", "-C"):
        a = a[2:]
    return tuple(a)



class Welt:
    """Attrappen an den Nahtstellen von `cmd_landen`; kein echtes Git, kein gh, kein Netz.

    Der Stand der Seiten wird an den **untersten** Nahtstellen abgebildet, damit jede plangetreue Umsetzung
    (eigene Lesung oder Wiederverwendung von `_landestand_mangel`) die Lagen unterscheiden kann:
    `git rev-list --count origin/main..HEAD` je Ordner (Commits vor main) und `gh pr view` je Ordner
    (`wm._gh_json`: gemergter Kopf). Daraus ergeben sich drei Lagen je Seite:
      ungelandet = Commits vor main, kein PR-Beleg · gelandet = 0 Commits und PR MERGED mit diesem Kopf ·
      leer = 0 Commits und kein PR.
    `ks_bau=True`: der Ticket-Ordner gehoert zu `ks-bau` (Rolle code/papier), sonst Alt-Ticket (kalter-stern)."""

    def __init__(self, monkeypatch, tmp_path, ks_bau=True, code="ungelandet", papier="ungelandet",
                 code_dirty=(), papier_ergebnis="LANDED"):
        assert code in ("ungelandet", "gelandet", "leer") and papier in ("ungelandet", "gelandet", "leer")
        self.ts = importlib.import_module("ticket_sitzung")
        self.wm = importlib.import_module("welle_merge")
        self.code = tmp_path / NR
        self.papier = tmp_path / "kalter-stern" / NR
        self.code.mkdir(parents=True)
        if ks_bau:
            self.papier.mkdir(parents=True)
        self.landungen = []          # (repo, hauptordner, text)
        self.kommentare = []
        self.git_calls = []          # (args, cwd)
        self.gh_calls = []           # cwd der gh-Aufrufe (nur lesend: `pr view`)
        self.bedingt_calls = []      # (URL, Arbeitsordner), auch unerwartete Abrufe
        self.check_runs_erwartet = False
        self.papier_aufrufe = []     # (Argument, Ergebnis) von `papier_ordner_von`
        self.reihen = []             # Ordner, fuer die die Pruefreihe lief (sie enthaelt fetch und rebase)
        self.vergleiche = []         # Aufrufe von bv._beispiel_vergleich
        self.ks_bau = ks_bau
        self.stand = {"code": code, "papier": papier}
        self.code_dirty = list(code_dirty)
        self.papier_ergebnis = papier_ergebnis
        ts, wm = self.ts, self.wm
        mp = monkeypatch

        def ok(name, wert):
            mp.setattr(ts, name, wert, raising=False)

        ok("_landeordner_suchen", lambda *a: self.code)
        ok("_landeordner_pruefen", lambda *a: ZWEIG)
        ok("_ist_ks_bau_ordner", lambda o: self.ks_bau and Path(o) in (self.code, self.papier))
        ok("papier_ordner_von", self._papier_ordner_von)
        ok("_ticket_lage", self._lage)
        ok("_zustand_optionen", lambda *a: {})
        ok("_pruefreihe", self._reihe)
        ok("_papiere_landen", lambda *a: None)
        ok("_ersatz_landen", lambda *a, **k: [])
        ok("_ersatz_kommentare", lambda *a: None)
        ok("_zustand_landen", lambda *a: [])
        ok("_uncommittet", lambda o: list(self.code_dirty) if Path(o) == self.code else [])
        ok("_abschluss_baustein", lambda *a, **k: None)
        ok("_pr_lesen", lambda *a: None)
        ok("_offene_prs_nachziehen", lambda *a: 0)
        ok("_halte_zeilen_text", lambda *a: "")
        ok("_bau_repo", lambda: TICKET_REPO)
        ok("_repo_von", lambda bau, projekt: bau.split("/")[0] + "/" + projekt)
        ok("_projekt_repo_erreichbar", lambda *a: None)
        ok("_hauptordner", lambda o: "KS-BAU-HAUPT" if (self.ks_bau and Path(o) == self.code) else "KALTER-STERN-HAUPT")
        ok("_pr_landen_mit_vortest", self._landen)
        ok("_issue_kommentar", lambda nr, text, **k: self.kommentare.append(text) or True)
        ok("_folge_uebersehen_schreiben", lambda *a, **k: None)
        ok("_merge_nachlese", lambda *a, **k: None)
        ok("_nach_landen", lambda *a, **k: 0)
        ok("_praxis_nach_landung", lambda *a, **k: None)
        ok("_board_abgleich", lambda *a, **k: None)
        ok("_aktivierung_abnehmen", lambda *a, **k: None)
        ok("_halt_labels", lambda *a, **k: None)
        ok("_landen_sichtung", lambda *a, **k: None)
        ok("_konfig", lambda *a, **k: "")
        ok("_fremd_tests", lambda *a: None)
        ok("git", self._git)
        mp.setattr(wm, "_gh_json", self._gh_json)
        mp.setattr(wm, "_gh_bedingt", self._gh_bedingt)
        mp.setattr(wm, "pruefweg_dateien", lambda *a: [])   # liest echtes Git; die Welt hat keins
        import rot_tor
        mp.setattr(rot_tor, "rot_tor_pruefen", lambda *a: (0, "ok"))
        import beispiel_vergleich as bv
        mp.setattr(bv, "_beispiel_vergleich", self._vergleich)

    # -- unterste Nahtstellen
    def _seite(self, cwd):
        cwd = Path(cwd) if cwd else None
        if cwd == self.code:
            return "code"
        if cwd == self.papier:
            return "papier"
        return None

    def _git(self, *args, cwd=None, **kw):
        self.git_calls.append((args, Path(cwd) if cwd else None))
        seite = self._seite(cwd)
        out = ""
        k = _kern(args)
        if k[:3] == ("rev-list", "--count", "origin/main..HEAD"):
            out = "1\n" if seite and self.stand[seite] == "ungelandet" else "0\n"
        elif k[:2] == ("rev-parse", "HEAD"):
            out = (SHA_CODE if seite == "code" else SHA_PAPIER) + "\n"
        elif k[:1] == ("merge-base",):
            out = "ba5e1234\n"
        elif k[:1] == ("rebase",) and seite == "papier" and self.papier_ergebnis == "BLOCKED":
            return SimpleNamespace(stdout="", stderr="CONFLICT (content): Merge conflict in docs/x.md",
                                   returncode=1)
        elif k[:1] == ("log",) and "--name-only" in k:
            out = (PAPIER + "\n") if seite == "papier" else ""
        return SimpleNamespace(stdout=out, stderr="", returncode=0)

    def _papier_ordner_von(self, o):
        erg = self.papier if self.ks_bau else Path(o)   # L6: Alt-Ordner liefern sich selbst
        self.papier_aufrufe.append((Path(o), erg))
        return erg

    def _gh_bedingt(self, url, merker, gh=None, *, cwd="."):
        self.bedingt_calls.append((url, cwd))
        if not self.check_runs_erwartet:
            raise AssertionError(f"unerwarteter gh-Aufruf: {url!r}")
        return {"check_runs": []}, True, ""

    def _gh_json(self, args_list, cwd):
        self.gh_calls.append(Path(cwd) if cwd else None)
        if list(args_list[:2]) == ["pr", "view"]:
            if self._seite(cwd) == "code" and self.stand["code"] == "gelandet":
                return {"number": 77, "state": "MERGED", "headRefOid": SHA_CODE}, ""
            return None, "gh pr view gescheitert: no pull requests found for branch \"%s\"" % ZWEIG
        raise AssertionError("unerwarteter gh-Aufruf: %r" % (args_list,))

    def _vergleich(self, ns, worktree, main_root, manifest, claim_base_sha, execute, **kw):
        self.vergleiche.append({"worktree": Path(worktree), "manifest": list(manifest or []), "kw": kw})
        return 0

    # -- Attrappen der Landeschritte
    def _lage(self, wm, ordner, nr, stand=None):
        if stand is not None:
            stand["projekt"] = None
        return False, 0

    def _reihe(self, args, ordner, zweig, nr, steuer, stand, nur_pruefen=False):
        """Die echte Reihe enthaelt Beispiel-Vergleich, fetch und rebase; hier: der echte Beispiel-Vergleich-
        Einstieg `_beispiele_pruefen` (an `bv._beispiel_vergleich` aufgezeichnet), sonst nur die Aufzeichnung."""
        self.reihen.append(Path(ordner))
        rc, meldung = self.ts._beispiele_pruefen(ordner, None, nr, schreiben=False)
        if rc != 0:
            yield meldung
        yield self.ts.FORM_ENDE
        if not nur_pruefen:
            # wie die echte Reihe: fetch, dann Rebase; ein Konflikt endet hier laut (Exit 2 beim Aufrufer)
            self.ts.git("fetch", "origin", cwd=str(ordner))
            rb = self.ts.git("rebase", "origin/main", cwd=str(ordner), check=False)
            if rb.returncode != 0:
                yield ("ABBRUCH: Rebase auf origin/main hat Konflikte (rebase noetig): %s\n"
                       "Konflikt loesen, dann `landen %s` erneut." % (rb.stderr.strip(), nr))
                return
        stand.update(konflikt=False, zaehler=1, uebergabe="uebergabe", abschluss_baustein="x")

    def _landen(self, wm, repo, hauptordner, zweig, commit, **kw):
        self.landungen.append((Path(repo), hauptordner, kw.get("text", "")))
        if Path(repo) == self.papier and self.papier_ergebnis != "LANDED":
            return wm.PrLandung("BLOCKED", "rebase noetig: Konflikt mit origin/main", "88")
        if self.papier_ergebnis == "ROT" and Path(repo) == self.code:
            return wm.PrLandung("BLOCKED", "Pflicht-Check ks-tests rot am Kopf %s - PR #77 bleibt offen, "
                                "main unberuehrt" % commit[:12], "77", merge_gestartet=True)
        nr = "77" if Path(repo) == self.code else "88"
        self.stand["code" if Path(repo) == self.code else "papier"] = "gelandet"
        return wm.PrLandung("LANDED", "gelandet", nr, kopf=commit)

    def args(self, papier=False, nur_pruefen=False):
        return SimpleNamespace(nr=NR, beispiele_hans_go=None, nur_pruefen=nur_pruefen, tests=[], papier=papier,
                               zustand=[], worktrees_dir=None, tafel_gilt=False)

    def landen(self, capsys, papier=False):
        rc = self.ts.cmd_landen(self.args(papier=papier))
        erfasst = capsys.readouterr()
        return rc, erfasst.out, erfasst.err

    def nicht_lesende_git_aufrufe(self, seite):
        """Alle Git-Aufrufe im Ordner der Seite, die nicht zu den rein lesenden gehoeren (fetch ist lesend)."""
        ordner = self.code if seite == "code" else self.papier
        return [a for a, c in self.git_calls if c == ordner and _kern(a)[:1] and _kern(a)[0] not in LESEND]

    def baum(self):
        """Dateibaum beider Ordner (Namen), um "im Papier-Repo aendert sich nichts" am Baum zu pruefen."""
        return {str(o): sorted(str(p.relative_to(o)) for p in o.rglob("*")) for o in (self.code, self.papier)
                if o.exists()}

    def mutierende_git_aufrufe(self, seite):
        ordner = self.code if seite == "code" else self.papier
        return [a for a, c in self.git_calls if c == ordner and _kern(a)[:1] and _kern(a)[0] in MUTIEREND]
