"""S1a-2 (SYS-SICHTBARKEIT-01): Kennung fuer die Mitschrift, OHNE Absturz-Merker.

Kern der Etappe: die drei Aufrufer, die bisher gar keine Kennung durchreichten
(`gegencheck.py`, `panel_plan_dispatch.py`, `abnahme_router_matrix.py`), tun es
jetzt.

W-ABBAU-3 E5: der Absturz-Merker in der früheren Sperrtafel-Datei ist gestrichen, damit
auch der Begleit-Schalter `--kein-run-marker`. Die Tests sichern jetzt: die
Kennung reist mit, der Schalter reist NICHT mehr mit (der Adapter kennt ihn
nicht mehr und wiese ihn mit Exit 2 ab), und `cmd_run` startet keinen
Sperrtafel-Subprozess.

Alle Tests kommen ohne echten Modell-Lauf aus (Attrappen statt Subprozess).
"""
import argparse
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import abnahme_router_matrix  # noqa: E402
import cli_adapter  # noqa: E402
import gegencheck  # noqa: E402
import wurzeln  # noqa: E402

TICKET_ORDNER = wurzeln.DEFAULT_MAIN_ROOT.replace("\\", "/").rstrip("/") + ".worktrees/9002"


# --------------------------------------------------------------------------- #
# 1 · Der Schalter selbst — cli_adapter
# --------------------------------------------------------------------------- #

