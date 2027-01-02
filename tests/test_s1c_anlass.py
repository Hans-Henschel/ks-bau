"""S1c (SYS-SICHTBARKEIT-01): das Feld `anlass` — WOFUER ein Lauf gefahren wurde.

Kern der Etappe: die Mitschrift sagt seit S1a WER (Set, Welle) und WOMIT
(Werkzeug, Modell) — aber nicht WOFUER. Bau-Lauf, Pflicht-Pruefung,
Panel-Wettbewerb, Abnahme-Lauf und Rauch-Test sahen identisch aus. Damit liess
sich der Verbrauch nicht aufteilen und folglich auch nicht gezielt drosseln.

WAS DIESE SUITE ABSICHERT — und was ausdruecklich NICHT:

  Mittel 1 (hier): je Aufrufer ein Test, dass `--anlass <wert>` wirklich im
  argv steht. Faengt das Entfernen einer Zeile und einen vertippten Wert.

  Mittel 2 (NICHT hier, per Entwurf): ein VERGESSENER, neuer Aufrufer. Zwei
  Anlaeufe, das statisch zu garantieren, sind in den Plan-Gegencheck-Runden 1
  und 2 gefallen — ein Grep ueber "cli_adapter.py + run" auf einer Zeile findet
  `build.py` und `gegencheck.py` GAR NICHT (Pfadkonstante bei :108, Start erst
  bei :253), und ein AST-Inventar ueber Modul-Konstanten findet umgekehrt
  `panel_plan_dispatch.py`/`abnahme_router_matrix.py` nicht (inline gebauter
  Pfad). Der Melder ist deshalb das Feld selbst: ein vergessener Aufrufer
  erscheint im Konto als `anlass=unbekannt`. Diese Suite gibt darueber KEINE
  Zusicherung — das ist Absicht, nicht Luecke.

  `gegencheck.py` (Wert `pruefung`) fehlte in der S1c-Welle, weil die Datei
  ein anderes Set in `W-ADAPTER-ESK-W5` geclaimt hielt — fremde Claims werden nicht
  ueberschrieben. Der Test stand hier als uebersprungener Platzhalter, damit
  die Luecke sichtbar blieb. **Nachgezogen am 2026-08-10** (W-S1C-NACHZUG),
  nachdem der fremde Claim fiel; der Platzhalter ist entsperrt. Damit sind
  alle fuenf Aufrufer erfasst.

Alle Tests kommen ohne echten Modell-Lauf aus (Attrappen statt Subprozess).
"""
import argparse
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="zwei Exit-2-Faelle starten cli_adapter.py als echten Kindprozess, weil argparse-Abweisung und Exit-Code der Kommandozeile Pruefgegenstand sind",
    zustaendig="SYS-SICHTBARKEIT-01",
)

_WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_WURZEL / "scripts"))

import abnahme_router_matrix  # noqa: E402
import adapter_smoke  # noqa: E402
import build as build_mod  # noqa: E402
import cli_adapter  # noqa: E402
import gegencheck  # noqa: E402


class _Abbruch(BaseException):
    """Eigene Ausnahme-Art, um den Aufrufer direkt nach dem argv-Bau zu stoppen.

    ERBT VON `BaseException`, nicht von `Exception` — mit Absicht: `dispatch_one`
    und `_step_cli_run` fangen beide `except Exception` ab und wuerden die
    Attrappe verschlucken. Der Test saehe dann so aus, als sei der Aufruf nie
    passiert. `BaseException` geht durch beide Klammern hindurch.

    BEWUSST keine breite `except Exception`-Klammer in den Tests darunter: eine
    solche Klammer verschluckt auch einen Tippfehler im Funktionsnamen, und der
    Test meldet dann `None != 'panel'` statt `AttributeError`. Genau das ist in
    der ersten Fassung dieser Suite passiert — die Attrappe lief nie, und der
    Fehler sah aus wie ein Bau-Fehler. Hier bricht die Ausnahme LAUT.
    """


