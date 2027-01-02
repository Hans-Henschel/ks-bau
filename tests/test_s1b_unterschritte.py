"""W-LANGSTACK-E1B-2: die S1b-Unterschritt-Mechanik ist ABGEBAUT — diese Datei
nagelt den Abbau fest.

ENTSCHEID + BEGRUENDUNG (Aufgaben-Vorgabe E1B-2 §4): die Datei BLEIBT mit
neuem Inhalt statt geloescht zu werden. Grund: ein geloeschter Test bewacht
nichts — kaeme die Auswertung (Log-Erkenner, Unter-Eintraege) je wieder
zurueck, merkte es niemand. Diese Datei ist der Grabstein-Mit-Waechter: sie
beweist, dass die abgebauten Namen weg sind UND weg bleiben, und sie haelt
den Abbau-Grund am Ort (statt nur in der Git-Historie, die niemand liest).

ABBau-Grund: seit E1b-1 schreibt das opencode-Plugin (`@devtheops/
opencode-plugin-otel`) die Kind-Spuren selbst mit — Werkzeug-Griffe und
Modell-Aufrufe kommen ueber den Uebersetzer-Dienst an. Die S1b-Eigenwertung
des gepufferten stderr war damit doppelte Buchhaltung desselben Vorgangs und
ist ersatzlos entfernt (Erkenner, Unterschritt-Anhaenger, Ereignis-Slot).

Was diese Tests scharf halten:
  * die abgebauten Namen existieren NICHT mehr im Modul,
  * der Quelltext referenziert sie nirgends (kein halber Abbau),
  * die UEBRIGE Trace-Huelle (`_trace_ergebnis`, Allowlist) steht unveraendert.

Kein Netz, kein Modell-Lauf — reine Modul-/Quelltext-Pruefung.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import cli_adapter  # noqa: E402


# Die vollstaendige Liste der in E1B-2 entfernten Namen (aus dem Bau-Auftrag:
# Erkenner samt Muster und Marken, Unterschritt-Anhaenger, Arten-Karte,
# Zeit-Helfer).
ABGEBAUT = (
    "_opencode_ereignisse",
    "_trace_unterschritte",
    "_RE_LOG_KOPF",
    "_RE_LOG_WERKZEUG",
    "_RE_LOG_MODELL",
    "_LOG_MARKEN",
    "_log_zeit",
    "TRACE_UNTERSCHRITT_ARTEN",
)


class TestAbbauIstVollstaendig(unittest.TestCase):

    def test_abgebaute_namen_existieren_nicht_mehr(self):
        for name in ABGEBAUT:
            with self.subTest(name=name):
                self.assertFalse(hasattr(cli_adapter, name),
                                 "%s existiert noch — halber Abbau" % name)

    def test_quelltext_referenziert_die_abgebauten_namen_nicht(self):
        """Kein Aufruf, kein Kommentar-Verweis auf die tote Mechanik."""
        quelle = Path(cli_adapter.__file__).read_text(encoding="utf-8")
        for name in ABGEBAUT:
            with self.subTest(name=name):
                self.assertNotIn(name, quelle)

    def test_ereignis_slot_wird_nicht_mehr_gefuellt(self):
        """Der `ereignisse`-Eintrag im Uebergabe-Slot ist mit abgebaut."""
        quelle = Path(cli_adapter.__file__).read_text(encoding="utf-8")
        self.assertNotIn('["ereignisse"]', quelle)
        self.assertNotIn('"ereignisse"', quelle.replace("'", '"'))


class TestHuelleBleibtUnveraendert(unittest.TestCase):
    """Gegenprobe: der Abbau durfte den Rest der Trace-Schicht nicht treffen."""

    def setUp(self):
        self._alt = dict(cli_adapter._LETZTER_LAUF)
        self.addCleanup(self._slot_zurueck)

    def _slot_zurueck(self):
        cli_adapter._LETZTER_LAUF.clear()
        cli_adapter._LETZTER_LAUF.update(self._alt)

    def test_trace_ergebnis_allowlist_steht_noch(self):
        """`TRACE_ERGEBNIS_FELDER` bleibt: fremde Slot-Inhalte wandern nicht
        in die `outputs` — der Riegel hat auch ohne `ereignisse` Bestand
        (Entscheid E1B-2: die Allowlist wird nicht mitgeraeumt, sie bewacht
        den Slot gegen JEDE kuenftige Fremd-Ablage)."""
        cli_adapter._LETZTER_LAUF.clear()
        cli_adapter._LETZTER_LAUF.update({
            "duration_s": 1.5, "returncode": 0, "run_status": "ok",
            "abbruch_grund": None, "fremd_feld": "bleibt draussen"})
        ergebnis = cli_adapter._trace_ergebnis(0)
        self.assertEqual(ergebnis["exit_code"], 0)
        for feld in cli_adapter.TRACE_ERGEBNIS_FELDER:
            self.assertIn(feld, ergebnis)
        self.assertNotIn("fremd_feld", ergebnis)

    def test_huelle_und_claude_zweig_unangetastet(self):
        """Die benachbarten Pflicht-Teile stehen noch im Quelltext."""
        quelle = Path(cli_adapter.__file__).read_text(encoding="utf-8")
        for marke in ("def _trace_modus_setzen", "def _traceparent",
                      "def _trace_ergebnis", "_mit_trace(cmd_run, args)",
                      "KIND_TELEMETRIE_SCHALTER"):
            with self.subTest(marke=marke):
                self.assertIn(marke, quelle)


if __name__ == "__main__":
    unittest.main()
