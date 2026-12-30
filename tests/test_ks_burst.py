"""W4 E1d: echter Schaltablauf mit injizierter gh/git-Grenze, kein Netz."""
import json
import os
import subprocess
from types import SimpleNamespace

import pytest

from scripts import ks_burst as burst
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Git-Objekttransport ueber die Produktions-IO muss bytegenau mit echtem Git geprueft werden; ein Fake verdeckt Windows-Pipe-Fehler",
    zustaendig="SYS-PCLAST-01 #1438",
)


ECHTE_VORPRUEFUNG = burst.welle_merge._vortest_vorpruefung

# 1 / 2 | Hans 2026-12-18 #4914 (vorher 2 / 3, Hans 2026-12-11 #4128) | bewusst als Literale, nicht aus dem Modul gelesen:
# aendert jemand die Konstanten in ks_burst.py, wird der Test rot und zwingt zur Rueckfrage.
RUHE = 1
BURST = 2


@pytest.fixture(autouse=True)
def vortest_netzgrenze(monkeypatch):
    monkeypatch.setattr(burst.welle_merge, "_vortest_vorpruefung", lambda *args: "")
    # liest echtes Git; das Label prueft test_landen_pruefweg.py
    monkeypatch.setattr(burst.welle_merge, "pruefweg_freigeben", lambda *args, **kw: "")


class FakeIO:
    def __init__(self, weg="auto", vorher="", n=RUHE, *, root=None):
        self.root = root
        self.vars = {"KS_TEST_WEG": weg, "KS_TEST_WEG_VORHER": vorher}
        self.n = n
        self.calls = []
        self.messages = []
        self.pr = False
        self.pr_labels = [{"name": "ks-burst"}]
        self.open_an = False
        self.close_state = "CLOSED"
        self.fail_read = False
        self.remote = False
        self.fail_create = False
        self.states = ["OPEN", "MERGED"]
        self.counts = [2, 1]
        self.interrupt = False
        self.target = None
        self.tree_input = ""
        self.config = ""

    def say(self, text):
        self.messages.append(text)

    def pause(self):
        self.calls.append(["pause"])
        if self.interrupt:
            raise KeyboardInterrupt()

    def run(self, args, *, input=None):
        self.calls.append(args)
        if args[:3] == ["gh", "variable", "list"]:
            if self.fail_read:
                raise burst.BurstFehler("Lesen gescheitert")
            return json.dumps([{"name": n} for n in self.vars])
        if args[:3] == ["gh", "variable", "get"]:
            return self.vars[args[3]]
        if args[:3] == ["gh", "variable", "set"]:
            self.vars[args[3]] = args[5]
            return ""
        if args[:2] == ["git", "rev-parse"]:
            if args[2] == "--show-toplevel":
                # Kein echter Checkout: auf dem Runner ist der Produktions-main
                # genau dieser Checkout (wurzeln findet den gemeinsamen Git-Ort).
                return str(self.root) if self.root is not None else "fake-repo"
            return "tree" if args[2] == "FETCH_HEAD^{tree}" else "a" * 40
        if args[:2] == ["git", "fetch"]:
            return ""
        if args[:2] == ["git", "show"]:
            # main ("a"*40) und die gemeinsame Basis ("c"*40) tragen den Ausgangswert, der Antrags-Kopf den Zielwert.
            n = self.n if args[2].startswith(("a" * 40, "c" * 40)) else self.target
            return f"merge_queue:\n  max_parallel_checks: {n}\nqueue_rules: []\n"
        if args[:2] == ["git", "merge-base"]:
            return "c" * 40
        if args[:3] == ["git", "--no-optional-locks", "diff"]:
            return ".mergify.yml\0"
        if args[:2] == ["gh", "api"]:
            if self.open_an:
                return json.dumps([[{"html_url": "https://example/pr/an",
                                     "head": {"ref": "ks-burst/an-old-main"},
                                     "labels": [{"name": "ks-burst"}]}]])
            # Schaltziel aus dem Ausgangs-N; vorhandener PR darf auf aelterem main basieren.
            self.target = BURST if self.n == RUHE else RUHE
            richtung = "an" if self.target == BURST else "aus"
            return json.dumps([[{"html_url": "https://example/pr/1",
                                 "head": {"ref": f"ks-burst/{richtung}-old-main"},
                                 "labels": self.pr_labels}]] if self.pr else [[]])
        if args[:2] == ["git", "hash-object"]:
            self.config = input
            return "blob"
        if args[:2] == ["git", "ls-tree"]:
            return "100644 blob old\t.mergify.yml\0" "100644 blob keep\tREADME.md\0"
        if args[:2] == ["git", "mktree"]:
            self.tree_input = input
            return "tree"
        if args[:2] == ["git", "commit-tree"]:
            return "commit"
        if args[:2] == ["git", "push"]:
            assert self.vars["KS_TEST_WEG"] == "burst"
            self.remote = True
            return ""
        if args[:3] == ["gh", "pr", "create"]:
            if self.fail_create:
                raise burst.BurstFehler("PR gescheitert")
            self.pr = True
            return "https://example/pr/1"
        if args[:3] in (["gh", "pr", "edit"], ["gh", "pr", "comment"]):
            return ""
        if args[:3] == ["gh", "pr", "close"]:
            assert self.vars["KS_TEST_WEG"] == "burst"
            self.open_an = False
            return ""
        if args[:3] == ["gh", "pr", "view"]:
            if args[-1] == "number,headRefOid":
                return json.dumps({"number": 1, "headRefOid": "b" * 40})
            if args[3] == "https://example/pr/an":
                if self.close_state == "MERGED":
                    self.n = BURST
                return json.dumps({"state": self.close_state})
            state = self.states.pop(0)
            if state == "MERGED":
                self.n = self.target
                self.pr = False
            return json.dumps({"state": state})
        if args[:2] == ["git", "ls-remote"]:
            if args[-1] != "mergify/merge-queue/*":
                return ("a" * 40 + "\trefs/heads/" + args[-1]) if self.remote else ""
            count = self.counts.pop(0)
            assert self.vars["KS_TEST_WEG"] == "burst"
            return "\n".join(f"{'b' * 40}\trefs/heads/mergify/merge-queue/{i}" for i in range(count))
        raise AssertionError(f"Unerwarteter Aufruf {args}")