def _argv_paar(argv, schalter):
    """Den Wert direkt hinter `schalter` zurueckgeben, sonst None.

    Bewusst positionsbasiert AUF DEM PAAR (nicht auf einem festen Index): so
    faellt der Test nicht um, wenn ein Aufrufer die Reihenfolge seiner
    Argumente aendert — geprueft wird die Nachbarschaft, nicht die Stelle.
    """
    for i, teil in enumerate(argv):
        if teil == schalter and i + 1 < len(argv):
            return argv[i + 1]
    return None


# --------------------------------------------------------------------------- #
# 1 · Das Feld im Adapter
# --------------------------------------------------------------------------- #

class TestFeldliste(unittest.TestCase):
    """`anlass` reist mit — und faellt sichtbar auf `unbekannt`, nie weg."""

    def _args(self, **extra):
        basis = dict(cli="claude", model="m", set_id=None, welle_id=None,
                     rolle=None, effort=None, anlass=None)
        basis.update(extra)
        return argparse.Namespace(**basis)

    def test_wert_reist_mit(self):
        felder = cli_adapter._trace_felder(self._args(anlass="pruefung"))
        self.assertEqual(felder["anlass"], "pruefung")

    def test_ohne_wert_steht_unbekannt_statt_zu_fehlen(self):
        """Die Kernzusicherung von Mittel 2: die Luecke ist SICHTBAR."""
        felder = cli_adapter._trace_felder(self._args())
        self.assertEqual(felder["anlass"], cli_adapter.TRACE_UNBEKANNT)

    def test_feld_existiert_auch_wenn_das_attribut_fehlt(self):
        """Aeltere Aufrufer bauen ihr Namespace-Objekt ohne `anlass`."""
        knapp = argparse.Namespace(cli="claude", model="m")
        self.assertEqual(cli_adapter._trace_felder(knapp)["anlass"],
                         cli_adapter.TRACE_UNBEKANNT)

    def test_alle_werte_sind_zeichenketten(self):
        """Serialisierungs-Zusicherung aus M4 gilt auch fuer das neue Feld."""
        for wert in (None, "bau"):
            felder = cli_adapter._trace_felder(self._args(anlass=wert))
            for k, v in felder.items():
                self.assertIsInstance(v, str, msg=k)

    def test_die_sechs_alten_felder_sind_unveraendert(self):
        """S1c/E1 fuegen hinzu: konto/kostenart bewusst als Zusatzfelder."""
        felder = cli_adapter._trace_felder(
            self._args(set_id="ticket-9001", welle_id="W-X", rolle="r",
                       effort="high", anlass="bau"))
        self.assertEqual(
            set(felder),
            {"cli", "model", "set_id", "welle_id", "rolle", "effort", "anlass",
             "pruef_art", "konto", "kostenart"})


# --------------------------------------------------------------------------- #
# 2 · Die geschlossene Wertemenge
# --------------------------------------------------------------------------- #