class TestAdapterSchalter(unittest.TestCase):
    """W-ABBAU-3 E5: kein Absturz-Merker mehr — die Kennung bleibt reine Mitschrift."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.prompt = Path(self._tmp.name) / "p.md"
        self.prompt.write_text("hi", encoding="utf-8")

    def _args(self, **extra):
        basis = dict(cmd="run", cli="claude", model="m",
                     prompt_file=str(self.prompt),
                     timeout=0, effort=None, rolle=None, welle_id=None,
                     set_id=None, main_root=None, puls_datei=None)
        basis.update(extra)
        return argparse.Namespace(**basis)

    def test_kennung_steht_in_der_mitschrift(self):
        """Das eigentliche Ziel: die Kennung erreicht die Mitschrift."""
        felder = cli_adapter._trace_felder(
            self._args(welle_id="W-X", set_id="ticket-9001"))
        self.assertEqual(felder["set_id"], "ticket-9001")
        self.assertEqual(felder["welle_id"], "W-X")

    def test_merker_helfer_ist_gestrichen(self):
        self.assertFalse(hasattr(cli_adapter, "_run_marker"))
        self.assertFalse(hasattr(cli_adapter, "_WELLE_LOCKS"))

    def test_kein_run_marker_ist_nicht_mehr_angemeldet(self):
        """Ein Alt-Aufrufer mit dem Schalter endet laut (argparse, Exit 2)."""
        with mock.patch.object(cli_adapter, "_mit_trace",
                               lambda fn, args: args), \
             mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as cm:
                cli_adapter.main(["run", "--cli", "claude", "--model", "m",
                                  "--prompt-file", "p.md",
                                  "--kein-run-marker"])
        self.assertEqual(cm.exception.code, 2)


# --------------------------------------------------------------------------- #
# 2 · Die drei Aufrufer — was steht wirklich im argv?
# --------------------------------------------------------------------------- #

class _ArgvFang:
    """Faengt das argv des Adapter-Aufrufs ab, ohne einen Prozess zu starten."""

    def __init__(self):
        self.argv = None

    def als_warte_beobachtet(self, argv, puls_datei, **kw):
        self.argv = list(argv)
        return (0, "{}", "")

    def als_run(self, argv, timeout=None, **kw):
        self.argv = list(argv)

        class _CP:
            returncode = 0
            stdout = '{"raw_output": "x"}'
            stderr = ""
        return _CP()


class TestGegencheckReichtDurch(unittest.TestCase):

    def _argv(self, **kw):
        fang = _ArgvFang()
        with mock.patch.object(gegencheck.adapter_puls, "warte_beobachtet",
                               fang.als_warte_beobachtet):
            gegencheck.run_adapter("claude", "m", "p.md", 0, **kw)
        return fang.argv

    def test_ohne_kennung_unveraendert(self):
        argv = self._argv()
        self.assertNotIn("--set-id", argv)
        self.assertNotIn("--kein-run-marker", argv)

    def test_mit_kennung_ohne_marker_schalter(self):
        argv = self._argv(set_id="ticket-9001", welle_id="W-X")
        self.assertIn("--set-id", argv)
        self.assertEqual(argv[argv.index("--set-id") + 1], "ticket-9001")
        self.assertEqual(argv[argv.index("--welle-id") + 1], "W-X")
        self.assertNotIn("--kein-run-marker", argv)

    def test_halbe_kennung_reist_gar_nicht(self):
        """Seit 6c49c0a39 reist jede vorhandene Angabe einzeln mit; seit
        W-ABBAU-3 E5 ohne `--kein-run-marker`."""
        for kw in ({"set_id": "ticket-9001"}, {"welle_id": "W-X"}):
            with self.subTest(**kw):
                argv = self._argv(**kw)
                for feld, flag in (("set_id", "--set-id"),
                                   ("welle_id", "--welle-id")):
                    with self.subTest(feld=feld):
                        if feld in kw:
                            self.assertEqual(argv[argv.index(flag) + 1], kw[feld])
                        else:
                            self.assertNotIn(flag, argv)
                self.assertNotIn("--kein-run-marker", argv)

    def test_parser_kennt_beide_schalter(self):
        gefangen = {}
        with mock.patch.object(gegencheck, "cmd_check",
                               lambda args: gefangen.update(vars(args)) or 0):
            gegencheck.main(["--native", "claude", "--prompt-file", "p.md",
                             "--pruef-art", "plan",
                             "--set-id", "ticket-9001", "--welle-id", "W-X"])
        self.assertEqual(gefangen["set_id"], "ticket-9001")
        self.assertEqual(gefangen["welle_id"], "W-X")


class TestAbnahmeReichtDurch(unittest.TestCase):

    def _argv(self, **kw):
        fang = _ArgvFang()
        with mock.patch.object(abnahme_router_matrix, "_run", fang.als_run):
            abnahme_router_matrix.ask("claude", "claude-haiku-5-5", "frage", 0, **kw)
        return fang.argv

    def test_ohne_kennung_unveraendert(self):
        argv = self._argv()
        self.assertNotIn("--set-id", argv)
        self.assertNotIn("--kein-run-marker", argv)

    def test_mit_kennung_ohne_marker_schalter(self):
        argv = self._argv(set_id="ticket-9001", welle_id="W-X")
        self.assertNotIn("--kein-run-marker", argv)
        self.assertEqual(argv[argv.index("--welle-id") + 1], "W-X")

    def test_parser_kennt_beide_schalter(self):
        with mock.patch.object(sys, "argv",
                               ["abnahme_router_matrix", "--only", "gibtsnicht",
                                "--set-id", "ticket-9001", "--welle-id", "W-X"]):
            rc = abnahme_router_matrix.main()
        self.assertEqual(rc, 1)   # --only trifft nichts: Parser lief durch


# --------------------------------------------------------------------------- #
# 3 · Die ehrliche Grenze — sie muss im Code STEHEN, nicht nur im Doc
# --------------------------------------------------------------------------- #

class TestGrenzen(unittest.TestCase):

    def test_teil_b_grenze_ist_dokumentiert_und_nennt_den_ECHTEN_grund(self):
        """Teil B laeuft ueber build.py und bleibt bewusst ohne Kennung.

        Kein Verhaltens-Test, sondern ein Riegel gegen die stille
        'Vervollstaendigung'. Seit W-ABBAU-3 E5 ist der fruehere Grund
        (Absturz-Merker) gestrichen; der Kommentar muss das sagen und die
        Folge (`unbekannt`) weiter sichtbar nennen.
        """
        quelle = (Path(abnahme_router_matrix.__file__)).read_text(encoding="utf-8")
        self.assertIn("GRENZE (S1a-2", quelle)
        block = quelle.split("GRENZE (S1a-2", 1)[1][:800]
        self.assertIn("build.py", block)
        self.assertIn("unbekannt", block)
        self.assertIn("W-ABBAU-3 E5", block)


# --------------------------------------------------------------------------- #
# 4 · F2a (W-LANGSTACK-SETID-AUTO): Set-Kennung automatisch aus dem Worktree
# --------------------------------------------------------------------------- #

class TestGegencheckAutoSetId(unittest.TestCase):
    """gegencheck.main leitet die Kennung aus dem Arbeitsverzeichnis ab
    (`ticket-<nr>` aus dem Ticket-Ordner; W-ABBAU-11, wie `_auto_welle_id`)."""

    def _gefangene_args(self, argv, getcwd_pfad):
        gefangen = {}
        with mock.patch.object(gegencheck.os, "getcwd",
                               lambda: getcwd_pfad), \
             mock.patch.object(gegencheck, "cmd_check",
                               lambda args: gefangen.update(vars(args)) or 0):
            gegencheck.main(argv)
        return gefangen

    def _basis_argv(self, *extra):
        return ["--native", "claude", "--prompt-file", "p.md",
                "--pruef-art", "plan", *extra]

    def test_auto_ableitung_aus_ticket_ordner(self):
        gefangen = self._gefangene_args(self._basis_argv(), TICKET_ORDNER)
        self.assertEqual(gefangen["set_id"], "ticket-9002")

    def test_explizit_gewinnt(self):
        gefangen = self._gefangene_args(
            self._basis_argv("--set-id", "ticket-9002"), "X:/01_Agent_andere")
        self.assertEqual(gefangen["set_id"], "ticket-9002")

    def test_hauptordner_bleibt_leer_kein_absturz(self):
        gefangen = self._gefangene_args(self._basis_argv(), "X:/01_Agent")
        self.assertIsNone(gefangen["set_id"])

    def test_unbekannter_pfad_bleibt_leer(self):
        gefangen = self._gefangene_args(self._basis_argv(), "/tmp/irgendwo")
        self.assertIsNone(gefangen["set_id"])


class TestCliAdapterAutoSetId(unittest.TestCase):
    """cli_adapter.main leitet die Kennung aus dem Arbeitsverzeichnis ab
    (`ticket-<nr>` aus dem Ticket-Ordner; W-ABBAU-11, wie `_auto_welle_id`)."""

    def _gefangene_args(self, argv, getcwd_pfad):
        with mock.patch.object(cli_adapter.os, "getcwd",
                               lambda: getcwd_pfad), \
             mock.patch.object(cli_adapter, "_mit_trace",
                               lambda fn, args: args):
            return cli_adapter.main(argv)

    def _basis_argv(self, *extra):
        return ["run", "--cli", "claude", "--model", "m",
                "--prompt-file", "p.md", *extra]

    def test_auto_ableitung_aus_ticket_ordner(self):
        args = self._gefangene_args(self._basis_argv(), TICKET_ORDNER)
        self.assertEqual(args.set_id, "ticket-9002")

    def test_explizit_gewinnt(self):
        args = self._gefangene_args(
            self._basis_argv("--set-id", "ticket-9003"), "X:/01_Agent_andere")
        self.assertEqual(args.set_id, "ticket-9003")

    def test_hauptordner_bleibt_leer_kein_absturz(self):
        args = self._gefangene_args(self._basis_argv(), "X:/01_Agent")
        self.assertIsNone(args.set_id)

    def test_unbekannter_pfad_bleibt_leer(self):
        args = self._gefangene_args(self._basis_argv(), "/tmp/irgendwo")
        self.assertIsNone(args.set_id)


class TestAutoSetIdMerkerInvariante(unittest.TestCase):
    """Die Kern-Invariante seit W-ABBAU-3 E5: cmd_run beruehrt die frühere Sperrtafel-Datei
    NIE — auch nicht mit voller Kennung. Gemessen am Subprozess-Weg
    (`lastsicht.run`), ueber den frueher der Sperrtafel-Aufruf zum Lauf-Merker lief."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.prompt = Path(self._tmp.name) / "p.md"
        self.prompt.write_text("hi", encoding="utf-8")

    def _sperrtafel_aufrufe(self, **extra):
        basis = dict(cmd="run", cli="claude", model="claude-haiku-5-5", lauf_rolle="helfer",
                     prompt_file=str(self.prompt), timeout=0, effort=None,
                     rolle=None, welle_id=None, set_id=None, main_root=None,
                     puls_datei=None)
        basis.update(extra)
        args = argparse.Namespace(**basis)
        aufrufe = []
        starts = []
        echtes_run = cli_adapter.lastsicht.run

        def _fang_run(fabrik, argv, *a, **kw):
            if any("welle" + "_locks" in str(teil) for teil in argv):
                aufrufe.append(list(argv))
            return echtes_run(fabrik, argv, *a, **kw)

        def _fake_spawn(argv, prompt_text, timeout, **kw):
            starts.append(argv)
            self.assertNotIn("on_start", kw)
            return ("{}", "", 0)

        # Dateigrenze: unabhaengig von KS_-Variablen und Papier-Worktrees des Rechners.
        wurzel = self._tmp.name
        w = wurzeln.Wurzeln(wurzel, wurzel, wurzel, wurzel,
                           {n: wurzeln.QUELLE_PARAMETER for n in wurzeln.WURZEL_NAMEN}, (), wurzel)
        with mock.patch.object(cli_adapter.wurzeln, "aufloesen", lambda *a, **k: w), \
             mock.patch.object(cli_adapter, "_spawn", _fake_spawn), \
             mock.patch.object(cli_adapter, "_resolve_bin", lambda cli: "bin"), \
             mock.patch.object(cli_adapter.lastsicht, "run", _fang_run):
            self.assertEqual(cli_adapter.cmd_run(args), cli_adapter.EX_OK)
            self.assertEqual(len(starts), 1, "Sperrtafel-Zusage erreicht den Start")
        return aufrufe

    def test_auto_set_id_ohne_welle_id_armiert_nicht(self):
        self.assertEqual(self._sperrtafel_aufrufe(set_id="ticket-9001"), [])

    def test_beide_gesetzt_beruehrt_sperrtafel_nicht(self):
        self.assertEqual(
            self._sperrtafel_aufrufe(set_id="ticket-9001", welle_id="W-X"), [])


if __name__ == "__main__":
    unittest.main()

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