@pytest.mark.parametrize("runner_umgebung", [False, True])
def test_an_aus_auto_mit_reihenfolge_und_konfigbaum(tmp_path, monkeypatch, runner_umgebung):
    if runner_umgebung:
        for name, value in {"GITHUB_ACTIONS": "true", "CI": "true",
                            "GITHUB_HEAD_REF": "mergify/merge-queue/x",
                            "PYTHONUTF8": "1", "GIT_AUTHOR_NAME": "Runner Test",
                            "GIT_AUTHOR_EMAIL": "runner@example.invalid",
                            "GIT_COMMITTER_NAME": "Runner Test",
                            "GIT_COMMITTER_EMAIL": "runner@example.invalid"}.items():
            monkeypatch.setenv(name, value)
    io = FakeIO(root=tmp_path)
    assert burst.main(["an"], io=io) == 0, io.messages
    # #3643: an schreibt zusaetzlich KS_BURST_ORT (Vorgabe auto).
    assert io.vars == {"KS_TEST_WEG": "burst", "KS_TEST_WEG_VORHER": "auto", "KS_BURST_ORT": "auto"}
    assert io.n == BURST
    assert f"max_parallel_checks: {BURST}" in io.config
    assert "100644 blob keep\tREADME.md" in io.tree_input
    assert "100644 blob blob\t.mergify.yml" in io.tree_input
    writes = [c for c in io.calls if c[:3] == ["gh", "variable", "set"]]
    # #3643: Ort zuerst, dann VORHER, dann burst.
    assert writes == [["gh", "variable", "set", "KS_BURST_ORT", "--body", "auto"],
                      ["gh", "variable", "set", "KS_TEST_WEG_VORHER", "--body", "auto"],
                      ["gh", "variable", "set", "KS_TEST_WEG", "--body", "burst"]]
    assert io.calls.index(writes[-1]) < next(i for i, c in enumerate(io.calls) if c[:2] == ["git", "push"])
    assert any(c[-2:] == ["--body", "@mergifyio queue"] for c in io.calls)
    assert any("OPEN" in m for m in io.messages)
    assert not any(c[:2] in (["git", "checkout"], ["git", "switch"], ["git", "worktree"]) for c in io.calls)