class TestGeschlosseneMenge(unittest.TestCase):
    """Ein Fremdwert prallt ab — er faellt nicht still durch.

    Warum das ein eigener Block ist: Bau-Fehlerbild 2 ("Der positionsblinde
    Leser") hat zweimal belegt, dass ein unbekannter Zustandswert stillschweigend
    durchrutscht. Genau diese Familie wird hier zugenagelt.
    """

    def test_die_fuenf_werte_stehen_fest(self):
        self.assertEqual(cli_adapter.TRACE_ANLAESSE,
                         ("bau", "pruefung", "panel", "abnahme", "smoke", "sitzung"))

    def test_unbekannt_ist_KEIN_erlaubter_schalterwert(self):
        """Der Platzhalter entsteht durch WEGLASSEN, nicht durch Angabe —
        sonst koennte ein Aufrufer seine eigene Herkunft verschleiern."""
        self.assertNotIn(cli_adapter.TRACE_UNBEKANNT, cli_adapter.TRACE_ANLAESSE)

    def _lauf(self, *extra):
        """Echter Programmstart (Huelle): nur fuer die zwei Exit-2-Tests."""
        prompt = Path(self._tmp.name) / "p.md"
        prompt.write_text("hi", encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(_WURZEL / "scripts" / "cli_adapter.py"), "run",
             "--cli", "claude", "--model", "m",
             "--prompt-file", str(prompt)] + list(extra),
            capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_fremdwert_endet_mit_exit_2(self):
        """fail-closed, gleiche Haltung wie `--rolle`."""
        p = self._lauf("--anlass", "quatsch")
        self.assertEqual(p.returncode, 2, msg=p.stderr[-800:])

    def test_die_meldung_nennt_den_wert(self):
        """Ein Abbruch ohne Nennung des Werts waere fuer den Aufrufer wertlos."""
        p = self._lauf("--anlass", "quatsch")
        self.assertIn("quatsch", p.stderr)

    def _parse_im_prozess(self, wert):
        """Laesst `cli_adapter.main` bis NACH `parse_args` laufen (im Prozess).

        Die Eingabe-Pruefung ist das `choices=` des Parsers in `main`; sie wird
        hier ohne Kindprozess und ohne Modell-Lauf angesprungen. Die Attrappe
        faengt das Namespace-Objekt nach dem ECHTEN `parse_args` ab und bricht
        dann ab (BaseException, damit nichts dahinter anlaeuft). Ein
        abgewiesener Wert endet als `SystemExit(2)` des Parsers und wird als
        Rueckgabe `("abgewiesen", code)` gemeldet.
        """
        prompt = Path(self._tmp.name) / "p.md"
        prompt.write_text("hi", encoding="utf-8")
        echtes_parse = argparse.ArgumentParser.parse_args
        gefangen = {}

        def _parse(selbst, *a, **k):
            ns = echtes_parse(selbst, *a, **k)
            gefangen["ns"] = ns
            raise _Abbruch()

        argv = ["run", "--cli", "claude", "--model", "m",
                "--prompt-file", str(prompt), "--anlass", wert]
        with mock.patch.object(argparse.ArgumentParser, "parse_args", _parse):
            try:
                cli_adapter.main(argv)
            except _Abbruch:
                return ("angenommen", gefangen["ns"])
            except SystemExit as ende:
                return ("abgewiesen", ende.code)
        raise AssertionError("main kam ohne parse_args zurueck")

    def test_jeder_erlaubte_wert_kommt_durch_den_parser(self):
        """Gegenprobe: das Tor darf nicht ALLES abweisen (totes Gruen).

        Im Prozess, ohne Claude-Start: geprueft wird die Eingabe-Pruefung des
        Parsers, nicht ein Modell-Lauf.
        """
        for wert in cli_adapter.TRACE_ANLAESSE:
            art, ergebnis = self._parse_im_prozess(wert)
            if wert == "sitzung":
                # W-MW-1a: geschlossener interner Wert, kein CLI-Auftrag.
                self.assertEqual((art, ergebnis), ("abgewiesen", 2))
                continue
            self.assertEqual(
                art, "angenommen",
                msg="Wert %r wurde als Aufruf-Fehler abgewiesen (Exit %r)"
                    % (wert, ergebnis))
            self.assertEqual(ergebnis.anlass, wert)

    def test_fremdwert_prallt_im_prozess_ab(self):
        """Gegenstueck im Prozess: die Attrappe unterscheidet Annahme/Abweisung."""
        art, code = self._parse_im_prozess("quatsch")
        self.assertEqual((art, code), ("abgewiesen", 2))


# --------------------------------------------------------------------------- #
# 3 · Die Aufrufer — je einer, je ein Wert (Mittel 1)
# --------------------------------------------------------------------------- #