def _strenges_subprocess_run(gesehen, schalter):
    """Wie das echte subprocess.run: jedes Argument muss str/bytes/PathLike sein."""
    def run(befehl, **kwargs):
        for arg in befehl:
            if not isinstance(arg, (str, bytes, os.PathLike)):
                raise TypeError("expected str, bytes or os.PathLike object, not "
                                + type(arg).__name__)
        gesehen.append(list(befehl))
        out = ""
        if befehl[1:3] == ["variable", "get"]:
            out = schalter
        elif befehl[1] == "api":
            out = json.dumps({"check_runs": [{"name": "ks-vortest", "status": "completed",
                                              "conclusion": "success", "id": 1}]})
            if "-i" in befehl:
                out = 'HTTP/2.0 200 OK\r\nEtag: "e1"\r\n\r\n' + out
        return subprocess.CompletedProcess(befehl, 0, out, "")
    return run


@pytest.mark.parametrize("schalter", ["an", "aus"])
@pytest.mark.parametrize("ziel", [BURST, RUHE])
def test_konfig_pr_echte_vorpruefung_gibt_nur_str_an_subprocess(monkeypatch, tmp_path, schalter, ziel):
    """Fangt: PR-Nummer als int in `gh pr edit <nummer>` (TypeError nach dem PR-Anlegen)."""
    (tmp_path / ".mergify.yml").write_text(
        "queue_rules:\n  - name: default\n    queue_conditions:\n"
        "      - check-success = ks-vortest\n", encoding="utf-8")
    monkeypatch.setattr(burst.welle_merge, "_vortest_vorpruefung", ECHTE_VORPRUEFUNG)
    gesehen = []
    monkeypatch.setattr(burst.welle_merge.subprocess, "run",
                        _strenges_subprocess_run(gesehen, schalter))
    io = FakeIO(n=RUHE if ziel == BURST else BURST, weg="burst", root=tmp_path)
    burst.konfig_pr(io, ziel)
    assert any(c[:3] == ["gh", "pr", "edit"] and c[3] == "1" for c in gesehen)
    assert any(c[:3] == ["gh", "pr", "comment"] for c in io.calls)


@pytest.mark.parametrize("richtung", ["an", "aus"])
def test_alle_aufrufargumente_an_gh_und_git_sind_str(tmp_path, richtung):
    io = FakeIO(weg="burst" if richtung == "aus" else "auto",
                n=BURST if richtung == "aus" else RUHE, root=tmp_path)
    assert burst.main([richtung], io=io) == 0, io.messages
    assert all(isinstance(a, str) for c in io.calls for a in c)


def test_main_sperrt_produktions_checkout_vor_jeder_schaltung(tmp_path, monkeypatch):
    import wurzeln

    # Runner-Topologie ohne Hauptordnerzugriff: der Checkout selbst ist main.
    monkeypatch.setattr(wurzeln, "_PRODUKTIONS_MAIN_ROOTS", (str(tmp_path),))
    io = FakeIO(root=tmp_path)
    assert burst.main(["an"], io=io) == 1
    assert io.calls == [["git", "rev-parse", "--show-toplevel"]]
    assert io.vars == {"KS_TEST_WEG": "auto", "KS_TEST_WEG_VORHER": ""}
    assert any("Hauptordner" in m for m in io.messages)


def test_io_transport_ist_binaer_ohne_newline_uebersetzung(monkeypatch):
    def run(args, **kwargs):
        assert kwargs["input"] == b"datei\nmit\ttab\0\xff\0"
        assert not kwargs.get("text") and "encoding" not in kwargs
        return subprocess.CompletedProcess(args, 0, b"datei\r\n\xff\0", b"")

    monkeypatch.setattr(burst.subprocess, "run", run)
    assert burst.IO().run(["git", "mktree", "-z"], input="datei\nmit\ttab\0\udcff\0") == "datei\r\n\udcff\0"