class TestAufrufer(unittest.TestCase):
    """Jeder Aufrufer setzt SEINEN Wert und setzt ihn WIRKLICH."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.datei = Path(self._tmp.name) / "eingabe.md"
        self.datei.write_text("hi", encoding="utf-8")

    # -- build.py ---------------------------------------------------------- #

    def _build_argv(self, **kw):
        gefangen = {}

        def _fake(argv, *a, **k):
            gefangen["argv"] = argv
            raise SystemExit(0)          # nach dem argv-Bau reicht uns das

        with mock.patch.object(build_mod.adapter_puls, "warte_beobachtet", _fake):
            try:
                build_mod.run_adapter(
                    cli="claude", model="m", prompt_file=self.datei,
                    timeout=1, **kw)
            except SystemExit:
                pass
        return gefangen.get("argv", [])

    def test_build_setzt_bau(self):
        self.assertEqual(_argv_paar(self._build_argv(), "--anlass"), "bau")

    def test_build_setzt_bau_AUCH_OHNE_kennung(self):
        """Der Anlass haengt NICHT an `welle_id and set_id`.

        Waere er drangehaengt, fiele ausgerechnet der haeufigste Lauf — der
        Chat-Bau ohne Welle-Identitaet — dauerhaft auf `unbekannt`.
        """
        argv = self._build_argv(welle_id=None, set_id=None)
        self.assertEqual(_argv_paar(argv, "--anlass"), "bau")
        self.assertIsNone(_argv_paar(argv, "--set-id"))

    # -- panel_plan_dispatch.py -------------------------------------------- #


    # -- abnahme_router_matrix.py ------------------------------------------ #

    def test_abnahme_setzt_abnahme(self):
        gefangen = {}

        def _fake(argv, *a, **k):
            gefangen["argv"] = argv
            raise _Abbruch()

        with mock.patch.object(abnahme_router_matrix, "_run", _fake):
            with self.assertRaises(_Abbruch):
                abnahme_router_matrix.ask("opencode", "openai/gpt-6.1-sol", "hi", 1,
                                          set_id=None, welle_id=None)
        self.assertEqual(_argv_paar(gefangen["argv"], "--anlass"), "abnahme")

    # -- adapter_smoke.py --------------------------------------------------- #

    def test_smoke_setzt_smoke(self):
        """Der fuenfte Aufrufer — bis S1c reichte er GAR NICHTS durch."""
        gefangen = {}

        def _fake(argv, *a, **k):
            gefangen["argv"] = argv
            raise _Abbruch()

        with mock.patch.object(adapter_smoke, "_run", _fake):
            with self.assertRaises(_Abbruch):
                adapter_smoke._step_cli_run(
                    "S1", "t", "opencode", "m", self.datei, 1)
        self.assertEqual(_argv_paar(gefangen["argv"], "--anlass"), "smoke")

    # -- gegencheck.py ------------------------------------------------------ #

    def test_gegencheck_setzt_pruefung(self):
        """Der fuenfte und letzte Aufrufer — Nachzug 2026-08-10.

        Stand bis dahin als uebersprungener Platzhalter hier, weil die Datei
        von einem anderen Set in `W-ADAPTER-ESK-W5` geclaimt war. Der Claim ist gefallen,
        der Test ist entsperrt.
        """
        gefangen = {}

        def _fake(argv, *a, **k):
            gefangen["argv"] = argv
            raise _Abbruch()

        with mock.patch.object(gegencheck.adapter_puls,
                               "warte_beobachtet", _fake):
            with self.assertRaises(_Abbruch):
                gegencheck.run_adapter("opencode", "m", self.datei, 1,
                                       effort=None, popen_fn=None,
                                       pid_melder=None, set_id=None,
                                       welle_id=None)
        self.assertEqual(_argv_paar(gefangen["argv"], "--anlass"), "pruefung")

    def test_gegencheck_setzt_pruefung_AUCH_OHNE_kennung(self):
        """Der Plan-Gegencheck laeuft bewusst VOR dem Claim.

        Dort gibt es noch keine Welle-ID. Haenge der Anlass an die Kennung,
        fiele ausgerechnet die haeufigste Pruef-Art auf `unbekannt` — genau
        der Fehler, den S1c bei `build.py` vermieden hat.
        """
        gefangen = {}

        def _fake(argv, *a, **k):
            gefangen["argv"] = argv
            raise _Abbruch()

        with mock.patch.object(gegencheck.adapter_puls,
                               "warte_beobachtet", _fake):
            with self.assertRaises(_Abbruch):
                gegencheck.run_adapter("opencode", "m", self.datei, 1,
                                       effort=None, popen_fn=None,
                                       pid_melder=None, set_id=None,
                                       welle_id=None)
        argv = gefangen["argv"]
        self.assertEqual(_argv_paar(argv, "--anlass"), "pruefung")
        self.assertIsNone(_argv_paar(argv, "--set-id"))


if __name__ == "__main__":
    unittest.main()