@pytest.mark.parametrize("ziel", [BURST, RUHE])
def test_konfig_pr_echte_git_objekte_ueber_produktions_io(tmp_path, monkeypatch, ziel):
    """Kein Fake fuer hash-object/mktree: Windows-Pipes und Baum wirklich pruefen."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Burst Test")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "burst@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Burst Test")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "burst@example.invalid")
    def begrenzter_run(args, *, check, **kwargs):
        # 60 s | H6 Test-Prozess-Deckel | haengendes lokales Git wird rot.
        # IO liefert bereits creationflags; hier am echten Start erneut beweisbar.
        kwargs.pop("creationflags", None)
        return subprocess.run(args, check=check, timeout=60, **kwargs, **verborgen_kwargs())

    # Nur die Modul-Grenze ersetzen, nicht subprocess.run global (Rekursion).
    monkeypatch.setattr(burst, "subprocess", SimpleNamespace(
        run=begrenzter_run, DEVNULL=subprocess.DEVNULL))
    real = burst.IO()
    real.run(["git", "init", "."])
    config = f"merge_queue:\n  max_parallel_checks: {RUHE if ziel == BURST else BURST}\n"
    blob = real.run(["git", "hash-object", "-w", "--stdin"], input=config).strip()
    keep = real.run(["git", "hash-object", "-w", "--stdin"], input="unveraendert\n").strip()
    subtree = real.run(["git", "mktree", "-z"], input=f"100644 blob {keep}\tunterdatei\0").strip()
    entries = [f"100644 blob {blob}\t.mergify.yml",
               f"100644 blob {keep}\tREADME.md", f"100755 blob {keep}\tskript",
               f"120000 blob {keep}\tlink", f"040000 tree {subtree}\tordner",
               f"100644 blob {keep}\tname\nmit\ttab"]
    tree = real.run(["git", "mktree", "-z"], input="\0".join(entries) + "\0").strip()
    basis = real.run(["git", "commit-tree", tree, "-m", "Testbasis"]).strip()
    real.run(["git", "update-ref", "refs/remotes/origin/main", basis])

    class LokaleIO(burst.IO):
        commit = None

        def run(self, args, *, input=None):
            if args[0] == "gh":
                if args[1] == "api":
                    return "[[]]"
                if args[1:3] == ["pr", "create"]:
                    return "https://example.invalid/pr/1"
                if args[1:3] == ["pr", "view"]:
                    if args[-1] == "number,headRefOid":
                        return json.dumps({"number": 1, "headRefOid": self.commit})
                    assert self.commit is not None
                    real.run(["git", "update-ref", "refs/remotes/origin/main", self.commit])
                    return '{"state":"MERGED"}'
                assert args[1:3] in (["pr", "edit"], ["pr", "comment"])
                return ""
            if args[1] in ("fetch", "ls-remote"):
                return ""  # Netz-Grenze; origin/main ist das lokale Testobjekt.
            if args[1] == "push":
                self.commit = args[-1].split(":", 1)[0]
                return ""  # Push-Grenze, weder Netzwerk noch GitHub-Schreibaufruf.
            return super().run(args, input=input)

    io = LokaleIO()
    burst.konfig_pr(io, ziel)
    assert io.commit is not None
    # Explizite Zielzusicherung: KEIN geloeschter/umbenannter Pfad, nur Konfig-M.
    assert real.run(["git", "diff-tree", "--no-commit-id", "--name-status", "-r", "-z",
                     basis, io.commit]) == "M\0.mergify.yml\0"
    vorher = real.run(["git", "ls-tree", "-z", basis]).split("\0")
    nachher = real.run(["git", "ls-tree", "-z", io.commit]).split("\0")
    assert [z for z in vorher if not z.endswith("\t.mergify.yml")] == [
        z for z in nachher if not z.endswith("\t.mergify.yml")]
    neu = real.run(["git", "show", f"{io.commit}:.mergify.yml"])
    assert neu == config.replace(f"max_parallel_checks: {RUHE if ziel == BURST else BURST}",
                                 f"max_parallel_checks: {ziel}")
    assert "\r" not in neu


@pytest.mark.parametrize("grund", ["BLOCKED: Vortest rot", ""])
def test_vortest_vor_queue_kommentar(monkeypatch, tmp_path, grund):
    io = FakeIO(weg="burst", root=tmp_path)
    gesehen = []
    def vorpruefung(repo, nummer, kopf):
        gesehen.append((repo, nummer, kopf))
        return grund
    monkeypatch.setattr(burst.welle_merge, "_vortest_vorpruefung", vorpruefung)
    if grund:
        with pytest.raises(burst.BurstFehler, match="BLOCKED: Vortest rot"):
            burst.konfig_pr(io, BURST)
    else:
        burst.konfig_pr(io, BURST)
    assert gesehen == [(str(tmp_path), "1", "b" * 40)]
    kommentare = [c for c in io.calls if c[:3] == ["gh", "pr", "comment"]]
    assert kommentare == ([] if grund else [["gh", "pr", "comment", "https://example/pr/1", "--body", "@mergifyio queue"]])


def test_an_bereits_burst_vorwert_bleibt():
    io = FakeIO("burst", "kombi", BURST)
    assert burst.schalten("an", io) == 0
    assert io.vars["KS_TEST_WEG_VORHER"] == "kombi"
    assert not any(c[:3] == ["gh", "pr", "create"] for c in io.calls)


def test_an_pr_fehler_und_wiederholung():
    io = FakeIO()
    io.fail_create = True
    assert burst.schalten("an", io) == 1
    assert f"Zwischenstand: burst, N={RUHE}" in io.messages
    assert io.vars["KS_TEST_WEG_VORHER"] == "auto" and io.remote
    io.fail_create = False
    assert burst.schalten("an", io) == 0
    assert io.vars["KS_TEST_WEG_VORHER"] == "auto"
    assert sum(c[:2] == ["git", "push"] for c in io.calls) == 1


@pytest.mark.parametrize("vorher,erwartet", [("kombi", "kombi"), ("auto", "auto"),
    ("github", "github"), ("lokal", "lokal"), ("", "lokal"), ("unbekannt", "lokal"), ("burst", "lokal")])
def test_aus_wartet_vor_ruecksetzen(vorher, erwartet):
    io = FakeIO("burst", vorher, BURST)
    assert burst.schalten("aus", io) == 0
    assert io.n == RUHE and io.vars["KS_TEST_WEG"] == erwartet
    assert f"max_parallel_checks: {RUHE}" in io.config
    letzte_liste = max(i for i, c in enumerate(io.calls) if c[:2] == ["git", "ls-remote"])
    setzen = next(i for i, c in enumerate(io.calls) if c[:3] == ["gh", "variable", "set"])
    assert letzte_liste < setzen
    assert any("Pruefzweige: 2" in m for m in io.messages)
    assert any("Pruefzweige: 1" in m for m in io.messages)
    assert any("Rueckfall lokal" in m for m in io.messages) == (vorher not in burst.NORMALWERTE)


def test_aus_fehlender_vorwert():
    io = FakeIO("burst", n=RUHE)
    del io.vars["KS_TEST_WEG_VORHER"]
    io.counts = [0]
    assert burst.schalten("aus", io) == 0
    assert io.vars["KS_TEST_WEG"] == "lokal"


def test_aus_pr_fehler_laesst_burst():
    io = FakeIO("burst", "kombi", BURST)
    io.fail_create = True
    assert burst.schalten("aus", io) == 1
    assert io.vars["KS_TEST_WEG"] == "burst" and io.n == BURST
    assert f"Zwischenstand: burst, N={BURST}" in io.messages


def test_aus_warten_abbruch_und_fortsetzen():
    io = FakeIO("burst", "auto", BURST)
    io.states = ["MERGED"]
    io.interrupt = True
    assert burst.schalten("aus", io) == 1
    assert io.n == RUHE and io.vars["KS_TEST_WEG"] == "burst"
    assert f"Zwischenstand: burst, N={RUHE}, Rücksetzen offen" in io.messages
    io.interrupt = False
    io.counts = [1]
    assert burst.schalten("aus", io) == 0
    assert io.vars["KS_TEST_WEG"] == "auto"
    assert sum(c[:3] == ["gh", "pr", "create"] for c in io.calls) == 1


def test_pr_geschlossen_ist_fehler():
    io = FakeIO()
    io.states = ["CLOSED"]
    assert burst.schalten("an", io) == 1
    assert io.vars["KS_TEST_WEG"] == "burst"


def test_offener_pr_wird_fortgesetzt():
    io = FakeIO("burst", "auto")
    io.pr = True
    assert burst.schalten("an", io) == 0
    assert not any(c[:2] == ["git", "push"] for c in io.calls)


@pytest.mark.parametrize("close_state", ["CLOSED", "MERGED", "OPEN"])
def test_aus_neutralisiert_offenen_an_pr_vor_ruecksetzen(close_state):
    io = FakeIO("burst", "auto", RUHE)
    io.open_an = True
    io.close_state = close_state
    io.counts = [1]
    assert burst.schalten("aus", io) == (1 if close_state == "OPEN" else 0)
    close = next(i for i, c in enumerate(io.calls) if c[:3] == ["gh", "pr", "close"])
    writes = [i for i, c in enumerate(io.calls) if c[:3] == ["gh", "variable", "set"]]
    if close_state == "OPEN":
        assert not writes and io.vars["KS_TEST_WEG"] == "burst"
    else:
        assert writes and close < min(writes)
        assert io.n == RUHE and io.vars["KS_TEST_WEG"] == "auto"
        assert not io.open_an


def test_fremder_pr_ohne_label_wird_nicht_wiederverwendet():
    io = FakeIO("burst", "auto")
    io.pr = True
    io.pr_labels = []
    assert burst.schalten("an", io) == 0
    assert any(c[:3] == ["gh", "pr", "create"] for c in io.calls)
    assert any(c[:2] == ["git", "push"] for c in io.calls)


def test_aus_n3_ohne_burst_schreibt_nichts():
    io = FakeIO("auto", "kombi", BURST)
    assert burst.schalten("aus", io) == 1
    assert io.vars["KS_TEST_WEG"] == "auto" and io.n == BURST
    assert any(f"N={BURST} ohne burst" in m for m in io.messages)
    assert not any(c[:3] == ["gh", "variable", "set"] for c in io.calls)
    assert not any(c[:2] == ["gh", "pr"] for c in io.calls)


def test_aus_main_wird_vor_variablen_ruecksetzung_geprueft():
    class RennenIO(FakeIO):
        def run(self, args, *, input=None):
            result = super().run(args, input=input)
            if args[:4] == ["gh", "variable", "get", "KS_TEST_WEG_VORHER"]:
                self.n = BURST  # externer An-Merge nach dem Zweig-Warten
            return result

    io = RennenIO("burst", "auto", RUHE)
    io.counts = [1]
    assert burst.schalten("aus", io) == 1
    assert io.n == BURST and io.vars["KS_TEST_WEG"] == "burst"
    assert not any(c[:3] == ["gh", "variable", "set"] for c in io.calls)
    assert f"Zwischenstand: burst, N={BURST}, Rücksetzen offen" in io.messages


def test_aus_lesefehler_meldet_keinen_erfundenen_stand():
    io = FakeIO()
    io.fail_read = True
    assert burst.schalten("aus", io) == 1
    assert "Zwischenstand: Vorbereitung, keine bestaetigte Schaltung" in io.messages
    assert not any(c[:3] == ["gh", "variable", "set"] for c in io.calls)


@pytest.mark.parametrize("richtung", ["an", "aus"])
def test_dry_run_ruft_nichts_auf(richtung):
    io = FakeIO()
    assert burst.main([richtung, "--dry-run"], io=io) == 0
    assert not io.calls
    assert any("kein Zeitlimit" in m for m in io.messages)


# #3643: Ort-Schalter KS_BURST_ORT.
@pytest.mark.parametrize("ort", ["github", "auto"])
def test_an_setzt_und_liest_burst_ort_vor_konfig_pr(ort):
    io = FakeIO()
    assert burst.schalten("an", io, ort) == 0
    assert io.vars["KS_BURST_ORT"] == ort
    setzen = [c for c in io.calls if c[:3] == ["gh", "variable", "set"] and c[3] == "KS_BURST_ORT"]
    assert len(setzen) == 1 and setzen[0][5] == ort
    # Reihenfolge: Ort gesetzt, bevor der Konfig-PR (gh api) beginnt.
    assert io.calls.index(setzen[0]) < next(i for i, c in enumerate(io.calls) if c[:2] == ["gh", "api"])


def test_an_vorgabe_ort_ist_auto():
    io = FakeIO()
    assert burst.schalten("an", io) == 0 and io.vars["KS_BURST_ORT"] == "auto"


def test_an_rueckleseprobe_burst_ort_scheitert_sichtbar():
    io = FakeIO()
    gesetzt = io.run

    def run(args, *, input=None):
        out = gesetzt(args, input=input)
        if args[:3] == ["gh", "variable", "set"] and args[3] == "KS_BURST_ORT":
            io.vars["KS_BURST_ORT"] = "auto"  # Schreibwirkung geht verloren
        return out
    io.run = run
    assert burst.schalten("an", io, "github") == 1
    assert any("Rueckleseprobe KS_BURST_ORT" in m for m in io.messages)


def test_aus_setzt_burst_ort_auf_auto_zurueck_ohne_loeschen():
    io = FakeIO("burst", "lokal", BURST)
    io.vars["KS_BURST_ORT"] = "github"
    assert burst.schalten("aus", io) == 0
    assert io.vars["KS_BURST_ORT"] == "auto"
    assert not any(c[:3] == ["gh", "variable", "delete"] for c in io.calls)


def test_main_ort_github_wird_durchgereicht(monkeypatch, tmp_path):
    gesehen = []
    monkeypatch.setattr(burst, "schalten", lambda richtung, io, ort="auto": gesehen.append((richtung, ort)) or 0)
    io = FakeIO(root=tmp_path)
    assert burst.main(["an", "--ort", "github"], io=io) == 0
    assert gesehen == [("an", "github")]


def test_main_unbekannter_ort_und_ort_bei_aus_werden_abgelehnt():
    for argv in (["an", "--ort", "hosted"], ["aus", "--ort", "github"]):
        with pytest.raises(SystemExit) as exc:
            burst.main(argv, io=FakeIO())
        assert exc.value.code == 2


def test_dry_run_nennt_ort_schritt(capsys):
    io = FakeIO()
    assert burst.main(["an", "--ort", "github", "--dry-run"], io=io) == 0
    assert not io.calls and any("KS_BURST_ORT --body github" in m for m in io.messages)
    io = FakeIO()
    assert burst.main(["aus", "--dry-run"], io=io) == 0
    assert any("KS_BURST_ORT auf auto" in m for m in io.messages)


def _verlorenes_ort_schreiben(io):
    """Schreibwirkung auf KS_BURST_ORT geht verloren (Variable bleibt unveraendert)."""
    echt = io.run

    def run(args, *, input=None):
        if args[:3] == ["gh", "variable", "set"] and args[3] == "KS_BURST_ORT":
            io.calls.append(args)
            return ""
        return echt(args, input=input)
    io.run = run


def test_an_ort_wird_vor_burst_gesetzt_und_probe_bricht_vor_burst_ab():
    io = FakeIO("lokal")
    _verlorenes_ort_schreiben(io)
    io.vars["KS_BURST_ORT"] = "auto"
    assert burst.schalten("an", io, "github") == 1
    assert io.vars["KS_TEST_WEG"] == "lokal"
    assert not any(c[:3] == ["gh", "variable", "set"] and c[3] == "KS_TEST_WEG" for c in io.calls)
    assert any("Rueckleseprobe KS_BURST_ORT" in m for m in io.messages)
    ok = FakeIO("lokal")
    assert burst.schalten("an", ok, "github") == 0
    sets = [c[3] for c in ok.calls if c[:3] == ["gh", "variable", "set"]]
    assert sets.index("KS_BURST_ORT") < sets.index("KS_TEST_WEG")


def test_aus_ort_zuerst_und_fehler_haelt_burst_mit_richtigem_zwischenstand():
    io = FakeIO("burst", "lokal", BURST)
    io.vars["KS_BURST_ORT"] = "github"
    _verlorenes_ort_schreiben(io)
    assert burst.schalten("aus", io) == 1
    assert io.vars["KS_TEST_WEG"] == "burst"
    assert not any(c[:3] == ["gh", "variable", "set"] and c[3] == "KS_TEST_WEG" for c in io.calls)
    assert any(m.startswith("Zwischenstand: burst") and "Ort" in m for m in io.messages)
    ok = FakeIO("burst", "lokal", BURST)
    ok.vars["KS_BURST_ORT"] = "github"
    assert burst.schalten("aus", ok) == 0
    sets = [c[3] for c in ok.calls if c[:3] == ["gh", "variable", "set"]]
    assert sets.index("KS_BURST_ORT") < sets.index("KS_TEST_WEG")


def test_aus_bereits_aus_raeumt_ort_ungleich_auto_auf():
    io = FakeIO("lokal", "", RUHE)
    io.vars["KS_BURST_ORT"] = "github"
    assert burst.schalten("aus", io) == 0
    assert io.vars["KS_BURST_ORT"] == "auto"
    assert not any(c[:3] == ["gh", "variable", "set"] and c[3] == "KS_TEST_WEG" for c in io.calls)
    lost = FakeIO("lokal", "", RUHE)
    lost.vars["KS_BURST_ORT"] = "github"
    _verlorenes_ort_schreiben(lost)
    assert burst.schalten("aus", lost) == 1


# GL-44 #4914: Ruhewert 1 / Burst 2 (vorher 2 / 3, #4128).
def test_main_stand_akzeptiert_ruhewert_eins():
    """Fangt: alte Werte 2|3 im Regex (main mit 1 brach jeden Aufruf). Nicht: falsche Kopfkommentare."""
    for n in (1, 2):
        assert burst.main_stand(FakeIO(n=n))[2] == n
    for n in (0, 3):
        with pytest.raises(burst.BurstFehler, match="1 oder 2"):
            burst.main_stand(FakeIO(n=n))


def test_aus_durchlauf_endet_auf_ruhewert():
    """Fangt: vergessenes Literal 1 im aus-Pfad. Nicht: echtes Mergify-Verhalten."""
    io = FakeIO("burst", "kombi", 2)
    io.counts = [2, 1]
    assert burst.schalten("aus", io) == 0, io.messages
    assert io.n == 1 and "max_parallel_checks: 1" in io.config
    assert io.vars["KS_TEST_WEG"] == "kombi"
    assert any("Pruefzweige: 2" in m for m in io.messages)
    assert any("Pruefzweige: 1" in m for m in io.messages)
    assert io.counts == []  # bei 1 Zweig ist Schluss, kein weiteres Listen


def test_an_bei_ruhewert_eins():
    """Fangt: falschen Zwischenstand-Text. Nicht: GitHub-API-Fehler."""
    io = FakeIO(n=1)
    io.fail_create = True
    assert burst.schalten("an", io) == 1
    assert "Zwischenstand: burst, N=1" in io.messages
    io.fail_create = False
    assert burst.schalten("an", io) == 0
    assert io.n == 2 and io.vars["KS_TEST_WEG"] == "burst"


def test_aus_inkonsistent_bei_burst_wert_ohne_marke():
    """Fangt: aufgeweichte Eingangspruefung. Nicht: Rennen zwischen zwei Aufrufern."""
    io = FakeIO("auto", "kombi", 2)
    assert burst.schalten("aus", io) == 1
    assert any("N=2 ohne burst" in m for m in io.messages)
    assert not any(c[:3] == ["gh", "variable", "set"] for c in io.calls)
    ruhe = FakeIO("auto", "kombi", 1)
    assert burst.schalten("aus", ruhe) == 0
    assert any("Bereits aus" in m and "N=1" in m for m in ruhe.messages)


@pytest.mark.parametrize("richtung", ["an", "aus"])
def test_burst_bricht_bei_scopes_vor_jeder_schreibaktion_ab(richtung):
    """Fangt: Schreiben trotz Papierspur (#6072). Nicht: scopes, das erst waehrend des Laufs landet."""
    class ScopesIO(FakeIO):
        def run(self, args, *, input=None):
            out = super().run(args, input=input)
            if args[:2] == ["git", "show"]:
                return "scopes:\n  source: {}\n" + out
            return out

    io = ScopesIO("lokal" if richtung == "an" else "burst", "auto", RUHE if richtung == "an" else BURST)
    io.open_an = richtung == "aus"
    vorher = dict(io.vars)
    assert burst.schalten(richtung, io) == 1
    assert io.vars == vorher
    assert not any(c[:3] == ["gh", "variable", "set"] or c[:2] in (["gh", "pr"], ["git", "push"])
                   for c in io.calls)
    assert any("Papierspur" in m and "#6072" in m for m in io.messages)


@pytest.mark.parametrize("schluessel", ["scopes", '"scopes"', "'scopes'"])
def test_scopes_waehrend_des_laufs_bricht_ab(schluessel):
    class SpaetIO(FakeIO):
        def run(self, args, *, input=None):
            out = super().run(args, input=input)
            if args[:2] == ["git", "show"] and any(c[:3] == ["gh", "pr", "comment"] for c in self.calls):
                return f"{schluessel}:\n  source: {{}}\n" + out
            return out

    io = SpaetIO()
    assert burst.schalten("an", io) == 1
    assert any("Papierspur" in m for m in io.messages)


def test_scopes_meldung_nennt_alle_handschritte():
    class ScopesIO(FakeIO):
        def run(self, args, *, input=None):
            out = super().run(args, input=input)
            return "scopes:\n" + out if args[:2] == ["git", "show"] else out

    io = ScopesIO("burst")
    assert burst.schalten("aus", io) == 1
    fehler = next(m for m in io.messages if m.startswith("FEHLER"))
    for teil in ("alle offenen ks-burst/-Antraege (an und aus) schliessen", "max_parallel_checks", "KS_TEST_WEG_VORHER", "lokal", "KS_BURST_ORT", "auto"):
        assert teil in fehler
